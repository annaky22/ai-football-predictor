"""Strategy registry — single source of truth for the 8 strategies."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from afp.strategies.base import BaseStrategy
from afp.strategies.btts import BttsPredictor
from afp.strategies.corners_pressure import CornersPressure
from afp.strategies.fouls_cards import FoulsAndCards
from afp.strategies.late_goal import LateGoalHunter
from afp.strategies.over_2_5 import Over25Scanner
from afp.strategies.red_card_impact import RedCardImpact
from afp.strategies.second_half_goal import SecondHalfGoal
from afp.strategies.underdog_pressure import UnderdogPressure


@dataclass
class StrategyMeta:
    key: str
    name: str
    description: str
    cls: type[BaseStrategy]
    default_min_confidence: int


ALL_STRATEGIES: list[StrategyMeta] = [
    StrategyMeta(
        key=SecondHalfGoal.key,
        name=SecondHalfGoal.name,
        description=SecondHalfGoal.description,
        cls=SecondHalfGoal,
        default_min_confidence=SecondHalfGoal.default_min_confidence,
    ),
    StrategyMeta(
        key=FoulsAndCards.key,
        name=FoulsAndCards.name,
        description=FoulsAndCards.description,
        cls=FoulsAndCards,
        default_min_confidence=FoulsAndCards.default_min_confidence,
    ),
    StrategyMeta(
        key=CornersPressure.key,
        name=CornersPressure.name,
        description=CornersPressure.description,
        cls=CornersPressure,
        default_min_confidence=CornersPressure.default_min_confidence,
    ),
    StrategyMeta(
        key=LateGoalHunter.key,
        name=LateGoalHunter.name,
        description=LateGoalHunter.description,
        cls=LateGoalHunter,
        default_min_confidence=LateGoalHunter.default_min_confidence,
    ),
    StrategyMeta(
        key=BttsPredictor.key,
        name=BttsPredictor.name,
        description=BttsPredictor.description,
        cls=BttsPredictor,
        default_min_confidence=BttsPredictor.default_min_confidence,
    ),
    StrategyMeta(
        key=Over25Scanner.key,
        name=Over25Scanner.name,
        description=Over25Scanner.description,
        cls=Over25Scanner,
        default_min_confidence=Over25Scanner.default_min_confidence,
    ),
    StrategyMeta(
        key=UnderdogPressure.key,
        name=UnderdogPressure.name,
        description=UnderdogPressure.description,
        cls=UnderdogPressure,
        default_min_confidence=UnderdogPressure.default_min_confidence,
    ),
    StrategyMeta(
        key=RedCardImpact.key,
        name=RedCardImpact.name,
        description=RedCardImpact.description,
        cls=RedCardImpact,
        default_min_confidence=RedCardImpact.default_min_confidence,
    ),
]


STRATEGY_REGISTRY: dict[str, StrategyMeta] = {m.key: m for m in ALL_STRATEGIES}


def get_strategy(key: str, params: dict[str, Any] | None = None) -> BaseStrategy:
    meta = STRATEGY_REGISTRY.get(key)
    if meta is None:
        raise KeyError(f"Unknown strategy: {key}")
    return meta.cls(params=params)


def list_strategies() -> list[StrategyMeta]:
    return list(ALL_STRATEGIES)
