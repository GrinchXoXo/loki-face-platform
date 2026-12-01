import json

import pytest
from fastapi.testclient import TestClient

from app import db as dbm
from app.db import Lot, make_sessionmaker, now
from app.main import Settings, create_app
from face_common import sign_body, verify

K = b"c" * 32
H = {"X-Demo-User": "u1"}


class Pool:
    def __init__(self, state="ready"):
        self.state, self.ws_url = state, "ws://e/face/ws"

    def warm(self):
        return self.state


@pytest.fixture
def make(tmp_path):
    def _make(lots=((600, 30),), pool="ready"):
        url = f"sqlite:///{tmp_path}/f.db"
        app = create_app(Settings(database_url=url, secret=K, demo_seed=False), {"live-gpu": Pool(pool)})
        with make_sessionmaker(url)() as s:
            for secs, days in lots:
                s.add(Lot(uid="u1", source="grant", seconds_left=secs, expires_at=now() + days * 86400))
            s.commit()
        return TestClient(app), app

    return _make


def post_signed(c, path, obj):
    raw = json.dumps(obj).encode()
    return c.post(path, content=raw, headers={"X-Face-Sig": sign_body(K, raw), "Content-Type": "application/json"})


def test_start_issues_engine_bound_ticket(make):
    c, _ = make()
    r = c.post("/v1/face/sessions/start", json={"mode": "live.character"}, headers=H)
    assert r.status_code == 201
    t = verify(r.json()["ticket"], K, engine="face.poster.v1")
    assert t.allowed_seconds == 600


def test_cold_pool_answers_202(make):
    c, _ = make(pool="warming")
    r = c.post("/v1/face/sessions/start", json={}, headers=H)
    assert r.status_code == 202 and r.headers["Retry-After"] == "3"


def test_allowance_capped_at_one_hour(make):
    c, _ = make(lots=((5000, 30),))
    assert c.post("/v1/face/sessions/start", json={}, headers=H).json()["allowed_seconds"] == 3600


def test_final_usage_spends_soonest_expiring_lot_first_and_once(make):
    c, _ = make(lots=((100, 60), (100, 5)))
    sid = c.post("/v1/face/sessions/start", json={}, headers=H).json()["session_id"]
    body = {"sid": sid, "used_seconds": 150, "reason": "client_end", "final": True}
    assert post_signed(c, "/v1/face/engine/usage", body).json()["charged_seconds"] == 150
    assert post_signed(c, "/v1/face/engine/usage", body).json()["charged_seconds"] == 150
    assert c.get("/v1/face/me", headers=H).json()["balance_seconds"] == 50


def test_lot_order(tmp_path):
    url = f"sqlite:///{tmp_path}/o.db"
    S = make_sessionmaker(url)
    with S() as s:
        s.add_all(
            [
                Lot(id="late", uid="u", source="a", seconds_left=100, expires_at=now() + 600),
                Lot(id="soon", uid="u", source="b", seconds_left=100, expires_at=now() + 60),
            ]
        )
        s.commit()
        assert dbm.spend(s, "u", 150) == 150
        s.commit()
        assert s.get(Lot, "soon").seconds_left == 0 and s.get(Lot, "late").seconds_left == 50


def test_crashed_container_charged_last_heartbeat_only(make, monkeypatch):
    c, app = make()
    sid = c.post("/v1/face/sessions/start", json={}, headers=H).json()["session_id"]
    post_signed(c, "/v1/face/engine/usage", {"sid": sid, "used_seconds": 120, "reason": "heartbeat", "final": False})
    import app.main as m

    monkeypatch.setattr(m, "now", lambda: now() + 10_000)
    assert app.state.sweep() == 1
    assert c.get("/v1/face/me", headers=H).json()["balance_seconds"] == 480


def test_forged_usage_rejected(make):
    c, _ = make()
    r = c.post(
        "/v1/face/engine/usage",
        content=b'{"sid":"x","used_seconds":1,"reason":"r","final":true}',
        headers={"X-Face-Sig": "00"},
    )
    assert r.status_code == 403


def test_studio_charged_only_on_success(make):
    c, _ = make()
    ok = c.post("/v1/face/studio/jobs", json={"clip_seconds": 12}, headers=H).json()
    bad = c.post("/v1/face/studio/jobs", json={"clip_seconds": 5}, headers=H).json()
    assert ok["cost_seconds"] == 600  # 12 s clip -> two 10 s units x 5 min
    assert post_signed(c, "/v1/face/studio/callback", {"job_id": bad["job_id"], "ok": False}).json()["charged"] is False
    assert c.get("/v1/face/me", headers=H).json()["balance_seconds"] == 600
    r = post_signed(c, "/v1/face/studio/callback", {"job_id": ok["job_id"], "ok": True, "output_key": "face/out.mp4"})
    assert r.json() == {"status": "done", "charged": True}
    assert c.get("/v1/face/me", headers=H).json()["balance_seconds"] == 0


def test_studio_refuses_render_it_cannot_pay_for(make):
    c, _ = make(lots=((200, 30),))
    assert c.post("/v1/face/studio/jobs", json={"clip_seconds": 10}, headers=H).status_code == 402
