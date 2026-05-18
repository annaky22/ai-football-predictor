"""Fotmob live provider.

Fotmob ships a public-ish JSON API at ``www.fotmob.com/api``. Endpoints
relevant for live data:

* ``/matches?date=YYYYMMDD`` — schedule of all matches for a day, grouped
  by league. Each match has ``status.liveTime`` (minute) and
  ``status.utcTime`` (kickoff). Live matches have ``status.started == True``
  and ``status.finished == False``.
* ``/matchDetails?matchId={id}`` — full match payload including header,
  general stats, shots, and lineup.

Fotmob recently introduced an ``x-mas`` signed header for some endpoints,
but ``/matches`` and ``/matchDetails`` still respond to plain JSON GETs
with a browser-like User-Agent in practice. If they ever start rejecting
plain requests, swap the fetcher backend to ``cloudscraper``.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

from afp.live.base import LiveProvider, ProviderError
from afp.live.fetcher import FetchError, HttpFetcher
from afp.live.providers._pressure import derive_pressure, to_float, to_int
from afp.live.types import LiveMatchHeader
from afp.logger import get_logger
from afp.schemas.match import LiveStats, MatchSnapshot

log = get_logger("live.fotmob")

DEFAULT_BASE = "https://www.fotmob.com/api"
FOTMOB_REFERER = "https://www.fotmob.com/"


class FotmobProvider(LiveProvider):
    """Async client for Fotmob's JSON API."""

    name = "fotmob"

    def __init__(
        self,
        fetcher: HttpFetcher | None = None,
        *,
        base_url: str = DEFAULT_BASE,
    ) -> None:
        super().__init__(fetcher or HttpFetcher(referer=FOTMOB_REFERER))
        self._base = base_url.rstrip("/")

    # ------------------------------------------------------------------
    # raw HTTP

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = f"{self._base}{path}"
        try:
            return await self._fetcher.get_json(url, params=params)
        except FetchError as exc:
            raise ProviderError(f"fotmob GET {path} failed: {exc}", status=exc.status) from exc

    # ------------------------------------------------------------------
    # LiveProvider interface

    async def list_live_matches(self) -> list[LiveMatchHeader]:
        today = datetime.now(UTC).strftime("%Y%m%d")
        data = await self._get("/matches", params={"date": today})
        if not isinstance(data, dict):
            raise ProviderError("fotmob /matches returned non-object payload")

        out: list[LiveMatchHeader] = []
        for league in data.get("leagues") or []:
            league_name = league.get("name")
            for match in league.get("matches") or []:
                status = match.get("status") or {}
                if not status.get("started") or status.get("finished"):
                    continue
                try:
                    out.append(self._header_from_match(match, league_name))
                except Exception as exc:
                    log.warning("skip fotmob match {}: {}", match.get("id"), exc)
        return out

    async def get_match_snapshot(self, header: LiveMatchHeader) -> MatchSnapshot:
        match_id = header.raw_id or header.external_id
        data = await self._get("/matchDetails", params={"matchId": match_id})
        if not isinstance(data, dict):
            raise ProviderError("fotmob /matchDetails returned non-object payload")

        live = self._build_live_stats(data, header.minute or 0)
        league = (
            (data.get("header") or {}).get("status", {}).get("leagueName")
            or (data.get("general") or {}).get("leagueName")
            or header.league
        )
        return MatchSnapshot(
            source=self.name,
            external_id=str(match_id),
            league=league,
            season=str((data.get("general") or {}).get("parentLeagueSeason") or ""),
            kickoff_at=header.kickoff_at,
            home_team=header.home_team,
            away_team=header.away_team,
            status="live",
            live=live,
            raw={"matchDetails": data},
        )

    # ------------------------------------------------------------------
    # helpers

    @staticmethod
    def _header_from_match(match: dict[str, Any], league_name: str | None) -> LiveMatchHeader:
        status = match.get("status") or {}
        home = (match.get("home") or {}).get("name") or "?"
        away = (match.get("away") or {}).get("name") or "?"
        live_time = status.get("liveTime") or {}
        minute = to_int(live_time.get("short") or live_time.get("long")) if live_time else 0
        kickoff_str = status.get("utcTime")
        kickoff = None
        if isinstance(kickoff_str, str):
            try:
                kickoff = datetime.fromisoformat(kickoff_str.replace("Z", "+00:00"))
            except ValueError:
                kickoff = None
        return LiveMatchHeader(
            provider="fotmob",
            external_id=str(match["id"]),
            raw_id=str(match["id"]),
            home_team=home,
            away_team=away,
            league=league_name,
            minute=minute or None,
            home_score=to_int((match.get("home") or {}).get("score")),
            away_score=to_int((match.get("away") or {}).get("score")),
            kickoff_at=kickoff,
        )

    @staticmethod
    def _stat_value(stats_section: Any, title: str) -> tuple[Any, Any]:
        """Walk Fotmob's ``content.stats`` block and return (home, away)."""

        if not isinstance(stats_section, list):
            return (None, None)
        wanted = title.lower()
        for group in stats_section:
            if not isinstance(group, dict):
                continue
            for stat in group.get("stats") or []:
                if not isinstance(stat, dict):
                    continue
                name = (stat.get("title") or stat.get("key") or "").lower()
                if name == wanted:
                    values = stat.get("stats") or stat.get("statsValues") or []
                    if isinstance(values, list) and len(values) >= 2:
                        return values[0], values[1]
        return (None, None)

    def _build_live_stats(self, data: dict[str, Any], minute_hint: int) -> LiveStats:
        header = data.get("header") or {}
        teams = header.get("teams") or []
        home_score = teams[0].get("score") if len(teams) > 0 else 0
        away_score = teams[1].get("score") if len(teams) > 1 else 0

        status = header.get("status") or {}
        live_time = status.get("liveTime") or {}
        minute = to_int(live_time.get("short") or live_time.get("long")) or minute_hint

        content = data.get("content") or {}
        stats_section = (content.get("stats") or {}).get("stats") if isinstance(content.get("stats"), dict) else content.get("stats")

        h_shots, a_shots = self._stat_value(stats_section, "Total shots")
        h_sot, a_sot = self._stat_value(stats_section, "Shots on target")
        h_da, a_da = self._stat_value(stats_section, "Big chances")
        h_corn, a_corn = self._stat_value(stats_section, "Corners")
        h_fouls, a_fouls = self._stat_value(stats_section, "Fouls committed")
        h_yel, a_yel = self._stat_value(stats_section, "Yellow cards")
        h_red, a_red = self._stat_value(stats_section, "Red cards")
        h_poss, a_poss = self._stat_value(stats_section, "Ball possession")
        h_xg, a_xg = self._stat_value(stats_section, "Expected goals (xG)")
        if h_xg is None:
            h_xg, a_xg = self._stat_value(stats_section, "Expected goals")

        live = LiveStats(
            minute=minute,
            home_score=to_int(home_score),
            away_score=to_int(away_score),
            home_xg=to_float(h_xg),
            away_xg=to_float(a_xg),
            home_shots=to_int(h_shots),
            away_shots=to_int(a_shots),
            home_shots_on_target=to_int(h_sot),
            away_shots_on_target=to_int(a_sot),
            home_dangerous_attacks=to_int(h_da),
            away_dangerous_attacks=to_int(a_da),
            home_corners=to_int(h_corn),
            away_corners=to_int(a_corn),
            home_fouls=to_int(h_fouls),
            away_fouls=to_int(a_fouls),
            home_yellow=to_int(h_yel),
            away_yellow=to_int(a_yel),
            home_red=to_int(h_red),
            away_red=to_int(a_red),
            home_possession=to_float(h_poss) or 50.0,
            away_possession=to_float(a_poss) or 50.0,
        )
        live.pressure_index, live.momentum = derive_pressure(live)
        return live

    # ------------------------------------------------------------------
    # internal warmup hook for tests

    async def _gather_first(self, headers: list[LiveMatchHeader]) -> list[MatchSnapshot]:
        return await asyncio.gather(*(self.get_match_snapshot(h) for h in headers))
