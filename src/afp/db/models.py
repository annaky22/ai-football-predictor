"""SQLAlchemy ORM models."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from afp.db.base import Base, TimestampMixin


class Match(TimestampMixin, Base):
    """A football match (pre-match + optional live snapshot reference)."""

    __tablename__ = "matches"
    __table_args__ = (
        UniqueConstraint("source", "external_id", name="uq_matches_source_external"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(32), index=True)  # 'sofascore', 'fbref'...
    external_id: Mapped[str] = mapped_column(String(64), index=True)

    league: Mapped[str | None] = mapped_column(String(128), index=True)
    season: Mapped[str | None] = mapped_column(String(16))
    kickoff_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    home_team: Mapped[str] = mapped_column(String(128), index=True)
    away_team: Mapped[str] = mapped_column(String(128), index=True)

    status: Mapped[str] = mapped_column(String(32), default="scheduled")
    home_score: Mapped[int | None] = mapped_column(Integer)
    away_score: Mapped[int | None] = mapped_column(Integer)

    # Free-form snapshot of last seen live or pre-match data (JSON).
    raw: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)

    snapshots: Mapped[list[LiveSnapshot]] = relationship(
        back_populates="match", cascade="all, delete-orphan"
    )
    signals: Mapped[list[Signal]] = relationship(
        back_populates="match", cascade="all, delete-orphan"
    )


class LiveSnapshot(TimestampMixin, Base):
    """A single point-in-time snapshot of live stats for a match."""

    __tablename__ = "live_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"), index=True)

    minute: Mapped[int | None] = mapped_column(Integer)
    home_score: Mapped[int] = mapped_column(Integer, default=0)
    away_score: Mapped[int] = mapped_column(Integer, default=0)

    home_xg: Mapped[float | None] = mapped_column(Float)
    away_xg: Mapped[float | None] = mapped_column(Float)
    home_shots: Mapped[int | None] = mapped_column(Integer)
    away_shots: Mapped[int | None] = mapped_column(Integer)
    home_shots_on_target: Mapped[int | None] = mapped_column(Integer)
    away_shots_on_target: Mapped[int | None] = mapped_column(Integer)
    home_dangerous_attacks: Mapped[int | None] = mapped_column(Integer)
    away_dangerous_attacks: Mapped[int | None] = mapped_column(Integer)
    home_corners: Mapped[int | None] = mapped_column(Integer)
    away_corners: Mapped[int | None] = mapped_column(Integer)
    home_fouls: Mapped[int | None] = mapped_column(Integer)
    away_fouls: Mapped[int | None] = mapped_column(Integer)
    home_yellow: Mapped[int | None] = mapped_column(Integer)
    away_yellow: Mapped[int | None] = mapped_column(Integer)
    home_red: Mapped[int | None] = mapped_column(Integer)
    away_red: Mapped[int | None] = mapped_column(Integer)
    home_possession: Mapped[float | None] = mapped_column(Float)
    away_possession: Mapped[float | None] = mapped_column(Float)

    pressure_index: Mapped[float | None] = mapped_column(Float)
    momentum: Mapped[float | None] = mapped_column(Float)

    raw: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)

    match: Mapped[Match] = relationship(back_populates="snapshots")


class Strategy(TimestampMixin, Base):
    """A user-toggleable strategy with custom thresholds."""

    __tablename__ = "strategies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(128))
    description: Mapped[str | None] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    min_confidence: Mapped[int] = mapped_column(Integer, default=60)
    params: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)


class Signal(TimestampMixin, Base):
    """A generated prediction signal for a match."""

    __tablename__ = "signals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"), index=True)
    strategy_key: Mapped[str] = mapped_column(String(64), index=True)

    market: Mapped[str] = mapped_column(String(64))  # 'over_0.5_2H', 'btts', 'over_2.5'...
    pick: Mapped[str] = mapped_column(String(64))  # 'yes' / 'no' / 'home' / 'team-name'...
    minute: Mapped[int | None] = mapped_column(Integer)

    probability: Mapped[float] = mapped_column(Float)  # 0..1
    confidence: Mapped[int] = mapped_column(Integer)  # 0..100
    risk: Mapped[str] = mapped_column(String(16))  # low / medium / high

    reasoning: Mapped[str | None] = mapped_column(Text)
    ai_text: Mapped[str | None] = mapped_column(Text)
    features: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)

    posted: Mapped[bool] = mapped_column(Boolean, default=False)
    result: Mapped[str | None] = mapped_column(String(16))  # win / loss / void / None

    match: Mapped[Match] = relationship(back_populates="signals")
    deliveries: Mapped[list[SignalDelivery]] = relationship(
        back_populates="signal", cascade="all, delete-orphan"
    )


class TelegramChannel(TimestampMixin, Base):
    """A Telegram destination (channel or chat) for publishing signals."""

    __tablename__ = "telegram_channels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(128))
    chat_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    # Optional strategy filter — empty list / null means accept all
    strategy_filter: Mapped[list[str] | None] = mapped_column(JSON, default=None)
    min_confidence: Mapped[int] = mapped_column(Integer, default=0)


class SignalDelivery(TimestampMixin, Base):
    """A record that a signal was published to a particular telegram channel."""

    __tablename__ = "signal_deliveries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    signal_id: Mapped[int] = mapped_column(
        ForeignKey("signals.id", ondelete="CASCADE"), index=True
    )
    channel_id: Mapped[int] = mapped_column(
        ForeignKey("telegram_channels.id", ondelete="CASCADE"), index=True
    )
    message_id: Mapped[int | None] = mapped_column(Integer)
    success: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[str | None] = mapped_column(Text)

    signal: Mapped[Signal] = relationship(back_populates="deliveries")


class AppSetting(TimestampMixin, Base):
    """Generic key-value app settings (UI-controlled overrides)."""

    __tablename__ = "app_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    value: Mapped[str | None] = mapped_column(Text)
