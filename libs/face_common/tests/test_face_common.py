import time

import pytest

from face_common import FaceTicket, InHeader, OutHeader, TicketError, sign, verify

K = b"k" * 32


def t(engine="face.live.v1", exp_in=60):
    return FaceTicket("s", "u", engine, 600, int(time.time()) + exp_in)


def test_round_trip_and_engine_binding():
    tok = sign(t(), K)
    assert tok.startswith("lf1.")
    assert verify(tok, K, engine="face.live.v1") == t()
    with pytest.raises(TicketError, match="another engine"):
        verify(tok, K, engine="face.portrait.v1")


def test_voice_style_token_rejected():
    with pytest.raises(TicketError, match="not a face ticket"):
        verify("abc.def", K)


def test_expired_and_forged():
    with pytest.raises(TicketError):
        verify(sign(t(exp_in=-1), K), K)
    with pytest.raises(TicketError):
        verify(sign(t(), b"z" * 32), K)


def test_headers_round_trip():
    h, body = InHeader.split(InHeader(7, 123456).pack() + b"jpeg")
    assert (h.seq, h.client_ts_ms, body) == (7, 123456, b"jpeg")
    o, _ = OutHeader.split(OutHeader(7, 123456, 99999, 1).pack())
    assert o.engine_ms == 65535 and o.flags == 1
