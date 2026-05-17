"""AI provider info + description endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from afp.ai import get_ai_provider
from afp.ai.factory import list_available_providers
from afp.schemas.match import MatchSnapshot
from afp.strategies import STRATEGY_REGISTRY, get_strategy

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get("/providers")
def providers() -> list[dict[str, object]]:
    return list_available_providers()


@router.post("/describe/{strategy_key}")
async def describe(strategy_key: str, snapshot: MatchSnapshot) -> dict[str, object]:
    if strategy_key not in STRATEGY_REGISTRY:
        return {"error": "unknown strategy"}
    strat = get_strategy(strategy_key)
    result = strat.evaluate(snapshot)
    ai = get_ai_provider()
    resp = await ai.describe_signal(
        snapshot, result, STRATEGY_REGISTRY[strategy_key].name
    )
    return {
        "triggered": result.triggered,
        "market": result.market,
        "pick": result.pick,
        "probability": result.probability,
        "confidence": result.confidence,
        "risk": result.risk,
        "reasoning": result.reasoning,
        "ai_text": resp.text,
        "ai_provider": resp.provider,
        "ai_error": resp.error,
    }
