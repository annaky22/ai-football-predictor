"""Signals query API."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from afp.db import get_session
from afp.db.models import Match, Signal, SignalDelivery

router = APIRouter(prefix="/signals", tags=["signals"])


@router.get("")
def list_signals(limit: int = 100, strategy: str | None = None, posted: bool | None = None) -> list[dict]:
    with get_session() as session:
        stmt = select(Signal).order_by(Signal.created_at.desc()).limit(limit)
        if strategy:
            stmt = select(Signal).where(Signal.strategy_key == strategy).order_by(Signal.created_at.desc()).limit(limit)
        if posted is not None:
            stmt = stmt.where(Signal.posted.is_(posted))
        rows = session.execute(stmt).scalars().all()
        out: list[dict] = []
        for s in rows:
            match = session.get(Match, s.match_id)
            out.append(
                {
                    "id": s.id,
                    "match_id": s.match_id,
                    "match": f"{match.home_team} — {match.away_team}" if match else None,
                    "league": match.league if match else None,
                    "strategy_key": s.strategy_key,
                    "market": s.market,
                    "pick": s.pick,
                    "minute": s.minute,
                    "probability": s.probability,
                    "confidence": s.confidence,
                    "risk": s.risk,
                    "reasoning": s.reasoning,
                    "ai_text": s.ai_text,
                    "posted": s.posted,
                    "result": s.result,
                    "created_at": s.created_at.isoformat(),
                }
            )
        return out


@router.get("/{signal_id}")
def get_signal(signal_id: int) -> dict:
    with get_session() as session:
        s = session.get(Signal, signal_id)
        if not s:
            raise HTTPException(status_code=404, detail="signal not found")
        deliveries = session.execute(
            select(SignalDelivery).where(SignalDelivery.signal_id == signal_id)
        ).scalars().all()
        return {
            "id": s.id,
            "match_id": s.match_id,
            "strategy_key": s.strategy_key,
            "market": s.market,
            "pick": s.pick,
            "minute": s.minute,
            "probability": s.probability,
            "confidence": s.confidence,
            "risk": s.risk,
            "reasoning": s.reasoning,
            "ai_text": s.ai_text,
            "features": s.features,
            "posted": s.posted,
            "result": s.result,
            "created_at": s.created_at.isoformat(),
            "deliveries": [
                {
                    "channel_id": d.channel_id,
                    "message_id": d.message_id,
                    "success": d.success,
                    "error": d.error,
                    "created_at": d.created_at.isoformat(),
                }
                for d in deliveries
            ],
        }
