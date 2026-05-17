"""Pre-match data scraper that wraps the :mod:`soccerdata` package.

soccerdata classes are synchronous and slow on first call (they hit the live
sites + Selenium for FBref/SoFIFA/WhoScored). We therefore:

* Run them in a thread pool (``anyio.to_thread.run_sync``).
* Cache results in memory for one process-lifetime to avoid repeated network
  hits. soccerdata itself also caches to disk in ``SOCCERDATA_DIR``.
"""

from __future__ import annotations

import os
from typing import Any

import pandas as pd
from anyio import to_thread

from afp.config import get_settings
from afp.logger import get_logger
from afp.schemas.match import PreMatchStats, TeamForm

log = get_logger("prematch")

# Set the env var before importing soccerdata so the package picks it up.
_settings = get_settings()
os.environ.setdefault("SOCCERDATA_DIR", _settings.soccerdata_dir)

try:
    import soccerdata as sd  # type: ignore
except Exception as exc:  # pragma: no cover - import-time
    log.warning("soccerdata not importable: {}", exc)
    sd = None  # type: ignore


_MEMO_FORM: dict[tuple[str, str, str, int], TeamForm] = {}


def _series_mean(s: pd.Series) -> float | None:
    if s is None or len(s) == 0:
        return None
    try:
        v = float(s.mean(skipna=True))
        return None if pd.isna(v) else v
    except Exception:
        return None


def _compute_form_from_understat(
    league: str, season: str, team: str, last_n: int = 10
) -> TeamForm | None:
    if sd is None:
        return None
    try:
        client = sd.Understat(leagues=league, seasons=season)
        schedule = client.read_schedule()
    except Exception as exc:
        log.warning("Understat read_schedule failed: {}", exc)
        return None

    df = schedule.reset_index() if hasattr(schedule, "reset_index") else schedule
    if df.empty:
        return None

    df["home_team"] = df.get("home_team", df.get("Home"))
    df["away_team"] = df.get("away_team", df.get("Away"))
    df = df.dropna(subset=["home_team", "away_team"])

    team_games = df[(df["home_team"] == team) | (df["away_team"] == team)]
    if team_games.empty:
        return None

    team_games = team_games.sort_values(by=team_games.columns[0]).tail(last_n)

    wins = draws = losses = gf = ga = 0
    streak: list[str] = []
    btts_count = over_2_5 = 0
    for _, row in team_games.iterrows():
        hg = int(row.get("home_goals", row.get("HomeGoals", 0)) or 0)
        ag = int(row.get("away_goals", row.get("AwayGoals", 0)) or 0)
        is_home = row["home_team"] == team
        team_g, opp_g = (hg, ag) if is_home else (ag, hg)
        gf += team_g
        ga += opp_g
        if team_g > opp_g:
            wins += 1
            streak.append("W")
        elif team_g == opp_g:
            draws += 1
            streak.append("D")
        else:
            losses += 1
            streak.append("L")
        if hg > 0 and ag > 0:
            btts_count += 1
        if hg + ag > 2:
            over_2_5 += 1

    n = len(team_games)
    return TeamForm(
        team=team,
        matches_played=n,
        wins=wins,
        draws=draws,
        losses=losses,
        goals_for=gf,
        goals_against=ga,
        avg_xg=_series_mean(team_games.get("home_xg")) if "home_xg" in team_games else None,
        avg_xga=_series_mean(team_games.get("away_xg")) if "away_xg" in team_games else None,
        btts_pct=100.0 * btts_count / n if n else None,
        over_2_5_pct=100.0 * over_2_5 / n if n else None,
        streak="".join(streak[-5:]),
    )


class PreMatchScraper:
    """Asynchronous facade over ``soccerdata`` for pre-match aggregation."""

    async def get_team_form(
        self,
        league: str,
        season: str,
        team: str,
        last_n: int = 10,
    ) -> TeamForm | None:
        key = (league, season, team, last_n)
        if key in _MEMO_FORM:
            return _MEMO_FORM[key]

        form = await to_thread.run_sync(
            _compute_form_from_understat, league, season, team, last_n
        )
        if form is not None:
            _MEMO_FORM[key] = form
        return form

    async def get_clubelo(self, team: str) -> float | None:
        if sd is None:
            return None

        def _read() -> float | None:
            try:
                elo = sd.ClubElo()
                df = elo.read_team_history(team)
                if df is None or df.empty:
                    return None
                return float(df.iloc[-1].get("elo", 0)) or None
            except Exception as exc:
                log.warning("ClubElo failed for {}: {}", team, exc)
                return None

        return await to_thread.run_sync(_read)

    async def build_pre_match(
        self, league: str, season: str, home_team: str, away_team: str
    ) -> PreMatchStats:
        """Build a best-effort PreMatchStats from soccerdata sources."""

        home_form = await self.get_team_form(league, season, home_team) or TeamForm(
            team=home_team
        )
        away_form = await self.get_team_form(league, season, away_team) or TeamForm(
            team=away_team
        )
        home_elo = await self.get_clubelo(home_team)
        away_elo = await self.get_clubelo(away_team)

        return PreMatchStats(
            home_form=home_form,
            away_form=away_form,
            home_elo=home_elo,
            away_elo=away_elo,
            avg_total_goals=None
            if home_form.matches_played == 0
            else (home_form.goals_for + home_form.goals_against) / max(home_form.matches_played, 1),
        )

    # ------------------------------------------------------------------
    # League helpers exposed to UI / API

    async def list_supported_leagues(self) -> list[str]:
        if sd is None:
            return []

        def _list() -> list[str]:
            try:
                # Use Understat as it covers Big-5 + a few extras.
                return list(sd.Understat().available_leagues())
            except Exception as exc:
                log.warning("list_supported_leagues failed: {}", exc)
                return []

        return await to_thread.run_sync(_list)

    async def get_schedule(self, league: str, season: str) -> list[dict[str, Any]]:
        if sd is None:
            return []

        def _read() -> list[dict[str, Any]]:
            try:
                client = sd.Understat(leagues=league, seasons=season)
                df = client.read_schedule()
                df = df.reset_index() if hasattr(df, "reset_index") else df
                df = df.fillna("")
                return df.to_dict(orient="records")
            except Exception as exc:
                log.warning("get_schedule failed: {}", exc)
                return []

        return await to_thread.run_sync(_read)
