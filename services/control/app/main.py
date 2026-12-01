"""Loki Face control plane (reference implementation).

Rules that hold at every size:
- the control plane never touches frames; engines never touch money;
- they meet only through signed tickets (out) and signed usage reports (in);
- a crashed GPU container is charged its last heartbeat, never the whole allowance;
- Studio renders are charged only when they succeed.
"""

from __future__ import annotations

import contextlib
import hmac
import math
import os
import uuid
from dataclasses import dataclass, field

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from face_common import FaceTicket, sign, sign_body

from . import catalogue
from .db import LiveSession, Lot, StudioJob, balance, make_sessionmaker, now, spend
from .pools import HttpPool, Pool

SESSION_CAP_S = 3600
STALE_HEARTBEAT_S = 180
STARTS = Counter("face_session_starts_total", "Live session starts", ["mode", "outcome"])
CHARGED = Counter("face_seconds_charged_total", "Seconds charged", ["kind"])


@dataclass
class Settings:
    database_url: str = field(default_factory=lambda: os.getenv("DATABASE_URL", "sqlite:///./face.db"))
    secret: bytes = field(default_factory=lambda: os.environ["FACE_TICKET_SECRET"].encode())
    demo_seed: bool = field(default_factory=lambda: os.getenv("DEMO_SEED") == "1")


class StartBody(BaseModel):
    mode: str = "live.character"


class UsageBody(BaseModel):
    sid: str
    used_seconds: int
    reason: str
    final: bool
    frames: int = 0
    engine_id: str = ""


class StudioBody(BaseModel):
    clip_seconds: int


class StudioDone(BaseModel):
    job_id: str
    ok: bool
    output_key: str | None = None


def default_pools() -> dict[str, Pool]:
    return {
        "live-gpu": HttpPool(
            os.getenv("POOL_LIVE_HEALTH", "http://engine:8000/face/health"),
            os.getenv("POOL_LIVE_WS", "ws://localhost:8090/face/ws"),
        ),
    }


