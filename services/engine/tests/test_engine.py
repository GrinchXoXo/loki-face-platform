import base64
import json
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from starlette.websockets import WebSocketDisconnect

from engine.models import encode
from engine.server import Settings, create_app
from face_common import FLAG_BLURRED, FLAG_HELD, FLAG_SWAPPED, FaceTicket, InHeader, OutHeader, sign

K = b"e" * 32


def face_jpeg(color="#c08060"):
    img = Image.new("RGB", (160, 120), "#202830")
    ImageDraw.Draw(img).ellipse((50, 20, 110, 100), fill=color)
    return encode(img)


BLANK = encode(Image.new("RGB", (160, 120), "black"))


def ticket(sid="s1", engine="face.poster.v1", allowed=600):
    return sign(FaceTicket(sid, "u1", engine, allowed, int(time.time()) + 60), K)


def start(ws, tok=None, ref=None):
    ws.send_text(
        json.dumps(
            {
                "type": "session_start",
                "ticket": tok or ticket(),
                "reference_b64": base64.b64encode(ref or face_jpeg()).decode(),
            }
        )
    )


@pytest.fixture
def client():
    app = create_app(Settings(secret=K, heartbeat_s=3600))
    return TestClient(app), app


def frame(seq, jpeg):
    return InHeader(seq, 1000 + seq).pack() + jpeg


def test_swaps_frames_and_reports_final_usage(client):
    c, app = client
    with c.websocket_connect("/face/ws") as ws:
        start(ws)
        assert json.loads(ws.receive_text())["type"] == "session_started"
        ws.send_bytes(frame(1, face_jpeg()))
        hdr, body = OutHeader.split(ws.receive_bytes())
        assert hdr.seq == 1 and hdr.flags == FLAG_SWAPPED and body[:2] == b"\xff\xd8"
        ws.send_text(json.dumps({"type": "session_end"}))
        assert json.loads(ws.receive_text())["type"] == "session_ended"
    assert app.state.reports[-1]["final"] is True and app.state.reports[-1]["sid"] == "s1"


def test_face_lost_holds_then_blurs_never_passthrough(client, monkeypatch):
    c, _ = client
    with c.websocket_connect("/face/ws") as ws:
        start(ws)
        ws.receive_text()
        ws.send_bytes(frame(1, face_jpeg()))
        _, good = OutHeader.split(ws.receive_bytes())
        ws.send_bytes(frame(2, BLANK))
        h2, held = OutHeader.split(ws.receive_bytes())
        assert h2.flags == FLAG_HELD and held == good
        import engine.server as srv

        monkeypatch.setattr(srv, "HOLD_S", 0)
        ws.send_bytes(frame(3, BLANK))
        h3, blurred = OutHeader.split(ws.receive_bytes())
        assert h3.flags == FLAG_BLURRED and blurred != BLANK


def test_bad_reference_closes_4422(client):
    c, _ = client
    with c.websocket_connect("/face/ws") as ws:
        start(ws, ref=BLANK)
        assert json.loads(ws.receive_text())["code"] == "bad_reference"
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_text()
    assert e.value.code == 4422


@pytest.mark.parametrize("tok,code", [("x.y", 4401), (None, 4401)])
def test_ticket_for_other_engine_or_forged_closes_4401(client, tok, code):
    c, _ = client
    with c.websocket_connect("/face/ws") as ws:
        start(ws, tok=tok or ticket(engine="face.portrait.v1"))
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_text()
    assert e.value.code == code


def test_first_message_must_be_session_start(client):
    c, _ = client
    with c.websocket_connect("/face/ws") as ws:
        ws.send_text(json.dumps({"type": "ping"}))
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_text()
    assert e.value.code == 4400


def test_health(client):
    c, _ = client
    assert c.get("/face/health").json()["capacity"] == 1


def test_second_session_on_one_gpu_closes_4429(client):
    c, _ = client
    with c.websocket_connect("/face/ws") as a:
        start(a, tok=ticket("a"))
        a.receive_text()
        with c.websocket_connect("/face/ws") as b:
            start(b, tok=ticket("b"))
            with pytest.raises(WebSocketDisconnect) as e:
                b.receive_text()
    assert e.value.code == 4429
