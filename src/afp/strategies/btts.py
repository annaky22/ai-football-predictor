"""Strategy #5 — BTTS Predictor (Both Teams To Score).

Pre-match: weak defences (high xGA), strong attacks, historical BTTS streak.
Live: at least one team has already scored OR generated significant xG; the
other side also creates chances.
"""

from __future__ import annotations

from afp.schemas.match import MatchSnapshot
from afp.strategies.base import BaseStrategy, StrategyResult, _clamp, _risk_from_confidence


class BttsPredictor(BaseStrategy):
    key = "btts"
    name = "BTTS — обидві забивають"
    description = (
        "Слабкі оборони (xGA), серії BTTS у обох команд, у лайві — двосторонні шанси."
    )
    default_min_confidence = 60

    def evaluate(self, snapshot: MatchSnapshot) -> StrategyResult:
        pre = snapshot.pre_match
        live = snapshot.live

        if live is not None and snapshot.status == "live":
            return self._live(snapshot, live, pre)
        if pre is not None:
            return self._pre(snapshot, pre)
        return StrategyResult.skip("no data")

    def _pre(self, snapshot: MatchSnapshot, pre) -> StrategyResult:
        h_btts = pre.home_form.btts_pct or 0
        a_btts = pre.away_form.btts_pct or 0
        h_xga = pre.home_form.avg_xga or 0
        a_xga = pre.away_form.avg_xga or 0
        h_xg = pre.home_form.avg_xg or 0
        a_xg = pre.away_form.avg_xg or 0

        min_btts_pct = float(self.p("min_btts_pct", 55))
        min_avg_xg = float(self.p("min_avg_xg", 1.2))

        checks = [
            ("home_btts", h_btts >= min_btts_pct),
            ("away_btts", a_btts >= min_btts_pct),
            ("home_attack", h_xg >= min_avg_xg),
            ("away_attack", a_xg >= min_avg_xg),
            ("home_defence_weak", h_xga >= 1.1),
            ("away_defence_weak", a_xga >= 1.1),
        ]
        passed = sum(1 for _, ok in checks if ok)
        prob = _clamp(0.45 + 0.06 * passed)
        confidence = round(prob * 100)
        triggered = passed >= 4 and confidence >= int(self.p("min_confidence", self.default_min_confidence))

        return StrategyResult(
            triggered=triggered,
            market="btts",
            pick="yes",
            probability=prob,
            confidence=confidence,
            risk=_risk_from_confidence(confidence),
            reasoning=(
                f"Pre-match BTTS: дом={h_btts:.0f}%, гост={a_btts:.0f}%, "
                f"xG {h_xg:.2f}/{a_xg:.2f}, xGA {h_xga:.2f}/{a_xga:.2f}."
            ),
            features={
                "home_btts_pct": h_btts,
                "away_btts_pct": a_btts,
                "home_avg_xg": h_xg,
                "away_avg_xg": a_xg,
                "home_avg_xga": h_xga,
                "away_avg_xga": a_xga,
                "checks_passed": passed,
            },
        )

    def _live(self, snapshot: MatchSnapshot, live, pre) -> StrategyResult:
        if live.minute < int(self.p("min_minute", 20)):
            return StrategyResult.skip(f"too early ({live.minute}')")

        scored_home = live.home_score > 0
        scored_away = live.away_score > 0
        if scored_home and scored_away:
            return StrategyResult.skip("BTTS already")

        # Estimate probability each team scores in remaining time.
        minutes_left = max(0, 95 - live.minute)
        h_remaining = (live.home_xg / max(live.minute, 1)) * minutes_left
        a_remaining = (live.away_xg / max(live.minute, 1)) * minutes_left

        # Simple Poisson-ish: 1 - exp(-rate)
        import math

        p_home = 1 - math.exp(-h_remaining)
        p_away = 1 - math.exp(-a_remaining)

        if scored_home:
            prob = p_away
        elif scored_away:
            prob = p_home
        else:
            prob = p_home * p_away

        # BTTS habit boost from pre-match form
        habit = 0.0
        if pre:
            habit = max(pre.home_form.btts_pct or 0, pre.away_form.btts_pct or 0) / 100.0
            prob = _clamp(prob * (0.7 + 0.6 * habit))

        prob = _clamp(prob)
        confidence = round(prob * 100)
        triggered = confidence >= int(self.p("min_confidence", self.default_min_confidence))

        return StrategyResult(
            triggered=triggered,
            market="btts",
            pick="yes",
            probability=prob,
            confidence=confidence,
            risk=_risk_from_confidence(confidence),
            reasoning=(
                f"{live.minute}': {live.home_score}-{live.away_score}, "
                f"xG {live.home_xg:.2f}/{live.away_xg:.2f}. "
                f"P(дом гол)={p_home:.2f}, P(гост гол)={p_away:.2f}."
            ),
            minute=live.minute,
            features={
                "p_home_scores": p_home,
                "p_away_scores": p_away,
                "minutes_left": minutes_left,
                "btts_habit_pct": habit * 100,
            },
        )
