"""Base strategy interface.

Each strategy is a pure function over a :class:`MatchSnapshot` that produces
zero or one :class:`StrategyResult`. Strategies are intentionally rule-based +
explainable; the AI layer only *describes* what the rules already decided, it
does not override the verdict.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, ClassVar, Literal

from afp.schemas.match import MatchSnapshot


@dataclass
class StrategyResult:
    """Output of evaluating a snapshot."""

    triggered: bool
    market: str
    pick: str
    probability: float  # 0..1
    confidence: int  # 0..100
    risk: Literal["low", "medium", "high"] = "medium"
    reasoning: str = ""
    features: dict[str, Any] = field(default_factory=dict)
    minute: int | None = None

    @classmethod
    def skip(cls, reason: str = "conditions not met") -> StrategyResult:
        return cls(
            triggered=False,
            market="",
            pick="",
            probability=0.0,
            confidence=0,
            risk="low",
            reasoning=reason,
        )


class BaseStrategy:
    """Subclass and implement :meth:`evaluate`."""

    key: ClassVar[str] = ""
    name: ClassVar[str] = ""
    description: ClassVar[str] = ""
    default_min_confidence: ClassVar[int] = 60

    def __init__(self, params: dict[str, Any] | None = None) -> None:
        self.params: dict[str, Any] = params or {}

    # convenience accessor
    def p(self, key: str, default: Any = None) -> Any:
        return self.params.get(key, default)

    def evaluate(self, snapshot: MatchSnapshot) -> StrategyResult:  # pragma: no cover
        raise NotImplementedError


def _clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


def _risk_from_confidence(confidence: int) -> Literal["low", "medium", "high"]:
    if confidence >= 75:
        return "low"
    if confidence >= 55:
        return "medium"
    return "high"
