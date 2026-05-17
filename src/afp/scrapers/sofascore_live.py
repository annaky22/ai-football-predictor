"""Sofascore live scraper.

Sofascore exposes an undocumented but stable JSON API at ``api.sofascore.com``.
We use the following endpoints:

* ``/sport/football/events/live`` — list of all live matches
* ``/event/{id}/statistics`` — period & match stats (shots, corners, fouls…)
* ``/event/{id}/incidents`` — goals, cards, subs, var
* ``/event/{id}`` — full match details

The data is best-effort. Sofascore aggressively rate-limits unauthenticated
clients, so we throttle with ``AFP_LIVE_POLL_INTERVAL_SEC`` and back off on
HTTP 429 / 5xx with tenacity.
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from afp.config import get_settings
from afp.logger import get_logger
from afp.schemas.match import LiveStats, MatchSnapshot

log = get_logger("sofascore")


def _safe(stat_block: list[dict[str, Any]] | None, name: str) -> tuple[Any, Any]:
    """Return (home, away) values from a sofascore statistics group."""

    if not stat_block:
        return (None, None)
    for item in stat_block:
        if item.get("name", "").lower() == name.lower():
            return item.get("home"), item.get("away")
    return (None, None)


def _to_int(value: Any) -> int:
    if value is None or value == "":
        return 0
    if isinstance(value, str):
        # Sofascore sometimes returns "50%" or "12/18" — pick the first number.
        cleaned = value.split("/")[0].rstrip("%")
        try:
            return int(float(cleaned))
        except ValueError:
            return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _to_float(value: Any) -> float:
    if value is None or value == "":
        return 0.0
    if isinstance(value, str):
        cleaned = value.split("/")[0].rstrip("%")
        try:
            return float(cleaned)
        except ValueError:
            return 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


class SofascoreLiveScraper:
    """Async client for Sofascore's live football data."""

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        settings = get_settings()
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            base_url=settings.sofascore_base,
            headers={
                "User-Agent": settings.scraper_user_agent,
                "Accept": "application/json",
                "Referer": "https://www.sofascore.com/",
            },
            timeout=httpx.Timeout(15.0, connect=10.0),
            http2=False,
        )

    async def __aenter__(self) -> SofascoreLiveScraper:
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    # ------------------------------------------------------------------
    # raw HTTP

    async def _get(self, path: str) -> dict[str, Any]:
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(4),
            wait=wait_exponential(multiplier=1, min=1, max=20),
            retry=retry_if_exception_type((httpx.HTTPError, httpx.HTTPStatusError)),
            reraise=True,
        ):
            with attempt:
                resp = await self._client.get(path)
                if resp.status_code in (429, 500, 502, 503, 504):
                    log.warning("Sofascore {} -> {}", path, resp.status_code)
                    raise httpx.HTTPStatusError(
                        f"retryable {resp.status_code}", request=resp.request, response=resp
                    )
                resp.raise_for_status()
                return resp.json()
        return {}  # pragma: no cover

    # ------------------------------------------------------------------
    # public API

    async def list_live_events(self) -> list[dict[str, Any]]:
        """Return the list of live football events (lightweight)."""

        data = await self._get("/sport/football/events/live")
        return data.get("events", [])

    async def get_event(self, event_id: int) -> dict[str, Any]:
        data = await self._get(f"/event/{event_id}")
        return data.get("event", {})

    async def get_statistics(self, event_id: int) -> list[dict[str, Any]]:
        try:
            data = await self._get(f"/event/{event_id}/statistics")
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                return []
            raise
        return data.get("statistics", [])

    async def get_incidents(self, event_id: int) -> list[dict[str, Any]]:
        try:
            data = await self._get(f"/event/{event_id}/incidents")
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                return []
            raise
        return data.get("incidents", [])

    # ------------------------------------------------------------------
    # snapshot builder

    @staticmethod
    def _extract_minute(event: dict[str, Any]) -> int:
        time_block = event.get("time", {}) or {}
        # Sofascore exposes ``time.current`` only on some endpoints; fall back
        # to ``status.code`` (e.g. 7 = 1H, 8 = HT, 31 = 2H) + ``time.minute``.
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

    def _stats_to_live(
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
        h_da, a_da = _safe(all_block, "Big chances")  # closest live "danger"
        h_corn, a_corn = _safe(all_block, "Corner kicks")
        h_fouls, a_fouls = _safe(all_block, "Fouls")
        h_yel, a_yel = _safe(all_block, "Yellow cards")
        h_red, a_red = _safe(all_block, "Red cards")
        h_poss, a_poss = _safe(all_block, "Ball possession")
        h_xg, a_xg = _safe(all_block, "Expected goals")

        # Cards from incidents if statistics don't have them (e.g. early game)
        if _to_int(h_yel) + _to_int(a_yel) + _to_int(h_red) + _to_int(a_red) == 0 and incidents:
            for inc in incidents:
                if inc.get("incidentType") != "card":
                    continue
                klass = inc.get("incidentClass")
                home_side = inc.get("isHome", False)
                if klass == "yellow":
                    if home_side:
                        h_yel = _to_int(h_yel) + 1
                    else:
                        a_yel = _to_int(a_yel) + 1
                elif klass in ("red", "yellowRed"):
                    if home_side:
                        h_red = _to_int(h_red) + 1
                    else:
                        a_red = _to_int(a_red) + 1

        minute = self._extract_minute(event)
        home_score = (event.get("homeScore", {}) or {}).get("current", 0)
        away_score = (event.get("awayScore", {}) or {}).get("current", 0)

        live = LiveStats(
            minute=minute,
            home_score=_to_int(home_score),
            away_score=_to_int(away_score),
            home_xg=_to_float(h_xg),
            away_xg=_to_float(a_xg),
            home_shots=_to_int(h_shots),
            away_shots=_to_int(a_shots),
            home_shots_on_target=_to_int(h_sot),
            away_shots_on_target=_to_int(a_sot),
            home_dangerous_attacks=_to_int(h_da),
            away_dangerous_attacks=_to_int(a_da),
            home_corners=_to_int(h_corn),
            away_corners=_to_int(a_corn),
            home_fouls=_to_int(h_fouls),
            away_fouls=_to_int(a_fouls),
            home_yellow=_to_int(h_yel),
            away_yellow=_to_int(a_yel),
            home_red=_to_int(h_red),
            away_red=_to_int(a_red),
            home_possession=_to_float(h_poss) or 50.0,
            away_possession=_to_float(a_poss) or 50.0,
        )
        live.pressure_index, live.momentum = self._derive_pressure(live)
        return live

    @staticmethod
    def _derive_pressure(live: LiveStats) -> tuple[float, float]:
        """Compute pressure & momentum indexes from raw live stats (0..100)."""

        total_shots = live.home_shots + live.away_shots
        total_da = live.home_dangerous_attacks + live.away_dangerous_attacks
        total_corn = live.home_corners + live.away_corners
        intensity = (total_shots * 1.5) + (total_da * 1.0) + (total_corn * 2.0)
        # Normalise: ~60+ events in a normal full match.
        pressure = min(100.0, intensity * 100.0 / 60.0)

        # Momentum: positive = home is pressing; negative = away.
        diff = (
            (live.home_shots - live.away_shots) * 1.5
            + (live.home_dangerous_attacks - live.away_dangerous_attacks)
            + (live.home_corners - live.away_corners) * 2
            + (live.home_possession - live.away_possession) / 10
        )
        momentum = max(-100.0, min(100.0, diff * 5))
        return pressure, momentum

    async def fetch_snapshot(self, event: dict[str, Any]) -> MatchSnapshot:
        """Fetch a full snapshot for one live event."""

        event_id = event["id"]
        # Run statistics + incidents in parallel.
        stats_task = asyncio.create_task(self.get_statistics(event_id))
        inc_task = asyncio.create_task(self.get_incidents(event_id))
        statistics = await stats_task
        incidents = await inc_task

        live = self._stats_to_live(event, statistics, incidents)
        return MatchSnapshot(
            source="sofascore",
            external_id=str(event_id),
            league=(event.get("tournament", {}) or {}).get("name"),
            season=str((event.get("season", {}) or {}).get("year") or ""),
            kickoff_at=None,
            home_team=(event.get("homeTeam", {}) or {}).get("name", ""),
            away_team=(event.get("awayTeam", {}) or {}).get("name", ""),
            status="live",
            live=live,
            raw={"event": event, "statistics": statistics, "incidents": incidents},
        )

    async def iter_live_snapshots(self) -> list[MatchSnapshot]:
        """One-shot helper: fetch every currently live match as a snapshot."""

        events = await self.list_live_events()
        results: list[MatchSnapshot] = []
        # Limit concurrency to be polite.
        sem = asyncio.Semaphore(4)

        async def _one(ev: dict[str, Any]) -> None:
            async with sem:
                try:
                    results.append(await self.fetch_snapshot(ev))
                except Exception as exc:
                    log.warning("snapshot failed for event {}: {}", ev.get("id"), exc)

        await asyncio.gather(*[_one(ev) for ev in events])
        return results
