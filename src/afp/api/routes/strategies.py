"""Strategy listing + toggle + threshold tuning."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from afp.db import get_session
from afp.db.models import Strategy
from afp.schemas.match import MatchSnapshot, SignalOut
from afp.services.signal_dispatcher import SignalDispatcher
from afp.strategies import STRATEGY_REGISTRY, list_strategies

router = APIRouter(prefix="/strategies", tags=["strategies"])


class StrategyUpdate(BaseModel):
    enabled: bool | None = None
    min_confidence: int | None = None
    params: dict | None = None


@router.get("")
def all_strategies() -> list[dict]:
    metas = list_strategies()
    with get_session() as session:
        rows = {r.key: r for r in session.execute(select(Strategy)).scalars().all()}
    out: list[dict] = []
    for m in metas:
        row = rows.get(m.key)
        out.append(
            {
                "key": m.key,
                "name": m.name,
                "description": m.description,
                "enabled": row.enabled if row else True,
                "min_confidence": row.min_confidence if row else m.default_min_confidence,
                "params": row.params if row else None,
                "default_min_confidence": m.default_min_confidence,
            }
        )
    return out


@router.patch("/{key}")
def update_strategy(key: str, payload: StrategyUpdate) -> dict:
    if key not in STRATEGY_REGISTRY:
        raise HTTPException(status_code=404, detail="unknown strategy")
    with get_session() as session:
        row = session.execute(
            select(Strategy).where(Strategy.key == key)
        ).scalar_one_or_none()
        if row is None:
            meta = STRATEGY_REGISTRY[key]
            row = Strategy(
                key=key,
                name=meta.name,
                description=meta.description,
                enabled=True,
                min_confidence=meta.default_min_confidence,
            )
            session.add(row)
            session.flush()
        if payload.enabled is not None:
            row.enabled = payload.enabled
        if payload.min_confidence is not None:
            row.min_confidence = int(payload.min_confidence)
        if payload.params is not None:
            row.params = payload.params
        return {
            "key": row.key,
            "enabled": row.enabled,
            "min_confidence": row.min_confidence,
            "params": row.params,
        }


@router.post("/evaluate")
async def evaluate(snapshot: MatchSnapshot, strategy_keys: list[str] | None = None) -> list[SignalOut]:
    """Manually evaluate one snapshot against the strategy registry."""

    dispatcher = SignalDispatcher()
    return await dispatcher.evaluate(snapshot, strategy_keys=strategy_keys)
