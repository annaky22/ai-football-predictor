"""Continuous live monitor.

Polls the configured live providers (via :class:`LiveProviderManager`)
every ``AFP_LIVE_POLL_INTERVAL_SEC`` seconds (plus a small random jitter
to avoid regular-pattern detection by anti-bot systems), then runs every
fresh :class:`MatchSnapshot` through the signal dispatcher.

The provider chain handles browser-like headers, failover and TTL
caching; this class just owns the polling loop and the in-memory
``latest_snapshots`` buffer the API/UI read from.
"""

from __future__ import annotations

import asyncio
import random
from contextlib import suppress

from afp.config import get_settings
from afp.live.factory import build_manager
from afp.live.manager import LiveProviderManager
from afp.live.types import ProviderHealth
from afp.logger import get_logger
from afp.schemas.match import MatchSnapshot
from afp.services.signal_dispatcher import SignalDispatcher

log = get_logger("live")


class LiveMonitor:
    """Background task that polls live matches and dispatches signals."""

    def __init__(
        self,
        dispatcher: SignalDispatcher | None = None,
        manager: LiveProviderManager | None = None,
    ) -> None:
        self.dispatcher = dispatcher or SignalDispatcher()
        self._manager = manager or build_manager()
        self._task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()
        self._latest_snapshots: list[MatchSnapshot] = []

    # ------------------------------------------------------------------

    async def _loop(self) -> None:
        settings = get_settings()
        base_interval = max(5, settings.live_poll_interval_sec)
        jitter = max(0, settings.live_poll_jitter_sec)
        while not self._stop_event.is_set():
            try:
                snaps = await self._manager.fetch_live_snapshots()
                self._latest_snapshots = snaps
                log.info(
                    "live tick provider={} matches={}",
                    self._manager.active_provider_name(),
                    len(snaps),
                )
                for snap in snaps:
                    try:
                        await self.dispatcher.evaluate(snap)
                    except Exception as exc:
                        log.warning("dispatch error for {}: {}", snap.external_id, exc)
            except Exception as exc:
                log.warning("live loop iteration failed: {}", exc)

            wait_for = base_interval + random.uniform(0, jitter) if jitter else base_interval
            with suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self._stop_event.wait(), timeout=wait_for)

    def is_running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def start(self) -> None:
        if self.is_running():
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._loop(), name="afp-live-monitor")
        log.info(
            "LiveMonitor started (providers={})",
            [p.name for p in self._manager.providers],
        )

    async def stop(self) -> None:
        """Stop the polling loop. The provider manager stays alive so the
        monitor can be ``start()``-ed again without rebuilding HTTP clients.

        Use :meth:`shutdown` to also release the provider sockets when the
        process itself is going away.
        """

        if not self.is_running():
            return
        self._stop_event.set()
        if self._task:
            with suppress(asyncio.CancelledError):
                await self._task
        log.info("LiveMonitor stopped")

    async def shutdown(self) -> None:
        """Stop the loop **and** close every provider's HTTP client.

        Intended for application shutdown (FastAPI lifespan). After this the
        monitor cannot be restarted without rebuilding the manager.
        """

        await self.stop()
        await self._manager.close()
        log.info("LiveMonitor manager closed")

    @property
    def latest_snapshots(self) -> list[MatchSnapshot]:
        return list(self._latest_snapshots)

    def provider_health(self) -> list[ProviderHealth]:
        """Snapshot of every provider's rolling health (for the API)."""

        return self._manager.health()

    def active_provider(self) -> str | None:
        return self._manager.active_provider_name()
