"""Products and packs. Prices in kobo (NGN x 100); minutes are sold as seconds that expire."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Pack:
    id: str
    seconds: int
    price_kobo: int
    valid_days: int


PACKS = {
    p.id: p
    for p in [
        Pack("face-30", 30 * 60, 30_000_00, 30),
        Pack("face-60", 60 * 60, 55_000_00, 45),
        Pack("face-180", 180 * 60, 150_000_00, 60),
        Pack("face-600", 600 * 60, 450_000_00, 90),
    ]
}


@dataclass(frozen=True)
class Mode:
    id: str
    engine: str
    pool: str
    realtime: bool


MODES = {
    m.id: m
    for m in [
        Mode("live.character", "face.poster.v1", "live-gpu", True),  # prod: JoyAI-Video-Edit full character, RTX PRO 6000
    ]
}

# Studio: offline full-body video. Costs 5 minutes of balance per 10 s of output, charged only on success.
STUDIO_SECONDS_PER_10S = 300
STUDIO_MAX_CLIP_S = 15
