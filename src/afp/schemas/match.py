"""Pydantic schemas for matches, live stats, signals."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class TeamForm(BaseModel):
    """Recent form (last N matches) for a single team."""

    team: str
    matches_played: int = 0
    wins: int = 0
    draws: int = 0
    losses: int = 0
    goals_for: int = 0
    goals_against: int = 0
    avg_xg: float | None = None
    avg_xga: float | None = None
    avg_shots: float | None = None
    avg_shots_on_target: float | None = None
    avg_corners: float | None = None
    avg_fouls: float | None = None
    avg_yellow: float | None = None
    avg_red: float | None = None
    avg_possession: float | None = None
    btts_pct: float | None = None  # both teams scored, %
    over_2_5_pct: float | None = None
    second_half_goal_pct: float | None = None
    late_goal_pct: float | None = None  # goals after 75'
    streak: str | None = None  # e.g. "WWDLW"


class PreMatchStats(BaseModel):
    """Pre-match aggregated stats for a fixture."""

    home_form: TeamForm
    away_form: TeamForm
    h2h_home_wins: int = 0
    h2h_draws: int = 0
    h2h_away_wins: int = 0
    h2h_avg_goals: float | None = None
    h2h_btts_pct: float | None = None
    home_elo: float | None = None
    away_elo: float | None = None
    avg_total_goals: float | None = None
    is_derby: bool = False
    referee_strictness: float | None = None  # avg cards/game


class LiveStats(BaseModel):
    """Live in-play stats snapshot."""

    minute: int = 0
    home_score: int = 0
    away_score: int = 0

    home_xg: float = 0.0
    away_xg: float = 0.0
    home_shots: int = 0
    away_shots: int = 0
    home_shots_on_target: int = 0
    away_shots_on_target: int = 0
    home_dangerous_attacks: int = 0
    away_dangerous_attacks: int = 0
    home_corners: int = 0
    away_corners: int = 0
    home_fouls: int = 0
    away_fouls: int = 0
    home_yellow: int = 0
    away_yellow: int = 0
    home_red: int = 0
    away_red: int = 0
    home_possession: float = 50.0
    away_possession: float = 50.0

    pressure_index: float = 0.0
    momentum: float = 0.0

    # Optional pre-match expected baselines for the strategy comparators
    expected_total_goals: float | None = None
    expected_total_corners: float | None = None
    expected_total_fouls: float | None = None


class MatchSnapshot(BaseModel):
    """Everything a strategy needs to evaluate a single fixture."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    match_id: int | None = None
    source: str
    external_id: str
    league: str | None = None
    season: str | None = None
    kickoff_at: datetime | None = None

    home_team: str
    away_team: str

    status: Literal["scheduled", "live", "finished", "paused", "postponed"] = "scheduled"

    pre_match: PreMatchStats | None = None
    live: LiveStats | None = None
    raw: dict[str, Any] | None = None


class SignalRequest(BaseModel):
    """A request to evaluate a snapshot with one strategy (used by API)."""

    snapshot: MatchSnapshot
    strategy_key: str


class SignalOut(BaseModel):
    """The full result of strategy evaluation for the API/UI."""

    strategy_key: str
    triggered: bool
    market: str
    pick: str
    minute: int | None = None
    probability: float = Field(ge=0.0, le=1.0)
    confidence: int = Field(ge=0, le=100)
    risk: Literal["low", "medium", "high"]
    reasoning: str
    features: dict[str, Any]
    ai_text: str | None = None
