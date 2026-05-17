"""Strategy #7 — Underdog Pressure.

When the pre-match underdog (lower Elo) shows unexpectedly high attacking
output (shots, xG, dangerous attacks, momentum), a result or BTTS becomes
likely. The signal is "underdog stays unbeaten" / "underdog scores".
"""

from __future__ import annotations

from afp.schemas.match import MatchSnapshot
from afp.strategies.base import BaseStrategy, StrategyResult, _clamp, _risk_from_confidence


class UnderdogPressure(BaseStrategy):
    key = "underdog_pressure"
    name = "Underdog Pressure"
    description = (
        "Аутсайдер за Elo неочікувано домінує по shots/xG/DA/momentum — "
        "ловимо «не програє» або «забʼє»."
    )
    default_min_confidence = 55

    def evaluate(self, snapshot: MatchSnapshot) -> StrategyResult:
        live = snapshot.live
        pre = snapshot.pre_match
        if live is None or snapshot.status != "live":
            return StrategyResult.skip("no live data")
        if pre is None or pre.home_elo is None or pre.away_elo is None:
            return StrategyResult.skip("no Elo info")

        elo_gap = pre.home_elo - pre.away_elo
        min_gap = float(self.p("min_elo_gap", 50))
        if abs(elo_gap) < min_gap:
            return StrategyResult.skip("teams too close")

        if elo_gap > 0:
            # Home is the favourite → underdog = away
            underdog = snapshot.away_team
            u_shots = live.away_shots
            u_xg = live.away_xg
            u_da = live.away_dangerous_attacks
            f_shots = live.home_shots
            f_xg = live.home_xg
            momentum_for_underdog = -live.momentum
        else:
            underdog = snapshot.home_team
            u_shots = live.home_shots
            u_xg = live.home_xg
            u_da = live.home_dangerous_attacks
            f_shots = live.away_shots
            f_xg = live.away_xg
            momentum_for_underdog = live.momentum

        # Underdog must "punch above weight"
        shots_edge = u_shots - f_shots
        xg_edge = u_xg - f_xg
        checks = [
            ("shots_edge", shots_edge >= int(self.p("min_shots_edge", 1))),
            ("xg_edge", xg_edge >= float(self.p("min_xg_edge", 0.2))),
            ("momentum", momentum_for_underdog >= float(self.p("min_momentum", 10))),
            ("danger", u_da >= int(self.p("min_danger", 6))),
        ]
        passed = sum(1 for _, ok in checks if ok)

        prob = _clamp(0.40 + 0.07 * passed + 0.0005 * abs(elo_gap))
        confidence = round(prob * 100)
        triggered = passed >= 3 and confidence >= int(self.p("min_confidence", self.default_min_confidence))

        # Market: if scoreline favours underdog already → "double chance underdog"; else BTTS or underdog scores.
        if elo_gap > 0:  # underdog is away
            market = "double_chance_away_draw" if live.away_score >= live.home_score else "away_to_score"
        else:
            market = "double_chance_home_draw" if live.home_score >= live.away_score else "home_to_score"

        return StrategyResult(
            triggered=triggered,
            market=market,
            pick="yes",
            probability=prob,
            confidence=confidence,
            risk=_risk_from_confidence(confidence),
            reasoning=(
                f"{live.minute}': аутсайдер {underdog} тисне: shots {u_shots}-{f_shots}, "
                f"xG {u_xg:.2f}-{f_xg:.2f}, DA={u_da}, momentum_for_underdog={momentum_for_underdog:.1f}, "
                f"Elo gap={elo_gap:.0f}."
            ),
            minute=live.minute,
            features={
                "underdog": underdog,
                "shots_edge": shots_edge,
                "xg_edge": xg_edge,
                "underdog_dangerous_attacks": u_da,
                "momentum_for_underdog": momentum_for_underdog,
                "elo_gap": elo_gap,
                "checks_passed": passed,
            },
        )
