"""Strategy #3 — Corners under pressure.

Idea: the favourite (by Elo) is losing or drawing, generating a lot of
attacking pressure (shots, dangerous attacks, possession high). Such matches
tend to produce many more corners than baseline.
"""

from __future__ import annotations

from afp.schemas.match import MatchSnapshot
from afp.strategies.base import BaseStrategy, StrategyResult, _clamp, _risk_from_confidence


class CornersPressure(BaseStrategy):
    key = "corners_pressure"
    name = "Кутові під тиском"
    description = (
        "Фаворит програє/нічия, домінує по shots/possession/DA — очікуємо ТБ кутових "
        "або наступний кутовий за фаворитом."
    )
    default_min_confidence = 55

    def evaluate(self, snapshot: MatchSnapshot) -> StrategyResult:
        live = snapshot.live
        if live is None or snapshot.status != "live":
            return StrategyResult.skip("no live data")

        if live.minute < int(self.p("min_minute", 30)):
            return StrategyResult.skip(f"too early ({live.minute}')")

        pre = snapshot.pre_match
        home_fav = False
        away_fav = False
        if pre and pre.home_elo and pre.away_elo:
            if pre.home_elo - pre.away_elo > 40:
                home_fav = True
            elif pre.away_elo - pre.home_elo > 40:
                away_fav = True

        # Determine pressing team:
        # - prefer the favourite if behind / drawing
        # - else fall back to the team with higher possession + shots
        chasing_home = home_fav and live.home_score <= live.away_score
        chasing_away = away_fav and live.away_score <= live.home_score

        if chasing_home:
            team = snapshot.home_team
            poss = live.home_possession
            shots = live.home_shots
            da = live.home_dangerous_attacks
            corners = live.home_corners
            opp_corners = live.away_corners
        elif chasing_away:
            team = snapshot.away_team
            poss = live.away_possession
            shots = live.away_shots
            da = live.away_dangerous_attacks
            corners = live.away_corners
            opp_corners = live.home_corners
        else:
            # No Elo info — pick team with highest aggression
            home_score = live.home_shots + 0.5 * live.home_dangerous_attacks
            away_score = live.away_shots + 0.5 * live.away_dangerous_attacks
            if home_score >= away_score:
                team = snapshot.home_team
                poss, shots, da, corners, opp_corners = (
                    live.home_possession, live.home_shots, live.home_dangerous_attacks,
                    live.home_corners, live.away_corners,
                )
            else:
                team = snapshot.away_team
                poss, shots, da, corners, opp_corners = (
                    live.away_possession, live.away_shots, live.away_dangerous_attacks,
                    live.away_corners, live.home_corners,
                )

        # Heuristic checks
        min_poss = float(self.p("min_possession", 55))
        min_shots = int(self.p("min_shots", 6))
        min_pressure = float(self.p("min_pressure_index", 40))

        checks = [
            ("possession", poss >= min_poss),
            ("shots", shots >= min_shots),
            ("pressure", live.pressure_index >= min_pressure),
            ("corner_advantage", corners >= opp_corners),
        ]
        passed = sum(1 for _, ok in checks if ok)

        # Project total corners
        corners_per_min = (live.home_corners + live.away_corners) / max(live.minute, 1)
        projected_total = corners_per_min * 90
        line = float(self.p("corner_line", 9.5))

        prob = _clamp(0.40 + 0.08 * passed + 0.04 * (projected_total - line))
        confidence = round(prob * 100)
        triggered = passed >= 3 and confidence >= int(self.p("min_confidence", self.default_min_confidence))

        return StrategyResult(
            triggered=triggered,
            market=f"over_{line}_corners",
            pick="yes",
            probability=prob,
            confidence=confidence,
            risk=_risk_from_confidence(confidence),
            reasoning=(
                f"{live.minute}': пресингує {team}. possession={poss:.0f}%, "
                f"shots={shots}, DA={da}, corners={corners}-{opp_corners}, "
                f"projected total corners≈{projected_total:.1f} vs line {line}."
            ),
            minute=live.minute,
            features={
                "pressing_team": team,
                "possession": poss,
                "shots": shots,
                "dangerous_attacks": da,
                "corners_for": corners,
                "corners_against": opp_corners,
                "projected_total_corners": projected_total,
                "line": line,
                "checks_passed": passed,
            },
        )
