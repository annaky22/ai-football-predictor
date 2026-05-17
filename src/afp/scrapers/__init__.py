"""Scrapers.

* Pre-match: :class:`PreMatchScraper` (soccerdata-backed, FBref/Understat/ClubElo)
* Live: see :mod:`afp.live` — the multi-provider live scraping layer
  with Sofascore, Fotmob, Flashscore and API-Football, failover, TTL
  caching and pluggable HTTP backends.
"""

from afp.scrapers.prematch import PreMatchScraper

__all__ = ["PreMatchScraper"]
