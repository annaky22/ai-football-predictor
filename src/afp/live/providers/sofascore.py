"""Sofascore live provider (refactored on top of the new abstraction)."""

from __future__ import annotations

import asyncio
from typing import Any

from afp.live.base import LiveProvider, ProviderError
from afp.live.fetcher import FetchError, HttpFetcher
from afp.live.providers._pressure import derive_pressure, to_float, to_int
from afp.live.types import LiveMatchHeader
from afp.logger import get_logger
from afp.schemas.match import LiveStats, MatchSnapshot

log = get_logger("live.sofascore")

DEFAULT_BASE = "https://api.sofascore.com/api/v1"
SOFASCORE_REFERER = "https://www.sofascore.com/"


def _safe(stat_block: list[dict[str, Any]] | None, name: str) -> tuple[Any, Any]:
    if not stat_block:
        return (None, None)
    for item in stat_block:
        if item.get("name", "").lower() == name.lower():
            return item.get("home"), item.get("away")
    return (None, None)


class SofascoreProvider(LiveProvider):
    """Async client for Sofascore's undocumented live JSON API."""

    name = "sofascore"

    def __init__(
        self,
        fetcher: HttpFetcher | None = None,
        *,
        base_url: str = DEFAULT_BASE,
    ) -> None:
        super().__init__(fetcher or HttpFetcher(referer=SOFASCORE_REFERER))
        self._base = base_url.rstrip("/")

    # ------------------------------------------------------------------
    # raw HTTP

    async def _get(self, path: str) -> dict[str, Any]:
        url = f"{self._base}{path}"
        try:
            data = await self._fetcher.get_json(url)
        except FetchError as exc:
            raise ProviderError(f"sofascore GET {path} failed: {exc}", status=exc.status) from exc
        if not isinstance(data, dict):
            raise ProviderError(f"sofascore returned non-object payload for {path}")
        return data

    # ------------------------------------------------------------------
    # LiveProvider interface

    async def list_live_matches(self) -> list[LiveMatchHeader]:
        data = await self._get("/sport/football/events/live")
        events = data.get("events") or []
        out: list[LiveMatchHeader] = []
        for ev in events:
            try:
                out.append(self._header_from_event(ev))
            except Exception as exc:
                log.warning("skipping malformed sofascore event {}: {}", ev.get("id"), exc)
        return out

    async def get_match_snapshot(self, header: LiveMatchHeader) -> MatchSnapshot:
        event_id = header.raw_id or header.external_id
        # gather() cancels in-flight siblings if any sub-call raises so we
        # don't leak background tasks when the event endpoint fails.
        event_payload, stats_payload, inc_payload = await asyncio.gather(
            self._get(f"/event/{event_id}"),
            self._safe_get(f"/event/{event_id}/statistics"),
            self._safe_get(f"/event/{event_id}/incidents"),
        )

        event = event_payload.get("event") or {}
        statistics = stats_payload.get("statistics") or []
        incidents = inc_payload.get("incidents") or []

        live = self._build_live_stats(event, statistics, incidents)
        return MatchSnapshot(
            source=self.name,
            external_id=str(event_id),
            league=(event.get("tournament", {}) or {}).get("name") or header.league,
            season=str((event.get("season", {}) or {}).get("year") or ""),
            kickoff_at=header.kickoff_at,
            home_team=header.home_team,
            away_team=header.away_team,
            status="live",
            live=live,
            raw={"event": event, "statistics": statistics, "incidents": incidents},
        )

    # ------------------------------------------------------------------
    # helpers

    async def _safe_get(self, path: str) -> dict[str, Any]:
        try:
            return await self._get(path)
        except ProviderError as exc:
            if exc.status == 404:
                return {}
            raise

    @staticmethod
    def _header_from_event(ev: dict[str, Any]) -> LiveMatchHeader:
        home = (ev.get("homeTeam") or {}).get("name") or "?"
        away = (ev.get("awayTeam") or {}).get("name") or "?"
        league = (ev.get("tournament") or {}).get("name")
        season = (ev.get("season") or {}).get("year")
        minute = SofascoreProvider._extract_minute(ev)
        return LiveMatchHeader(
            provider="sofascore",
            external_id=str(ev["id"]),
            raw_id=str(ev["id"]),
            home_team=home,
            away_team=away,
            league=league,
            season=str(season) if season is not None else None,
            minute=minute,
            home_score=int((ev.get("homeScore") or {}).get("current") or 0),
            away_score=int((ev.get("awayScore") or {}).get("current") or 0),
        )

    @staticmethod
    def _extract_minute(event: dict[str, Any]) -> int:
        time_block = event.get("time", {}) or {}
        for key in ("currentPeriodStartTimestamp", "current"):
            val = time_block.get(key)
            if isinstance(val, int) and val < 200:
                return val
        status = (event.get("status") or {}).get("description", "")
        if status.startswith("1st"):
            return 30
        if status.startswith("2nd"):
            return 75
        if status == "Halftime":
            return 45
        return 0

    def _build_live_stats(
        self,
        event: dict[str, Any],
        statistics: list[dict[str, Any]],
        incidents: list[dict[str, Any]],
    ) -> LiveStats:
        all_block: list[dict[str, Any]] = []
        for period in statistics:
            if period.get("period") == "ALL":
                for group in period.get("groups", []):
                    all_block.extend(group.get("statisticsItems", []))

        h_shots, a_shots = _safe(all_block, "Total shots")
        h_sot, a_sot = _safe(all_block, "Shots on target")
        h_da, a_da = _safe(all_block, "Big chances")
        h_corn, a_corn = _safe(all_block, "Corner kicks")
        h_fouls, a_fouls = _safe(all_block, "Fouls")
        h_yel, a_yel = _safe(all_block, "Yellow cards")
        h_red, a_red = _safe(all_block, "Red cards")
        h_poss, a_poss = _safe(all_block, "Ball possession")
        h_xg, a_xg = _safe(all_block, "Expected goals")

        if (
            to_int(h_yel) + to_int(a_yel) + to_int(h_red) + to_int(a_red) == 0
            and incidents
        ):
            for inc in incidents:
                if inc.get("incidentType") != "card":
                    continue
                klass = inc.get("incidentClass")
                home_side = inc.get("isHome", False)
                if klass == "yellow":
                    if home_side:
                        h_yel = to_int(h_yel) + 1
                    else:
                        a_yel = to_int(a_yel) + 1
                elif klass in ("red", "yellowRed"):
                    if home_side:
                        h_red = to_int(h_red) + 1
                    else:
                        a_red = to_int(a_red) + 1

        minute = self._extract_minute(event)
        home_score = (event.get("homeScore", {}) or {}).get("current", 0)
        away_score = (event.get("awayScore", {}) or {}).get("current", 0)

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
