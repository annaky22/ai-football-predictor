"""Unit tests for :class:`HttpFetcher` using ``respx`` to mock httpx."""

import httpx
import pytest
import respx

from afp.live.fetcher import FetchError, HttpFetcher


@pytest.mark.asyncio
@respx.mock
async def test_httpx_fetcher_returns_json():
    respx.get("https://example.com/data").mock(
        return_value=httpx.Response(200, json={"ok": True, "n": 1})
    )

    async with HttpFetcher(backend="httpx", referer="https://example.com/") as f:
        data = await f.get_json("https://example.com/data")
    assert data == {"ok": True, "n": 1}


@pytest.mark.asyncio
@respx.mock
async def test_httpx_fetcher_sends_browser_headers():
    route = respx.get("https://example.com/data").mock(
        return_value=httpx.Response(200, json=[])
    )

    async with HttpFetcher(backend="httpx", referer="https://example.com/") as f:
        await f.get_json("https://example.com/data")

    assert route.called
    request = route.calls.last.request
    ua = request.headers.get("User-Agent") or ""
    assert "Mozilla/5.0" in ua
    assert request.headers.get("Referer") == "https://example.com/"
    assert "Sec-Ch-Ua" in request.headers
    assert "Accept-Language" in request.headers


@pytest.mark.asyncio
@respx.mock
async def test_httpx_fetcher_raises_on_403_without_retry():
    route = respx.get("https://example.com/blocked").mock(
        return_value=httpx.Response(403, text="forbidden")
    )

    async with HttpFetcher(backend="httpx") as f:
        with pytest.raises(FetchError) as ei:
            await f.get_json("https://example.com/blocked", retries=3)
    assert ei.value.status == 403
    # 403 is non-retryable client error → exactly one call.
    assert route.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_httpx_fetcher_retries_on_500():
    route = respx.get("https://example.com/flaky").mock(
        side_effect=[
            httpx.Response(503, text=""),
            httpx.Response(200, json={"ok": True}),
        ]
    )

    async with HttpFetcher(backend="httpx") as f:
        data = await f.get_json("https://example.com/flaky", retries=3)
    assert data == {"ok": True}
    assert route.call_count == 2
