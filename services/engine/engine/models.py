"""Engine interface and a CPU stand-in.

The production engine is "full character": JoyAI-Video-Edit (JD, Apache-2.0), a
streaming video-to-video model that redraws the whole person (face, hair, skin, clothes)
from one reference photo, on an RTX PRO 6000 (96 GB). An offline full-body Studio mode
is declared for later. Each declares `Capabilities` so the control plane routes by what an engine can
do, including its licence. `PosterEngine` keeps the same contract with Pillow only.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from typing import Protocol

from PIL import Image, ImageFilter, ImageOps, ImageStat


@dataclass(frozen=True)
class Capabilities:
    engine_id: str
    realtime: bool
    gpu_class: str  # "RTX-PRO-6000", "H100", "T4" or "cpu"
    vram_gb: float
    licence: str


class EngineSession(Protocol):
    def process(self, jpeg: bytes) -> tuple[bytes | None, bool]:
        """Return (frame, face_found). frame is None when nothing usable was produced."""


class Engine(Protocol):
    caps: Capabilities

    def open(self, reference_jpeg: bytes) -> EngineSession: ...


class BadReference(ValueError):
    pass


def _decode(jpeg: bytes) -> Image.Image:
    return Image.open(io.BytesIO(jpeg)).convert("RGB")


def encode(img: Image.Image, quality: int = 80) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    return buf.getvalue()


def has_subject(img: Image.Image) -> bool:
    # Stand-in for face detection: a near-uniform frame (lens covered, black, blank) has no subject.
    return max(ImageStat.Stat(img.convert("L").resize((64, 64))).stddev) > 8


class PosterEngine:
    caps = Capabilities("face.poster.v1", realtime=True, gpu_class="cpu", vram_gb=0, licence="MIT")

    def open(self, reference_jpeg: bytes) -> PosterSession:
        try:
            ref = _decode(reference_jpeg)
        except Exception as e:  # noqa: BLE001 - any decode failure is a bad reference
            raise BadReference("reference is not an image") from e
        if not has_subject(ref):
            raise BadReference("no face in the reference photo")
        return PosterSession(ref)


class PosterSession:
    def __init__(self, ref: Image.Image):
        # Tint derived from the reference so different references give visibly different output.
        r, g, b = (int(c) for c in ImageStat.Stat(ref.resize((16, 16))).mean)
        self.tint = (r, g, b)

    def process(self, jpeg: bytes) -> tuple[bytes | None, bool]:
        img = _decode(jpeg)
        if not has_subject(img):
            return None, False
        out = ImageOps.colorize(ImageOps.posterize(ImageOps.grayscale(img), 3), black="#111111", white=self.tint)
        return encode(out), True


def blur(jpeg: bytes) -> bytes:
    return encode(_decode(jpeg).filter(ImageFilter.GaussianBlur(24)), quality=60)
