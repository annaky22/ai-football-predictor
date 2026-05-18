"""Tests for failover, caching and health bookkeeping in LiveProviderManager."""

from __future__ import annotations

import asyncio

import pytest

from afp.live.base import LiveProvider, ProviderError
from afp.live.manager import LiveProviderManager
from afp.live.types import LiveMatchHeader
from afp.schemas.match import LiveStats, MatchSnapshot


class _FakeProvider(LiveProvider):
    name = "fake"

    def __init__(
        self,
        name: str,
        *,
        headers: list[LiveMatchHeader] | None = None,
        list_error: ProviderError | None = None,
        snapshot_error: ProviderError | None = None,
    ) -> None:
        # Bypass base __init__ — fakes don't need a real fetcher.
        self.name = name  # type: ignore[assignment]
        self._headers = headers or []
        self._list_error = list_error
        self._snapshot_error = snapshot_error
        self.list_calls = 0
        self.snapshot_calls = 0

    async def list_live_matches(self) -> list[LiveMatchHeader]:
        self.list_calls += 1
        if self._list_error:
            raise self._list_error
        return list(self._headers)

    async def get_match_snapshot(self, header: LiveMatchHeader) -> MatchSnapshot:
        self.snapshot_calls += 1
        if self._snapshot_error:
            raise self._snapshot_error
        return MatchSnapshot(
            source=self.name,
            external_id=header.external_id,
            home_team=header.home_team,
            away_team=header.away_team,
            status="live",
            live=LiveStats(minute=header.minute or 0),
        )

    async def close(self) -> None:  # no-op fake
        return None


def _hdr(provider: str, ext: str, home: str = "H", away: str = "A") -> LiveMatchHeader:
    return LiveMatchHeader(
        provider=provider,
        external_id=ext,
        raw_id=ext,
        home_team=home,
        away_team=away,
        minute=30,
    )


@pytest.mark.asyncio
async def test_manager_uses_first_healthy_provider():
    primary = _FakeProvider("primary", headers=[_hdr("primary", "1")])
    secondary = _FakeProvider("secondary", headers=[_hdr("secondary", "9")])
    mgr = LiveProviderManager([primary, secondary], list_ttl=0.01, snapshot_ttl=0.01)

    headers = await mgr.list_live_matches()
    assert [h.external_id for h in headers] == ["1"]
    assert mgr.active_provider_name() == "primary"
    assert primary.list_calls == 1
    assert secondary.list_calls == 0


@pytest.mark.asyncio
async def test_manager_fails_over_on_403():
    blocked = _FakeProvider(
        "sofascore", list_error=ProviderError("HTTP 403", status=403)
    )
    fallback = _FakeProvider("fotmob", headers=[_hdr("fotmob", "42")])
    mgr = LiveProviderManager([blocked, fallback], list_ttl=0.01, snapshot_ttl=0.01)

    headers = await mgr.list_live_matches()
    assert [h.external_id for h in headers] == ["42"]
    assert mgr.active_provider_name() == "fotmob"

    healths = {h.name: h for h in mgr.health()}
    assert healths["sofascore"].status == "blocked"
    assert healths["sofascore"].last_status_code == 403
    assert healths["sofascore"].consecutive_failures == 1
    assert healths["fotmob"].status == "ok"
    assert healths["fotmob"].last_ok_at is not None


@pytest.mark.asyncio
async def test_manager_fails_over_on_network_error():
    broken = _FakeProvider("sofascore", list_error=ProviderError("boom", status=None))
    fallback = _FakeProvider("fotmob", headers=[_hdr("fotmob", "1")])
    mgr = LiveProviderManager([broken, fallback], list_ttl=0.01, snapshot_ttl=0.01)

    headers = await mgr.list_live_matches()
    assert mgr.active_provider_name() == "fotmob"
    assert len(headers) == 1
    h = {h.name: h for h in mgr.health()}
    assert h["sofascore"].status == "degraded"


@pytest.mark.asyncio
async def test_manager_fails_over_on_404():
    """Real-world regression: Fotmob's old /matches URL returns 404 after the
    API moved. The manager used to re-raise (the failover predicate only
    covered 401/403/408/429/5xx) which aborted the whole chain. Any provider
    error must now fall through to the next candidate.
    """

    moved = _FakeProvider("fotmob", list_error=ProviderError("HTTP 404", status=404))
    backup = _FakeProvider("sofascore", headers=[_hdr("sofascore", "7")])
    mgr = LiveProviderManager([moved, backup], list_ttl=0.01, snapshot_ttl=0.01)

    headers = await mgr.list_live_matches()
    assert [h.external_id for h in headers] == ["7"]
    assert mgr.active_provider_name() == "sofascore"
    h = {h.name: h for h in mgr.health()}
    assert h["fotmob"].status == "degraded"
    assert h["fotmob"].last_status_code == 404


@pytest.mark.asyncio
async def test_manager_returns_empty_when_all_fail():
    a = _FakeProvider("a", list_error=ProviderError("HTTP 429", status=429))
    b = _FakeProvider("b", list_error=ProviderError("HTTP 500", status=500))
    mgr = LiveProviderManager([a, b], list_ttl=0.01, snapshot_ttl=0.01)

    headers = await mgr.list_live_matches()
    assert headers == []
    assert mgr.active_provider_name() is None


@pytest.mark.asyncio
async def test_manager_caches_live_list():
    primary = _FakeProvider("primary", headers=[_hdr("primary", "1")])
    mgr = LiveProviderManager([primary], list_ttl=10.0, snapshot_ttl=10.0)

    await mgr.list_live_matches()
    await mgr.list_live_matches()
    await mgr.list_live_matches()
    assert primary.list_calls == 1  # subsequent calls hit the cache


@pytest.mark.asyncio
async def test_manager_fetch_live_snapshots_uses_active_provider():
    headers = [_hdr("primary", "1", "Ars", "Bay"), _hdr("primary", "2", "Liv", "Mil")]
    primary = _FakeProvider("primary", headers=headers)
    secondary = _FakeProvider("secondary", headers=[_hdr("secondary", "9")])
    mgr = LiveProviderManager([primary, secondary], list_ttl=10.0, snapshot_ttl=10.0)

    snapshots = await mgr.fetch_live_snapshots()
    assert {s.external_id for s in snapshots} == {"1", "2"}
    assert all(s.source == "primary" for s in snapshots)
    assert primary.snapshot_calls == 2
    assert secondary.snapshot_calls == 0


@pytest.mark.asyncio
async def test_manager_concurrent_list_calls_coalesce():
    primary = _FakeProvider("primary", headers=[_hdr("primary", "1")])
    mgr = LiveProviderManager([primary], list_ttl=10.0, snapshot_ttl=10.0)

    # Fire 5 concurrent requests — they should all share one upstream call.
    results = await asyncio.gather(*(mgr.list_live_matches() for _ in range(5)))
    assert all(len(r) == 1 for r in results)
    assert primary.list_calls == 1
