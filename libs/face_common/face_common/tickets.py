"""`lf1.<payload>.<mac>` tickets (control plane -> engine) and body signatures (engine -> control plane).

The product prefix stops a Voice ticket from ever being accepted by a Face engine, even if the
two products were configured with the same secret by mistake.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from dataclasses import asdict, dataclass

PREFIX = "lf1"


class TicketError(ValueError):
    pass


@dataclass(frozen=True)
class FaceTicket:
    sid: str
    uid: str
    engine: str  # e.g. "face.live.v1"; the engine refuses tickets for other engines
    allowed_seconds: int
    exp: int


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _mac(secret: bytes, msg: bytes) -> bytes:
    if len(secret) < 32:
        raise TicketError("secret must be at least 32 bytes")
    return hmac.new(secret, msg, hashlib.sha256).digest()


def sign(t: FaceTicket, secret: bytes) -> str:
    body = _b64(json.dumps(asdict(t), separators=(",", ":"), sort_keys=True).encode())
    return f"{PREFIX}.{body}.{_b64(_mac(secret, f'{PREFIX}.{body}'.encode()))}"


def verify(token: str, secret: bytes, engine: str | None = None, now: float | None = None) -> FaceTicket:
    parts = token.split(".")
    if len(parts) != 3 or parts[0] != PREFIX:
        raise TicketError("not a face ticket")
    if not hmac.compare_digest(_mac(secret, f"{parts[0]}.{parts[1]}".encode()), _unb64(parts[2])):
        raise TicketError("bad signature")
    try:
        t = FaceTicket(**json.loads(_unb64(parts[1])))
    except (TypeError, ValueError) as e:
        raise TicketError("bad payload") from e
    if t.exp < (time.time() if now is None else now):
        raise TicketError("expired")
    if engine and t.engine != engine:
        raise TicketError("ticket is for another engine")
    return t


def sign_body(secret: bytes, body: bytes) -> str:
    return hmac.new(secret, b"usage:" + body, hashlib.sha256).hexdigest()