def create_app(settings: Settings | None = None, pools: dict[str, Pool] | None = None) -> FastAPI:
    settings = settings or Settings()
    pools = pools if pools is not None else default_pools()
    SessionLocal = make_sessionmaker(settings.database_url)

    def db():
        with SessionLocal() as s:
            yield s

    def uid(x_demo_user: str = Header(...)) -> str:
        return x_demo_user  # production: Firebase ID token shared with the Voice product

    def check_sig(raw: bytes, sig: str):
        if not hmac.compare_digest(sign_body(settings.secret, raw), sig):
            raise HTTPException(403, "bad signature")

    @contextlib.asynccontextmanager
    async def lifespan(_):
        if settings.demo_seed:
            with SessionLocal() as s:
                if not balance(s, "demo"):
                    s.add(Lot(uid="demo", source="grant", seconds_left=600, expires_at=now() + 86400 * 30))
                    s.commit()
        yield

    app = FastAPI(title="Loki Face Platform control plane", lifespan=lifespan)

    @app.get("/v1/face/health")
    def health(s: Session = Depends(db)):
        s.execute(select(1))
        return {"ok": True}

    @app.get("/metrics")
    def metrics():
        return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/v1/face/catalogue")
    def cat():
        return {
            "packs": [p.__dict__ for p in catalogue.PACKS.values()],
            "modes": [m.__dict__ for m in catalogue.MODES.values()],
        }

    @app.get("/v1/face/me")
    def me(user: str = Depends(uid), s: Session = Depends(db)):
        return {"uid": user, "balance_seconds": balance(s, user)}

    @app.post("/v1/face/sessions/start", status_code=201)
    def start(body: StartBody, user: str = Depends(uid), s: Session = Depends(db)):
        mode = catalogue.MODES.get(body.mode)
        if mode is None or mode.pool not in pools:
            raise HTTPException(400, "mode not available")
        bal = balance(s, user)
        if bal <= 0:
            STARTS.labels(mode.id, "no_minutes").inc()
            raise HTTPException(402, "out of minutes")
        if s.scalar(select(LiveSession).where(LiveSession.uid == user, LiveSession.charged_seconds.is_(None))):
            raise HTTPException(409, "a session is already live")
        pool = pools[mode.pool]
        if pool.warm() != "ready":
            STARTS.labels(mode.id, "warming").inc()
            return JSONResponse({"status": "warming", "retry_after": 3}, 202, headers={"Retry-After": "3"})
        sess = LiveSession(uid=user, mode=mode.id, allowed_seconds=min(bal, SESSION_CAP_S))
        s.add(sess)
        s.commit()
        tok = sign(FaceTicket(sess.id, user, mode.engine, sess.allowed_seconds, now() + 60), settings.secret)
        STARTS.labels(mode.id, "issued").inc()
        return {"session_id": sess.id, "ticket": tok, "ws_url": pool.ws_url, "allowed_seconds": sess.allowed_seconds}

    def settle(s: Session, sess: LiveSession, seconds: int) -> int:
        if sess.charged_seconds is not None:
            return sess.charged_seconds  # charged once per session id
        sess.charged_seconds = spend(s, sess.uid, max(0, min(seconds, sess.allowed_seconds)))
        s.commit()
        CHARGED.labels("live").inc(sess.charged_seconds)
        return sess.charged_seconds

    @app.post("/v1/face/engine/usage")
    async def usage(request: Request, x_face_sig: str = Header(...), s: Session = Depends(db)):
        raw = await request.body()
        check_sig(raw, x_face_sig)
        body = UsageBody.model_validate_json(raw)
        sess = s.get(LiveSession, body.sid)
        if sess is None:
            raise HTTPException(404, "unknown session")
        if body.final:
            return {"charged_seconds": settle(s, sess, body.used_seconds)}
        sess.heartbeat_seconds, sess.heartbeat_at = max(sess.heartbeat_seconds, body.used_seconds), now()
        s.commit()
        return {"ok": True}

    def sweep(s: Session) -> int:
        """GPU container died without a final report: charge what the last heartbeat proved."""
        stale = s.scalars(
            select(LiveSession).where(
                LiveSession.charged_seconds.is_(None), LiveSession.heartbeat_at < now() - STALE_HEARTBEAT_S
            )
        ).all()
        for sess in stale:
            settle(s, sess, sess.heartbeat_seconds)
        return len(stale)

    def sweep_now() -> int:
        with SessionLocal() as s:
            return sweep(s)

    app.state.sweep = sweep_now

    @app.post("/v1/face/studio/jobs", status_code=202)
    def studio_submit(body: StudioBody, user: str = Depends(uid), s: Session = Depends(db)):
        if not 1 <= body.clip_seconds <= catalogue.STUDIO_MAX_CLIP_S:
            raise HTTPException(400, f"clip must be 1-{catalogue.STUDIO_MAX_CLIP_S} s")
        cost = math.ceil(body.clip_seconds / 10) * catalogue.STUDIO_SECONDS_PER_10S
        if balance(s, user) < cost:
            raise HTTPException(402, "not enough minutes for this render")
        job = StudioJob(id=str(uuid.uuid4()), uid=user, clip_seconds=body.clip_seconds, cost_seconds=cost)
        s.add(job)
        s.commit()
        # Production: upload URLs for photo + clip, then a signed submit to the H100 render app.
        return {"job_id": job.id, "cost_seconds": cost, "status": job.status}

    @app.post("/v1/face/studio/callback")
    async def studio_done(request: Request, x_face_sig: str = Header(...), s: Session = Depends(db)):
        raw = await request.body()
        check_sig(raw, x_face_sig)
        body = StudioDone.model_validate_json(raw)
        job = s.get(StudioJob, body.job_id)
        if job is None:
            raise HTTPException(404, "unknown job")
        if job.status == "queued":
            job.status, job.output_key = ("done", body.output_key) if body.ok else ("failed", None)
            if body.ok:
                spend(s, job.uid, job.cost_seconds)
                job.charged = True
                CHARGED.labels("studio").inc(job.cost_seconds)
            s.commit()
        return {"status": job.status, "charged": job.charged}

    @app.get("/v1/face/studio/jobs")
    def studio_list(user: str = Depends(uid), s: Session = Depends(db)):
        jobs = s.scalars(select(StudioJob).where(StudioJob.uid == user).order_by(StudioJob.created_at.desc())).all()
        return [
            {"job_id": j.id, "status": j.status, "cost_seconds": j.cost_seconds, "charged": j.charged} for j in jobs
        ]

    return app


def app_factory() -> FastAPI:
    return create_app()
