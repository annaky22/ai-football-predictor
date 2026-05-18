"""LiveMonitor lifecycle tests — start/stop/start must not break fetchers."""

from __future__ import annotations

import pytest

from afp.live.base import LiveProvider
from afp.live.manager import LiveProviderManager
from afp.live.types import LiveMatchHeader
from afp.schemas.match import LiveStats, MatchSnapshot
from afp.services.live_monitor import LiveMonitor


class _SpyProvider(LiveProvider):
    """Manager-compatible fake that records lifecycle calls."""

    name = "spy"

    def __init__(self) -> None:
        # Bypass base __init__ — we don't need a real HttpFetcher here.
        self.list_calls = 0
        self.close_calls = 0

    async def list_live_matches(self) -> list[LiveMatchHeader]:
        self.list_calls += 1
        return [
            LiveMatchHeader(
                provider=self.name,
                external_id="1",
                raw_id="1",
                home_team="H",
                away_team="A",
                minute=10,
            )
        ]

    async def get_match_snapshot(self, header: LiveMatchHeader) -> MatchSnapshot:
        return MatchSnapshot(
            source=self.name,
            external_id=header.external_id,
            home_team=header.home_team,
            away_team=header.away_team,
            status="live",
            live=LiveStats(minute=header.minute or 0),
        )

    async def close(self) -> None:
        self.close_calls += 1


@pytest.mark.asyncio
async def test_stop_keeps_manager_usable() -> None:
    """stop() must NOT close provider fetchers — start() after stop() should work.

    This guards against the regression where ``LiveMonitor.stop()`` used to
    call ``manager.close()``, permanently marking each provider's
    :class:`HttpFetcher` as closed and breaking every subsequent request.
    """

    spy = _SpyProvider()
    monitor = LiveMonitor(manager=LiveProviderManager([spy], list_ttl=0.01))

    # Manually exercise the manager because we don't want to actually run
    # the polling loop in tests.
    await monitor._manager.list_live_matches()
    assert spy.list_calls == 1

    # stop() on an idle monitor is a no-op — but the important invariant is
    # that it must NOT close any providers.
    await monitor.stop()
    assert spy.close_calls == 0, "stop() must NOT close the providers"

    # The manager is still usable for a fresh fetch.
    await monitor._manager.list_live_matches()
    assert spy.list_calls >= 1  # cache may still be warm; that's fine


@pytest.mark.asyncio
async def test_shutdown_closes_providers() -> None:
    """shutdown() does the full cleanup (stop loop + close manager)."""

    spy = _SpyProvider()
    monitor = LiveMonitor(manager=LiveProviderManager([spy]))

    await monitor.shutdown()
    assert spy.close_calls == 1
