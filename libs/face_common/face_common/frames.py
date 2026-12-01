"""Binary frame headers (big-endian). Body is a JPEG."""

from __future__ import annotations

import struct
from dataclasses import dataclass

FLAG_SWAPPED = 1  # face found and transformed
FLAG_HELD = 2  # face lost briefly: last good frame repeated
FLAG_BLURRED = 4  # face lost for longer: blurred frame (the real face is never sent back)

_IN = struct.Struct(">II")
_OUT = struct.Struct(">IIHH")


@dataclass(frozen=True)
class InHeader:
    seq: int
    client_ts_ms: int

    def pack(self) -> bytes:
        return _IN.pack(self.seq, self.client_ts_ms)

    @staticmethod
    def split(msg: bytes) -> tuple[InHeader, bytes]:
        if len(msg) < _IN.size:
            raise ValueError("short frame")
        return InHeader(*_IN.unpack_from(msg)), msg[_IN.size :]


@dataclass(frozen=True)
class OutHeader:
    seq: int
    client_ts_ms: int
    engine_ms: int
    flags: int

    def pack(self) -> bytes:
        return _OUT.pack(self.seq, self.client_ts_ms, min(self.engine_ms, 65535), self.flags)

    @staticmethod
    def split(msg: bytes) -> tuple[OutHeader, bytes]:
        return OutHeader(*_OUT.unpack_from(msg)), msg[_OUT.size :]
