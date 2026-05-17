"""Signal statistics (ROI/winrate placeholders + counts)."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import func, select

from afp.db import get_session
from afp.db.models import Signal

router = APIRouter(prefix="/statistics", tags=["statistics"])


@router.get("/summary")
def summary() -> dict[str, object]:
    with get_session() as session:
        total = session.scalar(select(func.count(Signal.id))) or 0
        posted = session.scalar(select(func.count(Signal.id)).where(Signal.posted.is_(True))) or 0
        wins = session.scalar(select(func.count(Signal.id)).where(Signal.result == "win")) or 0
        losses = session.scalar(select(func.count(Signal.id)).where(Signal.result == "loss")) or 0
        per_strategy = session.execute(
            select(Signal.strategy_key, func.count(Signal.id)).group_by(Signal.strategy_key)
        ).all()
        winrate = (wins / (wins + losses)) * 100 if (wins + losses) else None
        return {
            "total_signals": total,
            "posted_signals": posted,
            "wins": wins,
            "losses": losses,
            "winrate_pct": winrate,
            "per_strategy": dict(per_strategy),
        }
