"""Pytest fixtures."""

from __future__ import annotations

import pytest

from afp.schemas.match import LiveStats, MatchSnapshot, PreMatchStats, TeamForm


@pytest.fixture
def home_form() -> TeamForm:
    return TeamForm(
        team="Home FC",
        matches_played=10,
        wins=5,
        draws=2,
        losses=3,
        goals_for=18,
        goals_against=12,
        avg_xg=1.6,
        avg_xga=1.2,
        avg_shots=14,
        avg_shots_on_target=5,
        avg_corners=6,
        avg_fouls=12,
        avg_yellow=2.4,
        btts_pct=70.0,
        over_2_5_pct=60.0,
        second_half_goal_pct=65.0,
        late_goal_pct=55.0,
        streak="WWDLW",
    )


@pytest.fixture
def away_form() -> TeamForm:
    return TeamForm(
        team="Away FC",
        matches_played=10,
        wins=3,
        draws=3,
        losses=4,
        goals_for=12,
        goals_against=15,
        avg_xg=1.3,
        avg_xga=1.4,
        avg_shots=11,
        avg_shots_on_target=4,
        avg_corners=5,
        avg_fouls=14,
        avg_yellow=2.8,
        btts_pct=60.0,
        over_2_5_pct=55.0,
        second_half_goal_pct=62.0,
        late_goal_pct=48.0,
        streak="LWDLD",
    )


@pytest.fixture
def pre_match(home_form, away_form) -> PreMatchStats:
    return PreMatchStats(
        home_form=home_form,
        away_form=away_form,
        home_elo=1750.0,
        away_elo=1620.0,
        avg_total_goals=2.7,
        is_derby=False,
        referee_strictness=4.2,
    )


@pytest.fixture
def live_pressure() -> LiveStats:
    """A mid-2nd-half match with strong attacking pressure but still 0-0."""

    return LiveStats(
        minute=62,
        home_score=0,
        away_score=0,
        home_xg=1.05,
        away_xg=0.7,
        home_shots=10,
        away_shots=7,
        home_shots_on_target=4,
        away_shots_on_target=2,
        home_dangerous_attacks=22,
        away_dangerous_attacks=18,
        home_corners=5,
        away_corners=3,
        home_fouls=9,
        away_fouls=11,
        home_yellow=1,
        away_yellow=2,
        home_red=0,
        away_red=0,
        home_possession=58.0,
        away_possession=42.0,
        pressure_index=55.0,
        momentum=15.0,
    )


@pytest.fixture
def snapshot_live(pre_match, live_pressure) -> MatchSnapshot:
    return MatchSnapshot(
        source="test",
        external_id="t1",
        league="Test League",
        season="2425",
        home_team="Home FC",
        away_team="Away FC",
        status="live",
        pre_match=pre_match,
        live=live_pressure,
    )


@pytest.fixture
def snapshot_prematch(pre_match) -> MatchSnapshot:
    return MatchSnapshot(
        source="test",
        external_id="t-pre",
        league="Test League",
        season="2425",
        home_team="Home FC",
        away_team="Away FC",
        status="scheduled",
        pre_match=pre_match,
    )
