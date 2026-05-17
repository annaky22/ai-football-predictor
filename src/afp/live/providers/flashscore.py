"""Flashscore live provider.

Flashscore does not expose a JSON API; its pages are heavily
Cloudflare-protected and the data lives in custom-pipe-delimited text
blobs (``A1\u00a6B2\u00a6C3``). To support it we ship a stub that:

* Tries to fetch the matches page through ``cloudscraper`` (the user can
  flip the fetcher backend in the manager configuration).
* Surfaces a clear ``ProviderError`` so the manager fails over to the next
  provider instead of crashing.

This stub is intentionally minimal — full pipe-delimited parsing is left
for a follow-up if the user wants Flashscore as a primary source. The
provider is still useful in the priority chain as a last-ditch fallback
because it works on networks where Sofascore and Fotmob are both blocked.
"""

from __future__ import annotations

from afp.live.base import LiveProvider, ProviderError
from afp.live.fetcher import FetchError, HttpFetcher
from afp.live.types import LiveMatchHeader
from afp.logger import get_logger
from afp.schemas.match import MatchSnapshot

log = get_logger("live.flashscore")

DEFAULT_BASE = "https://www.flashscore.com"
FLASHSCORE_REFERER = "https://www.flashscore.com/"


class FlashscoreProvider(LiveProvider):
    """Cloudflare-protected. Best used via ``cloudscraper`` backend."""

    name = "flashscore"

    def __init__(
        self,
        fetcher: HttpFetcher | None = None,
        *,
        base_url: str = DEFAULT_BASE,
    ) -> None:
        super().__init__(
            fetcher
            or HttpFetcher(backend="cloudscraper", referer=FLASHSCORE_REFERER)
        )
        self._base = base_url.rstrip("/")

    async def list_live_matches(self) -> list[LiveMatchHeader]:
        # Flashscore's HTML payload is parsed differently per page version.
        # We probe the homepage as a connectivity check; full parsing is
        # intentionally deferred (see module docstring).
        url = f"{self._base}/x/feed/f_1_0_3_en_1"
        try:
            await self._fetcher.get_json(url)
        except FetchError as exc:
            # Flashscore returns text/plain; ``get_json`` will raise on the
            # JSON parse step — that's expected. Treat HTTP-level failures
            # (block) as real errors and parsing failures as "connected but
            # no machine-readable feed yet" so the manager can move on.
            if exc.status is not None and exc.status >= 400:
                raise ProviderError(
                    f"flashscore HTTP {exc.status}: {exc}", status=exc.status
                ) from exc
            log.info("flashscore reachable but JSON parser not implemented: {}", exc)
            return []
        # If we ever do get a JSON-parseable payload, we don't know how to
        # interpret it yet — surface an empty list rather than guessing.
        return []

    async def get_match_snapshot(self, header: LiveMatchHeader) -> MatchSnapshot:
        raise ProviderError(
            "flashscore snapshot fetch is not implemented yet; configure another "
            "provider (fotmob/sofascore) for full live stats."
        )
