"""Strategy #2 — Fouls / Yellow cards Over.

Trigger when both teams (a) are aggressive historically, (b) the referee is
strict and (c) the live pace of fouls / cards is already above average.
"""

from __future__ import annotations

from afp.schemas.match import MatchSnapshot
from afp.strategies.base import BaseStrategy, StrategyResult, _clamp, _risk_from_confidence


class FoulsAndCards(BaseStrategy):
    key = "fouls_cards"
    name = "Фоли / жовті картки ТБ"
    description = (
        "Агресивні команди, дербі, суворий суддя і вищий за норму темп карток — "
        "очікуємо ТБ карток / фолів."
    )
    default_min_confidence = 55

    def evaluate(self, snapshot: MatchSnapshot) -> StrategyResult:
        live = snapshot.live
        pre = snapshot.pre_match

        # Pre-match version
        if live is None or snapshot.status != "live":
            if pre is None:
                return StrategyResult.skip("no data")
            return self._pre_match(snapshot, pre)

        # Live version
        return self._live(snapshot, live, pre)

    # ------------------------------------------------------------------

    def _pre_match(self, snapshot: MatchSnapshot, pre) -> StrategyResult:
        min_avg_yel = float(self.p("min_team_avg_yellow", 2.0))
        min_ref = float(self.p("min_referee_strictness", 4.0))

        home_yel = pre.home_form.avg_yellow or 0
        away_yel = pre.away_form.avg_yellow or 0
        avg_pair = (home_yel + away_yel) / 2

        score = 0.0
        score += 0.4 * (avg_pair >= min_avg_yel)
        score += 0.2 * pre.is_derby
        score += 0.3 * (
            (pre.referee_strictness or 0) >= min_ref if pre.referee_strictness else 0
        )

        prob = _clamp(0.45 + score)
        confidence = round(prob * 100)
        triggered = confidence >= int(self.p("min_confidence", self.default_min_confidence))
        return StrategyResult(
            triggered=triggered,
            market="over_4.5_yellow",
            pick="yes",
            probability=prob,
            confidence=confidence,
            risk=_risk_from_confidence(confidence),
            reasoning=(
                f"Pre-match: середні ЖК команд {home_yel:.1f}/{away_yel:.1f}, "
                f"дербі={pre.is_derby}, "
                f"суддя={pre.referee_strictness if pre.referee_strictness is not None else 'n/a'}."
            ),
            features={
                "home_avg_yellow": home_yel,
                "away_avg_yellow": away_yel,
                "is_derby": pre.is_derby,
                "referee_strictness": pre.referee_strictness,
            },
        )

    def _live(self, snapshot: MatchSnapshot, live, pre) -> StrategyResult:
        total_fouls = live.home_fouls + live.away_fouls
        total_yel = live.home_yellow + live.away_yellow
        total_red = live.home_red + live.away_red

        fouls_per_min = total_fouls / max(live.minute, 1)
        cards_per_min = (total_yel + 2 * total_red) / max(live.minute, 1)

        # Pace thresholds (typical EPL: ~22 fouls / match → 0.24 / min)
        min_pace_fouls = float(self.p("min_pace_fouls_per_min", 0.27))
        min_pace_cards = float(self.p("min_pace_cards_per_min", 0.06))

        checks = [
            ("foul_pace", fouls_per_min >= min_pace_fouls),
            ("card_pace", cards_per_min >= min_pace_cards),
            ("derby", bool(pre.is_derby) if pre else False),
        ]
        passed = sum(1 for _, ok in checks if ok)

        # Expected remaining cards by projection.
        projected_yel = total_yel + cards_per_min * (90 - live.minute)
        prob = _clamp(0.40 + 0.10 * passed + 0.04 * (projected_yel - 4))
        confidence = round(prob * 100)
        triggered = passed >= 2 and confidence >= int(self.p("min_confidence", self.default_min_confidence))

        return StrategyResult(
            triggered=triggered,
            market="over_4.5_yellow",
            pick="yes",
            probability=prob,
            confidence=confidence,
            risk=_risk_from_confidence(confidence),
            reasoning=(
                f"{live.minute}': fouls={total_fouls} ({fouls_per_min:.2f}/min), "
                f"yel={total_yel}, red={total_red}, "
                f"projected total YEL≈{projected_yel:.1f}"
            ),
            minute=live.minute,
            features={
                "total_fouls": total_fouls,
                "total_yellow": total_yel,
                "total_red": total_red,
                "fouls_per_min": fouls_per_min,
                "cards_per_min": cards_per_min,
                "projected_yellow_total": projected_yel,
                "checks_passed": passed,
            },
        )
