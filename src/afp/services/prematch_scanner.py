"""Pre-match scanner — evaluates all upcoming fixtures of a league/season.

Pulls schedule via ``soccerdata.Understat`` (configurable), then for each
fixture builds a :class:`MatchSnapshot` and runs the dispatcher to compute
pre-match signals.
"""

from __future__ import annotations

from afp.logger import get_logger
from afp.schemas.match import MatchSnapshot
from afp.scrapers.prematch import PreMatchScraper
from afp.services.signal_dispatcher import SignalDispatcher

log = get_logger("prematch_scanner")


class PreMatchScannerService:
    """Scan upcoming fixtures and produce pre-match signals."""

    def __init__(self, dispatcher: SignalDispatcher | None = None) -> None:
        self.dispatcher = dispatcher or SignalDispatcher()
        self.scraper = PreMatchScraper()

    async def scan(
        self, league: str, season: str, strategy_keys: list[str] | None = None
    ) -> list[dict]:
        schedule = await self.scraper.get_schedule(league, season)
        out: list[dict] = []
        for row in schedule:
            home = row.get("home_team") or row.get("Home")
            away = row.get("away_team") or row.get("Away")
            if not home or not away:
                continue
            pre = await self.scraper.build_pre_match(league, season, home, away)
            snap = MatchSnapshot(
                source="understat",
                external_id=str(row.get("game_id") or f"{home}-{away}-{row.get('date', '')}"),
                league=league,
                season=season,
                home_team=home,
                away_team=away,
                status="scheduled",
                pre_match=pre,
            )
            signals = await self.dispatcher.evaluate(snap, strategy_keys=strategy_keys)
            out.append(
                {
                    "home": home,
                    "away": away,
                    "date": str(row.get("date", "")),
                    "signals": [s.model_dump() for s in signals],
                }
            )
        return out
