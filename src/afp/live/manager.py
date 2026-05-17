"""Orchestrates multiple LiveProviders with failover, caching and health."""

from __future__ import annotations

import asyncio
import time
from contextlib import suppress
from datetime import UTC, datetime

from afp.live.base import LiveProvider, ProviderError
from afp.live.cache import TTLCache
from afp.live.types import LiveMatchHeader, ProviderHealth
from afp.logger import get_logger
from afp.schemas.match import MatchSnapshot

log = get_logger("live.manager")


class LiveProviderManager:
    """Pick the first healthy provider; fail over on 403/429/timeout.

    Providers are tried strictly in the order given. Once a provider
    succeeds the manager remembers it for the *current cycle* of
    ``fetch_live_snapshots`` so we don't pay a roundtrip per match to a
    different provider — list_live + per-match details use the same source.

    Args:
        providers: Ordered priority list. Disabled providers (e.g. missing
            API key) are skipped at runtime.
        list_ttl: TTL (seconds) for the cached "live matches list".
        snapshot_ttl: TTL for per-match snapshot fetches.
        snapshot_concurrency: How many match-detail requests can be in
            flight at once per cycle.
    """

    def __init__(
        self,
        providers: list[LiveProvider],
        *,
        list_ttl: float = 20.0,
        snapshot_ttl: float = 10.0,
        snapshot_concurrency: int = 4,
    ) -> None:
        self._providers = providers
        self._list_cache: TTLCache[list[LiveMatchHeader]] = TTLCache(list_ttl)
        self._snapshot_cache: TTLCache[MatchSnapshot] = TTLCache(snapshot_ttl)
        self._snapshot_sem = asyncio.Semaphore(snapshot_concurrency)
        self._health: dict[str, ProviderHealth] = {
            p.name: ProviderHealth(
                name=p.name,
                enabled=p.enabled,
                status="unknown" if p.enabled else "disabled",
                note=p.disabled_reason,
            )
            for p in providers
        }
        self._active_provider: LiveProvider | None = None

    # ------------------------------------------------------------------
    # public API

    @property
    def providers(self) -> list[LiveProvider]:
        return list(self._providers)

    def health(self) -> list[ProviderHealth]:
        return [self._health[p.name].model_copy() for p in self._providers]

    def active_provider_name(self) -> str | None:
        return self._active_provider.name if self._active_provider else None

    async def list_live_matches(self) -> list[LiveMatchHeader]:
        """Return live matches from the first responsive provider (cached)."""

        return await self._list_cache.get_or_set("live_matches", self._fetch_live_list)

    async def fetch_live_snapshots(self) -> list[MatchSnapshot]:
        """Return ``MatchSnapshot`` for every currently live match.

        Uses the cached list, then fans out to the same provider for
        details. Each per-match fetch is independently cached for
        ``snapshot_ttl`` seconds.
        """

        headers = await self.list_live_matches()
        if not headers or self._active_provider is None:
            return []
        provider = self._active_provider

        async def _one(h: LiveMatchHeader) -> MatchSnapshot | None:
            cache_key = (provider.name, h.external_id)
            try:
                return await self._snapshot_cache.get_or_set(
                    cache_key, lambda: self._fetch_one_snapshot(provider, h)
                )
            except ProviderError as exc:
                log.warning(
                    "snapshot skip provider={} match={} status={} err={}",
                    provider.name,
                    h.external_id,
                    exc.status,
                    exc,
                )
                return None

        results = await asyncio.gather(*(_one(h) for h in headers))
        return [r for r in results if r is not None]

    async def close(self) -> None:
        for p in self._providers:
            with suppress(Exception):  # best-effort cleanup
                await p.close()

    # ------------------------------------------------------------------
    # internals

    async def _fetch_live_list(self) -> list[LiveMatchHeader]:
        for provider in self._providers:
            if not provider.enabled:
                self._mark_status(provider.name, "disabled", note=provider.disabled_reason)
                continue
            started = time.perf_counter()
            try:
                result = await provider.list_live_matches()
            except ProviderError as exc:
                self._record_failure(provider, exc)
                if self._should_failover(exc):
                    log.warning(
                        "provider={} returned status={} — failing over",
                        provider.name,
                        exc.status,
                    )
                    continue
                raise
            except Exception as exc:
                self._record_failure(
                    provider, ProviderError(str(exc), status=None)
                )
                log.warning("provider={} unexpected error: {}", provider.name, exc)
                continue
            self._record_success(provider, started)
            self._active_provider = provider
            log.info(
                "live list ok provider={} matches={} latency_ms={:.0f}",
                provider.name,
                len(result),
                (time.perf_counter() - started) * 1000,
            )
            return result

        log.error("all live providers failed; returning empty list")
        self._active_provider = None
        return []

    async def _fetch_one_snapshot(
        self, provider: LiveProvider, header: LiveMatchHeader
    ) -> MatchSnapshot:
        async with self._snapshot_sem:
            return await provider.get_match_snapshot(header)

    @staticmethod
    def _should_failover(exc: ProviderError) -> bool:
        """403/429/5xx/timeout-like → try next provider; everything else → bubble up."""

        if exc.status is None:
            return True  # network errors, timeouts, parse errors → try next
        return exc.status in (401, 403, 408, 429) or exc.status >= 500

    def _mark_status(
        self,
        provider_name: str,
        status: str,
        *,
        note: str | None = None,
    ) -> None:
        h = self._health.get(provider_name)
        if h is None:
            return
        h.status = status  # type: ignore[assignment]
        if note is not None:
            h.note = note

    def _record_success(self, provider: LiveProvider, started: float) -> None:
        h = self._health[provider.name]
        latency_ms = (time.perf_counter() - started) * 1000
        h.total_requests += 1
        h.consecutive_failures = 0
        h.last_status_code = 200
        h.last_error = None
        h.last_ok_at = datetime.now(UTC)
        h.last_attempt_at = h.last_ok_at
        h.status = "ok"
        if h.avg_latency_ms is None:
            h.avg_latency_ms = latency_ms
        else:
            h.avg_latency_ms = (h.avg_latency_ms * 0.7) + (latency_ms * 0.3)

    def _record_failure(self, provider: LiveProvider, exc: ProviderError) -> None:
        h = self._health[provider.name]
        h.total_requests += 1
        h.total_failures += 1
        h.consecutive_failures += 1
        h.last_status_code = exc.status
        h.last_error = str(exc)[:240]
        h.last_attempt_at = datetime.now(UTC)
        h.status = "blocked" if exc.status in (401, 403, 429) else "degraded"
