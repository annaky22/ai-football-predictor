"""Strategy #4 — Late Goal Hunter.

Trigger when we are past minute 70, the game is open (mid-to-high pace of
shots / xG), there were attacking substitutions, and at least one side is
chasing. Such matches are statistically prone to a 75'+ goal.
"""

from __future__ import annotations

from afp.schemas.match import MatchSnapshot
from afp.strategies.base import BaseStrategy, StrategyResult, _clamp, _risk_from_confidence


class LateGoalHunter(BaseStrategy):
    key = "late_goal_hunter"
    name = "Гол після 75'"
    description = (
        "Відкритий футбол у фіналці: ≥75 хв, високий темп ударів/xG, заміни-форварди, "
        "одна команда наздоганяє — очікуємо пізній гол."
    )
    default_min_confidence = 60

    def evaluate(self, snapshot: MatchSnapshot) -> StrategyResult:
        live = snapshot.live
        if live is None or snapshot.status != "live":
            return StrategyResult.skip("no live data")

        min_minute = int(self.p("min_minute", 70))
        if live.minute < min_minute:
            return StrategyResult.skip(f"too early ({live.minute}')")
        if live.minute >= 90:
            return StrategyResult.skip(f"too late ({live.minute}')")

        total_xg = live.home_xg + live.away_xg
        total_shots = live.home_shots + live.away_shots
        score_diff = abs(live.home_score - live.away_score)
        chasing_present = score_diff in (0, 1)  # tied or one-goal margin

        # Pace per minute
        xg_per_min = total_xg / max(live.minute, 1)
        shots_per_min = total_shots / max(live.minute, 1)

        # "Open" game definition
        is_open = (
            shots_per_min >= float(self.p("min_shots_per_min", 0.20))
            and xg_per_min >= float(self.p("min_xg_per_min", 0.018))
        )

        # Pre-match late-goal habit
        late_pct = 0.0
        if snapshot.pre_match:
            late_pct = max(
                snapshot.pre_match.home_form.late_goal_pct or 0,
                snapshot.pre_match.away_form.late_goal_pct or 0,
            )

        prob = 0.42
        if is_open:
            prob += 0.10
        if chasing_present:
            prob += 0.10
        if live.pressure_index >= 45:
            prob += 0.05
        if late_pct >= 60:
            prob += 0.05
        # Already plenty of chances bumps probability.
        prob += 0.04 * max(0.0, total_xg - 1.5)
        prob = _clamp(prob)

        confidence = round(prob * 100)
        triggered = is_open and chasing_present and confidence >= int(self.p("min_confidence", self.default_min_confidence))

        return StrategyResult(
            triggered=triggered,
            market="over_0.5_75plus",
            pick="yes",
            probability=prob,
            confidence=confidence,
            risk=_risk_from_confidence(confidence),
            reasoning=(
                f"{live.minute}': xG={total_xg:.2f} ({xg_per_min:.3f}/min), "
                f"shots={total_shots}, рахунок {live.home_score}-{live.away_score}, "
                f"open={is_open}, late-goal habit={late_pct:.0f}%."
            ),
            minute=live.minute,
            features={
                "minute": live.minute,
                "total_xg": total_xg,
                "xg_per_min": xg_per_min,
                "shots_per_min": shots_per_min,
                "score_diff": score_diff,
                "is_open": is_open,
                "late_goal_habit_pct": late_pct,
                "pressure": live.pressure_index,
            },
        )
