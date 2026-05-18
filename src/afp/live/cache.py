"""Tiny TTL cache used by the live provider manager.

This avoids hammering upstream providers when the UI polls every 5-10 sec
and the live monitor also polls every 15-30 sec. Async-safe (uses asyncio
locks so concurrent fetches collapse into one upstream request).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any, Generic, TypeVar

T = TypeVar("T")


class TTLCache(Generic[T]):
    """A very small async-aware TTL cache.

    Keys are arbitrary hashables. Values are tuples ``(expires_at, value)``.
    Concurrent calls for the same missing key are coalesced via a per-key
    asyncio.Lock so we don't fire the upstream loader N times.
    """

    def __init__(self, default_ttl: float) -> None:
        self._default_ttl = default_ttl
        self._store: dict[Any, tuple[float, T]] = {}
        self._locks: dict[Any, asyncio.Lock] = {}
        self._global_lock = asyncio.Lock()

    async def get_or_set(
        self,
        key: Any,
        loader: Callable[[], Awaitable[T]],
        *,
        ttl: float | None = None,
    ) -> T:
        ttl = ttl if ttl is not None else self._default_ttl
        now = time.monotonic()
        cached = self._store.get(key)
        if cached and cached[0] > now:
            return cached[1]

        async with self._global_lock:
            lock = self._locks.setdefault(key, asyncio.Lock())

        async with lock:
            # Re-check after acquiring lock — someone else may have populated.
            cached = self._store.get(key)
            if cached and cached[0] > time.monotonic():
                return cached[1]
            value = await loader()
            # Compute the expiration AFTER the loader returns so a slow
            # upstream call doesn't eat into the cache's TTL window.
            self._store[key] = (time.monotonic() + ttl, value)
            return value

    def invalidate(self, key: Any) -> None:
        self._store.pop(key, None)

    def clear(self) -> None:
        self._store.clear()
        self._locks.clear()
