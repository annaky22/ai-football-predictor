"""Eight pluggable rule-based strategies + registry."""

from afp.strategies.base import BaseStrategy, StrategyResult
from afp.strategies.btts import BttsPredictor
from afp.strategies.corners_pressure import CornersPressure
from afp.strategies.fouls_cards import FoulsAndCards
from afp.strategies.late_goal import LateGoalHunter
from afp.strategies.over_2_5 import Over25Scanner
from afp.strategies.red_card_impact import RedCardImpact
from afp.strategies.registry import (
    ALL_STRATEGIES,
    STRATEGY_REGISTRY,
    StrategyMeta,
    get_strategy,
    list_strategies,
)
from afp.strategies.second_half_goal import SecondHalfGoal
from afp.strategies.underdog_pressure import UnderdogPressure

__all__ = [
    "ALL_STRATEGIES",
    "STRATEGY_REGISTRY",
    "BaseStrategy",
    "BttsPredictor",
    "CornersPressure",
    "FoulsAndCards",
    "LateGoalHunter",
    "Over25Scanner",
    "RedCardImpact",
    "SecondHalfGoal",
    "StrategyMeta",
    "StrategyResult",
    "UnderdogPressure",
    "get_strategy",
    "list_strategies",
]
