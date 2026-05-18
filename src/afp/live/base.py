"""Abstract base class every concrete live provider implements."""

from __future__ import annotations

from abc import ABC, abstractmethod

from afp.live.fetcher import HttpFetcher
from afp.live.types import LiveMatchHeader
from afp.schemas.match import MatchSnapshot


class ProviderError(RuntimeError):
    """Raised when a provider cannot return data.

    ``status`` mirrors the HTTP status code that caused the failure so the
    manager can decide whether to fail over (e.g. 403/429) versus retry.
    """

    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class LiveProvider(ABC):
    """Common interface for every live data source."""

    #: Short stable identifier used in logs, config and the health UI.
    name: str = "abstract"

    #: When ``False`` the manager will refuse to call this provider even if
    #: it appears in the priority list (e.g. API-Football without an API key).
    enabled: bool = True

    #: Reason why the provider is disabled, surfaced in the UI.
    disabled_reason: str | None = None

    def __init__(self, fetcher: HttpFetcher) -> None:
        self._fetcher = fetcher

    # ------------------------------------------------------------------
    # required behavior

    @abstractmethod
    async def list_live_matches(self) -> list[LiveMatchHeader]:
        """Return headers for every match currently in play."""

    @abstractmethod
    async def get_match_snapshot(self, header: LiveMatchHeader) -> MatchSnapshot:
        """Fetch detailed live stats for a single match."""

    # ------------------------------------------------------------------
    # optional behavior (default best-effort impl)

    async def health_check(self) -> bool:
        """Cheap probe: returns ``True`` if the provider answered at all.

        Default implementation calls :meth:`list_live_matches` and treats
        an empty list as healthy (some leagues simply aren't running).
        """

        try:
            await self.list_live_matches()
        except Exception:
            return False
        return True

    async def close(self) -> None:
        """Release the fetcher. Safe to call multiple times."""

        await self._fetcher.close()
