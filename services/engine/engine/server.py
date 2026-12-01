"""Live face engine: one WebSocket per session (protocol in docs/protocol.md).

Runs the same on a laptop (uvicorn) and on serverless GPU (Modal wraps `create_app()` as an
ASGI app, one container per session, scale to zero).
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import time
from dataclasses import dataclass, field

import httpx
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

from face_common import (
    FLAG_BLURRED,
    FLAG_HELD,
    FLAG_SWAPPED,
    CloseCode,
    InHeader,
    OutHeader,
    TicketError,
    sign_body,
    verify,
)

from .models import BadReference, Engine, PosterEngine, blur

log = logging.getLogger("lokiface.engine")
HOLD_S = 0.6  # face lost: repeat the last good frame this long, then blur
MAX_IN_FLIGHT = 2
SESSION_CAP_S = 3600  # hard cap per session regardless of balance


@dataclass
class Settings:
    secret: bytes
    engine_id: str = "face.poster.v1"
    max_sessions: int = 1
    usage_url: str | None = None
    heartbeat_s: float = 60
    start_timeout_s: float = 15


@dataclass
class SessionState:
    sid: str
    allowed: float
    started: float = field(default_factory=time.monotonic)
    frames: int = 0
    dropped: int = 0
    last_good: bytes | None = None
    lost_since: float | None = None

    def used(self) -> int:
        return int(time.monotonic() - self.started)


def create_app(settings: Settings | None = None, engine: Engine | None = None) -> FastAPI:
    settings = settings or Settings(
        secret=os.environ["FACE_TICKET_SECRET"].encode(),
        max_sessions=int(os.getenv("FACE_MAX_SESSIONS", "1")),
        usage_url=os.getenv("FACE_USAGE_URL"),
    )
    engine = engine or PosterEngine()
    app = FastAPI(title="Loki Face engine")
    app.state.live = set()
    app.state.reports = []
    t0 = time.monotonic()

    @app.get("/face/health")
    def health():
        return {
            "ok": True,
            "engine": engine.caps.engine_id,
            "realtime": engine.caps.realtime,
            "active_sessions": len(app.state.live),
            "capacity": settings.max_sessions,
            "uptime_s": int(time.monotonic() - t0),
        }

    async def report(st: SessionState, reason: str, final: bool):
        body = json.dumps(
            {
                "sid": st.sid,
                "used_seconds": st.used(),
                "reason": reason,
                "frames": st.frames,
                "engine_id": engine.caps.engine_id,
                "final": final,
            }
        ).encode()
        app.state.reports.append(json.loads(body))
        if not settings.usage_url:
            return
        headers = {"X-Face-Sig": sign_body(settings.secret, body), "Content-Type": "application/json"}
        tries = 7 if final else 1  # heartbeats are best-effort; the final report must land
        async with httpx.AsyncClient(timeout=5) as c:
            for i in range(tries):
                try:
                    if (await c.post(settings.usage_url, content=body, headers=headers)).status_code < 500:
                        return
                except httpx.HTTPError:
                    pass
                if i < tries - 1:
                    await asyncio.sleep(min(30, 2**i))
        log.error("usage report failed sid=%s final=%s", st.sid, final)

    @app.websocket("/face/ws")
    async def ws(sock: WebSocket):
        await sock.accept()
        try:
            first = json.loads(await asyncio.wait_for(sock.receive_text(), settings.start_timeout_s))
        except TimeoutError:
            return await sock.close(CloseCode.START_TIMEOUT)
        except (ValueError, KeyError, WebSocketDisconnect):
            return await sock.close(CloseCode.PROTOCOL)
        if first.get("type") != "session_start":
            return await sock.close(CloseCode.PROTOCOL)
        try:
            ticket = verify(str(first.get("ticket", "")), settings.secret, engine=engine.caps.engine_id)
        except TicketError:
            return await sock.close(CloseCode.BAD_TICKET)
        if ticket.sid in app.state.live:
            return await sock.close(CloseCode.DUPLICATE)
        if len(app.state.live) >= settings.max_sessions:
            return await sock.close(CloseCode.BUSY)
        try:  # the reference photo exists only in this process's memory, for this session
            sess = engine.open(base64.b64decode(first.get("reference_b64", "")))
        except BadReference as e:
            await sock.send_text(json.dumps({"type": "error", "code": "bad_reference", "message": str(e)}))
            return await sock.close(CloseCode.BAD_REFERENCE)

        st = SessionState(ticket.sid, min(ticket.allowed_seconds, SESSION_CAP_S))
        app.state.live.add(st.sid)
        slot: list[tuple[InHeader, bytes] | None] = [None]
        ready = asyncio.Event()
        done = asyncio.Event()
        reason = "client_end"

        async def receiver():
            nonlocal reason
            try:
                while not done.is_set():
                    msg = await sock.receive()
                    if msg["type"] == "websocket.disconnect":
                        break
                    if msg.get("text"):
                        if json.loads(msg["text"]).get("type") == "session_end":
                            break
                        continue
                    data = msg.get("bytes") or b""
                    try:
                        item = InHeader.split(data)
                    except ValueError:
                        continue
                    if slot[0] is not None:
                        st.dropped += 1  # latest frame wins: lag never builds up
                    slot[0] = item
                    ready.set()
            finally:
                done.set()
                ready.set()

        async def processor():
            nonlocal reason
            while not done.is_set():
                await ready.wait()
                ready.clear()
                item, slot[0] = slot[0], None
                if item is None:
                    continue
                if st.used() >= st.allowed:
                    reason = "out_of_minutes"
                    done.set()
                    break
                hdr, jpeg = item
                t = time.perf_counter()
                out, found = await asyncio.to_thread(sess.process, jpeg)
                now = time.monotonic()
                if found and out is not None:
                    st.last_good, st.lost_since, flags = out, None, FLAG_SWAPPED
                else:
                    st.lost_since = st.lost_since or now
                    if st.last_good is not None and now - st.lost_since < HOLD_S:
                        out, flags = st.last_good, FLAG_HELD
                    else:  # never fall back to the camera frame: that would show the real face
                        out, flags = blur(st.last_good or jpeg), FLAG_BLURRED
                ms = int((time.perf_counter() - t) * 1000)
                st.frames += 1
                await sock.send_bytes(OutHeader(hdr.seq, hdr.client_ts_ms, ms, flags).pack() + out)

        async def heartbeat():
            while not done.is_set():
                try:
                    await asyncio.wait_for(done.wait(), settings.heartbeat_s)
                except TimeoutError:
                    await report(st, "heartbeat", final=False)

        try:
            await sock.send_text(
                json.dumps(
                    {
                        "type": "session_started",
                        "session_id": st.sid,
                        "allowed_seconds": int(st.allowed),
                        "engine": engine.caps.engine_id,
                        "max_in_flight": MAX_IN_FLIGHT,
                    }
                )
            )
            await asyncio.gather(receiver(), processor(), heartbeat())
        finally:
            app.state.live.discard(st.sid)
            try:
                await sock.send_text(json.dumps({"type": "session_ended", "used_seconds": st.used(), "reason": reason}))
                code = CloseCode.OUT_OF_MINUTES if reason == "out_of_minutes" else CloseCode.NORMAL
                await sock.close(code)
            except Exception:  # noqa: BLE001
                log.debug("client already gone sid=%s", st.sid)
            await report(st, reason, final=True)

    return app


def app_factory() -> FastAPI:
    logging.basicConfig(level=logging.INFO)
    return create_app()
