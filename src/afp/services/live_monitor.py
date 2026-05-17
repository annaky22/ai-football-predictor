"""Continuous live monitor — polls Sofascore, dispatches signals."""

from __future__ import annotations

import asyncio
from contextlib import suppress

from afp.config import get_settings
from afp.logger import get_logger
from afp.scrapers.sofascore_live import SofascoreLiveScraper
from afp.services.signal_dispatcher import SignalDispatcher

log = get_logger("live")


class LiveMonitor:
    """Background task that polls live matches and dispatches signals."""

    def __init__(self, dispatcher: SignalDispatcher | None = None) -> None:
        self.dispatcher = dispatcher or SignalDispatcher()
        self._task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()
        self._latest_snapshots: list = []

    # ------------------------------------------------------------------

    async def _loop(self) -> None:
        interval = max(5, get_settings().live_poll_interval_sec)
        async with SofascoreLiveScraper() as scraper:
            while not self._stop_event.is_set():
                try:
                    snaps = await scraper.iter_live_snapshots()
                    self._latest_snapshots = snaps
                    log.info("live tick: {} matches", len(snaps))
                    for snap in snaps:
                        try:
                            await self.dispatcher.evaluate(snap)
                        except Exception as exc:
                            log.warning("dispatch error for {}: {}", snap.external_id, exc)
                except Exception as exc:
                    log.warning("live loop iteration failed: {}", exc)

                with suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(self._stop_event.wait(), timeout=interval)

    def is_running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def start(self) -> None:
        if self.is_running():
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._loop(), name="afp-live-monitor")
        log.info("LiveMonitor started")

    async def stop(self) -> None:
        if not self.is_running():
            return
        self._stop_event.set()
        if self._task:
            with suppress(asyncio.CancelledError):
                await self._task
        log.info("LiveMonitor stopped")

    @property
    def latest_snapshots(self):
        return list(self._latest_snapshots)
