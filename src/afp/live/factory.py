"""Build a fully configured :class:`LiveProviderManager` from settings."""

from __future__ import annotations

from typing import cast

from afp.config import Settings, get_settings
from afp.live.base import LiveProvider
from afp.live.fetcher import FetcherKind, HttpFetcher
from afp.live.manager import LiveProviderManager
from afp.live.providers.api_football import ApiFootballProvider
from afp.live.providers.flashscore import FlashscoreProvider
from afp.live.providers.fotmob import FotmobProvider
from afp.live.providers.sofascore import SofascoreProvider
from afp.logger import get_logger

log = get_logger("live.factory")

_BACKENDS: set[str] = {"httpx", "cloudscraper", "playwright", "selenium"}


def _resolve_backend(name: str) -> FetcherKind:
    name = (name or "").strip().lower()
    if name not in _BACKENDS:
        log.warning("unknown AFP_LIVE_FETCHER='{}', falling back to httpx", name)
        name = "httpx"
    return cast(FetcherKind, name)


def _build_provider(
    key: str, settings: Settings, backend: FetcherKind
) -> LiveProvider | None:
    """Construct one provider by short name. Returns ``None`` if unknown."""

    key = key.strip().lower()
    proxy = settings.live_proxy_url

    if key == "sofascore":
        return SofascoreProvider(
            HttpFetcher(
                backend=backend,
                referer="https://www.sofascore.com/",
                proxy=proxy,
            ),
            base_url=settings.sofascore_base,
        )
    if key == "fotmob":
        return FotmobProvider(
            HttpFetcher(
                backend=backend,
                referer="https://www.fotmob.com/",
                proxy=proxy,
            )
        )
    if key == "flashscore":
        # Flashscore is Cloudflare-heavy; always use cloudscraper here so
        # the user doesn't have to flip the global backend just for this
        # one provider.
        return FlashscoreProvider(
            HttpFetcher(
                backend="cloudscraper",
                referer="https://www.flashscore.com/",
                proxy=proxy,
            )
        )
    if key == "api_football":
        return ApiFootballProvider(
            settings.api_football_key,
            HttpFetcher(
                backend=backend,
                referer=None,
                proxy=proxy,
                extra_headers=(
                    {"x-apisports-key": settings.api_football_key}
                    if settings.api_football_key
                    else None
                ),
            ),
        )
    log.warning("ignoring unknown live provider key: {}", key)
    return None


def build_manager(settings: Settings | None = None) -> LiveProviderManager:
    """Construct a manager wired up from .env / settings."""

    settings = settings or get_settings()
    backend = _resolve_backend(settings.live_fetcher)
    providers: list[LiveProvider] = []
    for key in settings.live_provider_priority:
        provider = _build_provider(key, settings, backend)
        if provider is not None:
            providers.append(provider)
    if not providers:
        log.warning("no live providers configured; falling back to fotmob+sofascore")
        providers = [
            FotmobProvider(HttpFetcher(backend=backend, referer="https://www.fotmob.com/")),
            SofascoreProvider(
                HttpFetcher(backend=backend, referer="https://www.sofascore.com/"),
                base_url=settings.sofascore_base,
            ),
        ]

    log.info(
        "live providers built: {} backend={}",
        [p.name for p in providers],
        backend,
    )
    return LiveProviderManager(
        providers,
        list_ttl=settings.live_list_cache_ttl,
        snapshot_ttl=settings.live_snapshot_cache_ttl,
    )
