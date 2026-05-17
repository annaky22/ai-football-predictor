"""Strategy #1 — Goal in the second half.

Trigger when a match is still goalless (or only one goal) deep in the first
half / early second half and shows strong attacking pressure: high live xG,
shots, dangerous attacks and pressure index. Output market: ``over_0.5_match``
(any goal) or ``over_0.5_2H`` (goal in the second half).
"""

from __future__ import annotations

from afp.schemas.match import MatchSnapshot
from afp.strategies.base import BaseStrategy, StrategyResult, _clamp, _risk_from_confidence


class SecondHalfGoal(BaseStrategy):
    key = "second_half_goal"
    name = "Гол у 2 таймі"
    description = (
        "Матч 0:0 / 1:0 / 0:1 після 55-65 хв із високим live xG, "
        "ударами та pressure index — очікуємо гол у другому таймі."
    )
    default_min_confidence = 60

    def evaluate(self, snapshot: MatchSnapshot) -> StrategyResult:
        live = snapshot.live
        if live is None or snapshot.status != "live":
            return StrategyResult.skip("no live data")

        min_minute = int(self.p("min_minute", 55))
        max_minute = int(self.p("max_minute", 75))
        if not (min_minute <= live.minute <= max_minute):
            return StrategyResult.skip(f"minute {live.minute} outside [{min_minute},{max_minute}]")

        total_goals = live.home_score + live.away_score
        if total_goals >= int(self.p("max_total_goals", 2)):
            return StrategyResult.skip(f"already {total_goals} goals")

        total_xg = live.home_xg + live.away_xg
        total_shots = live.home_shots + live.away_shots
        total_sot = live.home_shots_on_target + live.away_shots_on_target
        total_da = live.home_dangerous_attacks + live.away_dangerous_attacks

        min_xg = float(self.p("min_total_xg", 1.0))
        min_shots = int(self.p("min_total_shots", 8))
        min_sot = int(self.p("min_total_shots_on_target", 3))
        min_pressure = float(self.p("min_pressure_index", 40.0))

        checks: list[tuple[str, bool, float]] = [
            ("total_xg", total_xg >= min_xg, total_xg / max(min_xg, 0.1)),
            ("total_shots", total_shots >= min_shots, total_shots / max(min_shots, 1)),
            ("shots_on_target", total_sot >= min_sot, total_sot / max(min_sot, 1)),
            ("pressure", live.pressure_index >= min_pressure, live.pressure_index / max(min_pressure, 1.0)),
        ]
        passed = [c for c in checks if c[1]]

        # Probability blends xG-pace + pressure + remaining minutes.
        minutes_left = max(0, 95 - live.minute)
        pace = total_xg / max(live.minute, 1) * minutes_left  # expected remaining xG
        prob = _clamp(0.35 + 0.15 * (len(passed) - 2) + 0.20 * pace + 0.005 * live.pressure_index)
        if total_goals == 0:
            prob = _clamp(prob + 0.05)

        # Pre-match historical boost.
        if snapshot.pre_match:
            for form in (snapshot.pre_match.home_form, snapshot.pre_match.away_form):
                if form.second_half_goal_pct and form.second_half_goal_pct > 60:
                    prob = _clamp(prob + 0.05)

        confidence = round(prob * 100)
        triggered = len(passed) >= 3 and confidence >= int(self.p("min_confidence", self.default_min_confidence))

        market = "over_0.5_2H" if live.minute < 60 else "over_0.5_match"
        reasoning = (
            f"{live.minute}': {total_goals} голи, xG={total_xg:.2f}, "
            f"shots={total_shots} (on target {total_sot}), DA={total_da}, "
            f"pressure={live.pressure_index:.0f}. "
            f"Очікуваний залишковий xG ≈ {pace:.2f}."
        )

        return StrategyResult(
            triggered=triggered,
            market=market,
            pick="yes",
            probability=prob,
            confidence=confidence,
            risk=_risk_from_confidence(confidence),
            reasoning=reasoning,
            minute=live.minute,
            features={
                "minute": live.minute,
                "score": f"{live.home_score}-{live.away_score}",
                "total_xg": total_xg,
                "total_shots": total_shots,
                "total_sot": total_sot,
                "pressure": live.pressure_index,
                "expected_residual_xg": pace,
                "checks_passed": [c[0] for c in passed],
            },
        )
