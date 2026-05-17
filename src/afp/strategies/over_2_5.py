"""Strategy #6 — Over 2.5 Goals AI Scanner.

A pre-match scanner that uses average xG, weak defence indicators, league
"openness" and historical Over-2.5 rate. In live mode, project current xG
pace + already scored goals against the 2.5 line.
"""

from __future__ import annotations

import math

from afp.schemas.match import MatchSnapshot
from afp.strategies.base import BaseStrategy, StrategyResult, _clamp, _risk_from_confidence


class Over25Scanner(BaseStrategy):
    key = "over_2_5"
    name = "Over 2.5 (TM>2.5)"
    description = (
        "Високий темп, високий середній xG, слабкий захист, відкрита ліга — "
        "пре-матч і live-сканер для тоталу 2.5."
    )
    default_min_confidence = 60

    def evaluate(self, snapshot: MatchSnapshot) -> StrategyResult:
        live = snapshot.live
        pre = snapshot.pre_match
        if live is not None and snapshot.status == "live":
            return self._live(snapshot, live)
        if pre is not None:
            return self._pre(snapshot, pre)
        return StrategyResult.skip("no data")

    def _pre(self, snapshot: MatchSnapshot, pre) -> StrategyResult:
        expected = 0.0
        components = 0
        for form in (pre.home_form, pre.away_form):
            if form.avg_xg is not None:
                expected += form.avg_xg
                components += 1
            if form.avg_xga is not None:
                expected += form.avg_xga * 0.5
                components += 0  # don't dilute by xGA-only entries
        if components == 0 and pre.avg_total_goals is not None:
            expected = pre.avg_total_goals
            components = 1
        if components == 0:
            return StrategyResult.skip("not enough pre-match data")

        # Poisson tail: P(N > 2) where N has mean lambda=expected.
        prob = 1.0 - sum(math.exp(-expected) * expected**k / math.factorial(k) for k in range(3))
        prob = _clamp(prob)
        over_pct = max(pre.home_form.over_2_5_pct or 0, pre.away_form.over_2_5_pct or 0)
        if over_pct >= 60:
            prob = _clamp(prob + 0.05)
        confidence = round(prob * 100)
        triggered = confidence >= int(self.p("min_confidence", self.default_min_confidence))

        return StrategyResult(
            triggered=triggered,
            market="over_2.5",
            pick="yes",
            probability=prob,
            confidence=confidence,
            risk=_risk_from_confidence(confidence),
            reasoning=(
                f"Pre-match: очікувані гольові λ={expected:.2f}; "
                f"Over 2.5 у формі: {over_pct:.0f}%."
            ),
            features={"expected_lambda": expected, "over_2_5_form_pct": over_pct},
        )

    def _live(self, snapshot: MatchSnapshot, live) -> StrategyResult:
        already = live.home_score + live.away_score
        if already >= 3:
            return StrategyResult(
                triggered=False,
                market="over_2.5",
                pick="yes",
                probability=1.0,
                confidence=100,
                risk="low",
                reasoning="already over 2.5",
                minute=live.minute,
                features={"already_total_goals": already},
            )

        remaining_min = max(0, 95 - live.minute)
        total_xg = live.home_xg + live.away_xg
        xg_per_min = total_xg / max(live.minute, 1)
        remaining_xg = xg_per_min * remaining_min

        # Expected additional goals given current pace + small uplift if score < 3
        lam = remaining_xg
        # Probability of at least (3 - already) more goals
        need = 3 - already
        prob = 1.0 - sum(math.exp(-lam) * lam**k / math.factorial(k) for k in range(need))
        prob = _clamp(prob)
        confidence = round(prob * 100)
        triggered = confidence >= int(self.p("min_confidence", self.default_min_confidence))

        return StrategyResult(
            triggered=triggered,
            market="over_2.5",
            pick="yes",
            probability=prob,
            confidence=confidence,
            risk=_risk_from_confidence(confidence),
            reasoning=(
                f"{live.minute}': total={already}, xG={total_xg:.2f}, "
                f"очікуваний залишковий xG≈{remaining_xg:.2f}; "
                f"потрібно ще {need} гол(и)."
            ),
            minute=live.minute,
            features={
                "current_total_goals": already,
                "current_total_xg": total_xg,
                "remaining_xg": remaining_xg,
                "goals_needed": need,
            },
        )
