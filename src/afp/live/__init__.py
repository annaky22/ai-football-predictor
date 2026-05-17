"""Live data provider abstraction layer.

Public API:

* :class:`LiveProvider` — abstract base class every provider implements
* :class:`LiveProviderManager` — orchestrator with failover, TTL cache,
  per-provider health tracking
* :class:`HttpFetcher` — pluggable HTTP backend (httpx / cloudscraper)
* Concrete providers: :class:`SofascoreProvider`, :class:`FotmobProvider`,
  :class:`FlashscoreProvider`, :class:`ApiFootballProvider`
"""

from afp.live.base import LiveProvider, ProviderError
from afp.live.fetcher import FetcherKind, HttpFetcher
from afp.live.manager import LiveProviderManager
from afp.live.providers.api_football import ApiFootballProvider
from afp.live.providers.flashscore import FlashscoreProvider
from afp.live.providers.fotmob import FotmobProvider
from afp.live.providers.sofascore import SofascoreProvider
from afp.live.types import LiveMatchHeader, ProviderHealth

__all__ = [
    "ApiFootballProvider",
    "FetcherKind",
    "FlashscoreProvider",
    "FotmobProvider",
    "HttpFetcher",
    "LiveMatchHeader",
    "LiveProvider",
    "LiveProviderManager",
    "ProviderError",
    "ProviderHealth",
    "SofascoreProvider",
]
