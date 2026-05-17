"""Strategy #8 — Red Card Impact.

When a red card is issued, the dynamics shift: extra space, fatigue, pressure
on the side with 10 men, etc. We fire signals on next-goal, total corners and
pressure from the team with numerical advantage.
"""

from __future__ import annotations

from afp.schemas.match import MatchSnapshot
from afp.strategies.base import BaseStrategy, StrategyResult, _clamp, _risk_from_confidence


class RedCardImpact(BaseStrategy):
    key = "red_card_impact"
    name = "Червона картка — імпакт"
    description = (
        "Після червоної: команда з більшістю активніше тисне, очікуємо "
        "гол / тотал / кутові протягом наступних 25 хв."
    )
    default_min_confidence = 55

    def evaluate(self, snapshot: MatchSnapshot) -> StrategyResult:
        live = snapshot.live
        if live is None or snapshot.status != "live":
            return StrategyResult.skip("no live data")

        if live.home_red == 0 and live.away_red == 0:
            return StrategyResult.skip("no red cards yet")

        # Side with red card disadvantage
        red_disadvantage_home = live.home_red > live.away_red
        red_disadvantage_away = live.away_red > live.home_red
        if not (red_disadvantage_home or red_disadvantage_away):
            return StrategyResult.skip("both sides reduced equally")

        # Determine the side with numerical advantage
        if red_disadvantage_home:
            adv_team = snapshot.away_team
            adv_xg = live.away_xg
            adv_shots = live.away_shots
            adv_corners = live.away_corners
            adv_score = live.away_score
            other_score = live.home_score
        else:
            adv_team = snapshot.home_team
            adv_xg = live.home_xg
            adv_shots = live.home_shots
            adv_corners = live.home_corners
            adv_score = live.home_score
            other_score = live.away_score

        minutes_left = max(0, 95 - live.minute)
        # Expected remaining xG for the advantaged side, slightly boosted
        adv_xg_per_min = adv_xg / max(live.minute, 1)
        adv_expected_xg = adv_xg_per_min * minutes_left * 1.25  # +25% uplift
        # Probability of ≥ 1 goal for advantaged side from now:
        import math

        p_goal = 1 - math.exp(-adv_expected_xg)

        # If advantaged side is trailing or level, motivation is highest
        motivation = 1.10 if adv_score <= other_score else 0.95
        prob = _clamp(p_goal * motivation)
        confidence = round(prob * 100)
        triggered = confidence >= int(self.p("min_confidence", self.default_min_confidence))

        market = "next_goal"
        pick = adv_team

        return StrategyResult(
            triggered=triggered,
            market=market,
            pick=pick,
            probability=prob,
            confidence=confidence,
            risk=_risk_from_confidence(confidence),
            reasoning=(
                f"{live.minute}': червона у суперника {adv_team}. "
                f"xG/min={adv_xg_per_min:.3f}, очік. залишковий xG≈{adv_expected_xg:.2f}, "
                f"P(гол)={p_goal:.2f}, motivation×{motivation:.2f}."
            ),
            minute=live.minute,
            features={
                "advantaged_team": adv_team,
                "adv_xg_per_min": adv_xg_per_min,
                "adv_expected_residual_xg": adv_expected_xg,
                "p_goal_raw": p_goal,
                "motivation": motivation,
                "minutes_left": minutes_left,
                "score_adv_vs_other": f"{adv_score}-{other_score}",
                "shots_adv": adv_shots,
                "corners_adv": adv_corners,
            },
        )
