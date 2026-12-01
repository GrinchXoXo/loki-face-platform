from __future__ import annotations

import time
import uuid

from sqlalchemy import Boolean, Integer, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


def _id() -> str:
    return str(uuid.uuid4())


def now() -> int:
    return int(time.time())


class Base(DeclarativeBase):
    pass


# Face uses face_* tables only. Accounts (uid) are shared with the Voice product; nothing else is.
class Lot(Base):
    """A bucket of seconds from one purchase or grant. Spending takes the soonest-expiring lot first."""

    __tablename__ = "face_lots"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    uid: Mapped[str] = mapped_column(String(128), index=True)
    source: Mapped[str] = mapped_column(String(32))  # pack id, "bundle", "grant"
    seconds_left: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[int] = mapped_column(Integer)


class LiveSession(Base):
    __tablename__ = "face_sessions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    uid: Mapped[str] = mapped_column(String(128), index=True)
    mode: Mapped[str] = mapped_column(String(32))
    allowed_seconds: Mapped[int] = mapped_column(Integer)
    heartbeat_seconds: Mapped[int] = mapped_column(Integer, default=0)
    heartbeat_at: Mapped[int] = mapped_column(Integer, default=now)
    charged_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[int] = mapped_column(Integer, default=now)


class StudioJob(Base):
    __tablename__ = "face_studio_jobs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    uid: Mapped[str] = mapped_column(String(128), index=True)
    clip_seconds: Mapped[int] = mapped_column(Integer)
    cost_seconds: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="queued")  # queued | done | failed
    output_key: Mapped[str | None] = mapped_column(String(256), nullable=True)
    charged: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[int] = mapped_column(Integer, default=now)


def make_sessionmaker(url: str) -> sessionmaker[Session]:
    kw = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {"pool_pre_ping": True}
    engine = create_engine(url, **kw)
    Base.metadata.create_all(engine)
    return sessionmaker(engine, expire_on_commit=False)


def balance(db: Session, uid: str) -> int:
    lots = db.scalars(select(Lot).where(Lot.uid == uid, Lot.expires_at > now(), Lot.seconds_left > 0)).all()
    return sum(lot.seconds_left for lot in lots)


def spend(db: Session, uid: str, seconds: int) -> int:
    """Take seconds from the soonest-expiring live lots. Returns what was actually taken."""
    taken = 0
    lots = db.scalars(
        select(Lot).where(Lot.uid == uid, Lot.expires_at > now(), Lot.seconds_left > 0).order_by(Lot.expires_at)
    ).all()
    for lot in lots:
        if taken >= seconds:
            break
        use = min(lot.seconds_left, seconds - taken)
        lot.seconds_left -= use
        taken += use
    return taken
