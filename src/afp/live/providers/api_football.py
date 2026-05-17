"""API-Football live provider.

`api-football.com <https://www.api-football.com/>`__ is a paid API. The
provider is wired up but disabled at construction time unless the user
supplies an ``API_FOOTBALL_KEY``. When enabled it queries:

* ``GET /fixtures?live=all`` — list of live fixtures with score and minute.
* ``GET /fixtures/statistics?fixture={id}`` — full per-team stats.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from afp.live.base import LiveProvider, ProviderError
from afp.live.fetcher import FetchError, HttpFetcher
from afp.live.providers._pressure import derive_pressure, to_float, to_int
from afp.live.types import LiveMatchHeader
from afp.logger import get_logger
from afp.schemas.match import LiveStats, MatchSnapshot

log = get_logger("live.api_football")

DEFAULT_BASE = "https://v3.football.api-sports.io"


class ApiFootballProvider(LiveProvider):
    """Paid REST API. Inactive unless ``api_key`` is provided."""

    name = "api_football"

    def __init__(
        self,
        api_key: str | None,
        fetcher: HttpFetcher | None = None,
        *,
        base_url: str = DEFAULT_BASE,
    ) -> None:
        extra = {"x-apisports-key": api_key} if api_key else {}
        super().__init__(
            fetcher or HttpFetcher(referer=None, extra_headers=extra)
        )
        self._base = base_url.rstrip("/")
        self._api_key = api_key
        if not api_key:
            self.enabled = False
            self.disabled_reason = "API_FOOTBALL_KEY is not set in .env"

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        if not self._api_key:
            raise ProviderError("api-football is disabled (no API key)", status=None)
        url = f"{self._base}{path}"
        try:
            return await self._fetcher.get_json(url, params=params)
        except FetchError as exc:
            raise ProviderError(
                f"api-football GET {path} failed: {exc}", status=exc.status
            ) from exc

    async def list_live_matches(self) -> list[LiveMatchHeader]:
        data = await self._get("/fixtures", params={"live": "all"})
        if not isinstance(data, dict):
            raise ProviderError("api-football /fixtures returned non-object payload")
        out: list[LiveMatchHeader] = []
        for row in data.get("response") or []:
            try:
                out.append(self._header_from_row(row))
            except Exception as exc:
                log.warning("skip api-football fixture: {}", exc)
        return out

    async def get_match_snapshot(self, header: LiveMatchHeader) -> MatchSnapshot:
        match_id = header.raw_id or header.external_id
        fixture = await self._get("/fixtures", params={"id": match_id})
        stats = await self._get("/fixtures/statistics", params={"fixture": match_id})

        live = self._build_live_stats(fixture, stats, header.minute or 0)
        return MatchSnapshot(
            source=self.name,
            external_id=str(match_id),
            league=header.league,
            season=header.season,
            kickoff_at=header.kickoff_at,
            home_team=header.home_team,
            away_team=header.away_team,
            status="live",
            live=live,
            raw={"fixture": fixture, "stats": stats},
        )

    # ------------------------------------------------------------------
    # helpers

    @staticmethod
    def _header_from_row(row: dict[str, Any]) -> LiveMatchHeader:
        fixture = row.get("fixture") or {}
        teams = row.get("teams") or {}
        goals = row.get("goals") or {}
        league_block = row.get("league") or {}
        status_block = fixture.get("status") or {}
        minute = to_int(status_block.get("elapsed"))
        kickoff_str = fixture.get("date")
        kickoff = None
        if isinstance(kickoff_str, str):
            try:
                kickoff = datetime.fromisoformat(kickoff_str.replace("Z", "+00:00"))
            except ValueError:
                kickoff = None
        return LiveMatchHeader(
            provider="api_football",
            external_id=str(fixture["id"]),
            raw_id=str(fixture["id"]),
            home_team=(teams.get("home") or {}).get("name") or "?",
            away_team=(teams.get("away") or {}).get("name") or "?",
            league=league_block.get("name"),
            season=str(league_block.get("season") or ""),
            minute=minute or None,
            home_score=to_int(goals.get("home")),
            away_score=to_int(goals.get("away")),
            kickoff_at=kickoff,
        )

    @staticmethod
    def _pick(stats_for_team: list[dict[str, Any]], stat_type: str) -> Any:
        for item in stats_for_team:
            if (item.get("type") or "").lower() == stat_type.lower():
                return item.get("value")
        return None

    def _build_live_stats(
        self,
        fixture_payload: dict[str, Any],
        stats_payload: dict[str, Any],
        minute_hint: int,
    ) -> LiveStats:
        fixture_rows = fixture_payload.get("response") or []
        fixture = fixture_rows[0] if fixture_rows else {}
        goals = fixture.get("goals") or {}
        status_block = (fixture.get("fixture") or {}).get("status") or {}
        minute = to_int(status_block.get("elapsed")) or minute_hint

        teams = fixture.get("teams") or {}
        home_id = (teams.get("home") or {}).get("id")
        rows = stats_payload.get("response") or []
        home_stats: list[dict[str, Any]] = []
        away_stats: list[dict[str, Any]] = []
        for r in rows:
            team = r.get("team") or {}
            if team.get("id") == home_id:
                home_stats = r.get("statistics") or []
            else:
                away_stats = r.get("statistics") or []

        live = LiveStats(
            minute=minute,
            home_score=to_int(goals.get("home")),
            away_score=to_int(goals.get("away")),
            home_xg=to_float(self._pick(home_stats, "expected_goals")),
            away_xg=to_float(self._pick(away_stats, "expected_goals")),
            home_shots=to_int(self._pick(home_stats, "Total Shots")),
            away_shots=to_int(self._pick(away_stats, "Total Shots")),
            home_shots_on_target=to_int(self._pick(home_stats, "Shots on Goal")),
            away_shots_on_target=to_int(self._pick(away_stats, "Shots on Goal")),
            home_corners=to_int(self._pick(home_stats, "Corner Kicks")),
            away_corners=to_int(self._pick(away_stats, "Corner Kicks")),
            home_fouls=to_int(self._pick(home_stats, "Fouls")),
            away_fouls=to_int(self._pick(away_stats, "Fouls")),
            home_yellow=to_int(self._pick(home_stats, "Yellow Cards")),
            away_yellow=to_int(self._pick(away_stats, "Yellow Cards")),
            home_red=to_int(self._pick(home_stats, "Red Cards")),
            away_red=to_int(self._pick(away_stats, "Red Cards")),
            home_possession=to_float(
                str(self._pick(home_stats, "Ball Possession") or "").rstrip("%")
            )
            or 50.0,
            away_possession=to_float(
                str(self._pick(away_stats, "Ball Possession") or "").rstrip("%")
            )
            or 50.0,
        )
        live.pressure_index, live.momentum = derive_pressure(live)
        return live
