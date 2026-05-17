"""Scrapers: pre-match (soccerdata) + live (Sofascore)."""

from afp.scrapers.prematch import PreMatchScraper
from afp.scrapers.sofascore_live import SofascoreLiveScraper

__all__ = ["PreMatchScraper", "SofascoreLiveScraper"]
