"""Pluggable HTTP fetcher with browser-like headers and anti-bot fallbacks.

The fetcher exposes a single async ``get_json`` method so providers don't
have to care which backend is currently active. Two backends are supported
out of the box:

* ``httpx`` (default) — async, fast, full control over headers and proxies.
* ``cloudscraper`` — sync (executed in a thread) wrapper that bypasses most
  Cloudflare "I'm Under Attack" challenges. Used as a fallback when sites
  like Flashscore return 403 from plain httpx.

Two more backends (``playwright`` and ``selenium``) are accepted by the
configuration enum but are not wired up by default. They will be lazily
imported only when explicitly selected so the base install stays light.
"""

from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Mapping
from typing import Any, Literal

import httpx
from tenacity import (
    AsyncRetrying,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential_jitter,
)

from afp.logger import get_logger

log = get_logger("live.fetcher")

FetcherKind = Literal["httpx", "cloudscraper", "playwright", "selenium"]

# A rotating pool of recent desktop Chrome / Firefox user agents.
_USER_AGENTS: tuple[str, ...] = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.6367.207 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:127.0) "
    "Gecko/20100101 Firefox/127.0",
)


def _baseline_headers(user_agent: str, referer: str | None) -> dict[str, str]:
    """Return a set of headers that mimics a real Chrome/Firefox tab."""

    headers: dict[str, str] = {
        "User-Agent": user_agent,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-site",
        "Sec-Ch-Ua": '"Chromium";v="126", "Google Chrome";v="126", "Not:A-Brand";v="24"',
        "Sec-Ch-Ua-Mobile": "?0",
        "Sec-Ch-Ua-Platform": '"Windows"',
        "DNT": "1",
    }
    if referer:
        headers["Referer"] = referer
        headers["Origin"] = referer.rstrip("/")
    return headers


class FetchError(RuntimeError):
    """Raised when a fetcher cannot get a valid response.

    Carries an HTTP status when the failure originated from a server
    response so providers can decide whether to retry or fail over.
    """

    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def _is_retryable_error(exc: BaseException) -> bool:
    """Should ``AsyncRetrying`` retry on this exception?

    * Network/timeout/parse errors (``status is None``) → retry.
    * HTTP 408 / 429 / 5xx → retry.
    * Other 4xx (e.g. 401, 403, 404) → do **not** retry; surface the error
      immediately so the manager can fail over to another provider.
    """

    if not isinstance(exc, FetchError):
        return False
    status = exc.status
    if status is None:
        return True
    return status in (408, 429) or status >= 500


class HttpFetcher:
    """Pluggable HTTP fetcher.

    Each provider gets its own instance so headers (especially ``Referer``)
    can match the site being scraped. Backends are constructed lazily on
    first use.
    """

    def __init__(
        self,
        *,
        backend: FetcherKind = "httpx",
        referer: str | None = None,
        proxy: str | None = None,
        timeout: float = 15.0,
        user_agent: str | None = None,
        extra_headers: Mapping[str, str] | None = None,
    ) -> None:
        self.backend: FetcherKind = backend
        self._referer = referer
        self._proxy = proxy
        self._timeout = timeout
        self._fixed_user_agent = user_agent
        self._extra_headers = dict(extra_headers or {})

        self._httpx_client: httpx.AsyncClient | None = None
        self._cloudscraper_session: Any = None  # cloudscraper.CloudScraper
        self._closed = False

    # ------------------------------------------------------------------
    # public

    async def get_json(
        self,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
        extra_headers: Mapping[str, str] | None = None,
        retries: int = 3,
    ) -> Any:
        """Async GET → parsed JSON.

        Raises :class:`FetchError` on any non-retryable failure or after
        exhausting retries.
        """

        if self._closed:
            raise FetchError("fetcher is closed")

        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(max(1, retries)),
            wait=wait_exponential_jitter(initial=1.0, max=15.0, jitter=2.0),
            retry=retry_if_exception(_is_retryable_error),
            reraise=True,
        ):
            with attempt:
                ua = self._fixed_user_agent or random.choice(_USER_AGENTS)
                headers = _baseline_headers(ua, self._referer)
                headers.update(self._extra_headers)
                if extra_headers:
                    headers.update(extra_headers)

                started = time.perf_counter()
                try:
                    if self.backend == "httpx":
                        data, status = await self._get_httpx(url, params, headers)
                    elif self.backend == "cloudscraper":
                        data, status = await self._get_cloudscraper(url, params, headers)
                    elif self.backend in ("playwright", "selenium"):
                        data, status = await self._get_browser(url, params, headers)
                    else:  # pragma: no cover - guarded by Literal
                        raise FetchError(f"unknown fetcher backend: {self.backend}")
                except FetchError as exc:
                    log.warning(
                        "fetch fail backend={} url={} status={} err={}",
                        self.backend,
                        url,
                        exc.status,
                        exc,
                    )
                    raise
                latency_ms = (time.perf_counter() - started) * 1000
                log.debug(
                    "fetch ok backend={} url={} status={} latency_ms={:.0f}",
                    self.backend,
                    url,
                    status,
                    latency_ms,
                )
                return data

        raise FetchError(f"failed to fetch {url}")  # pragma: no cover

    async def close(self) -> None:
        self._closed = True
        if self._httpx_client is not None:
            await self._httpx_client.aclose()
            self._httpx_client = None
        if self._cloudscraper_session is not None:
            session = self._cloudscraper_session
            self._cloudscraper_session = None
            await asyncio.to_thread(session.close)

    async def __aenter__(self) -> HttpFetcher:
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    # ------------------------------------------------------------------
    # httpx backend

    def _ensure_httpx(self) -> httpx.AsyncClient:
        if self._httpx_client is None:
            kwargs: dict[str, Any] = {"timeout": httpx.Timeout(self._timeout, connect=10.0)}
            if self._proxy:
                # httpx>=0.28 prefers ``proxy`` (single) over ``proxies`` mapping.
                kwargs["proxy"] = self._proxy
            self._httpx_client = httpx.AsyncClient(**kwargs)
        return self._httpx_client

    async def _get_httpx(
        self,
        url: str,
        params: Mapping[str, Any] | None,
        headers: Mapping[str, str],
    ) -> tuple[Any, int]:
        client = self._ensure_httpx()
        try:
            resp = await client.get(url, params=params, headers=dict(headers))
        except httpx.HTTPError as exc:
            raise FetchError(f"httpx error: {exc}") from exc
        if resp.status_code >= 400:
            raise FetchError(
                f"HTTP {resp.status_code} for {url}",
                status=resp.status_code,
            )
        try:
            return resp.json(), resp.status_code
        except ValueError as exc:
            raise FetchError(f"non-JSON response from {url}: {exc}") from exc

    # ------------------------------------------------------------------
    # cloudscraper backend (sync lib, executed in thread)

    def _ensure_cloudscraper(self) -> Any:
        if self._cloudscraper_session is None:
            try:
                import cloudscraper  # type: ignore[import-not-found]
            except ImportError as exc:  # pragma: no cover - depends on env
                raise FetchError(
                    "cloudscraper backend requested but the 'cloudscraper' "
                    "package is not installed. Install with: pip install cloudscraper"
                ) from exc
            self._cloudscraper_session = cloudscraper.create_scraper(
                browser={"browser": "chrome", "platform": "windows", "mobile": False},
            )
            if self._proxy:
                self._cloudscraper_session.proxies = {"http": self._proxy, "https": self._proxy}
        return self._cloudscraper_session

    async def _get_cloudscraper(
        self,
        url: str,
        params: Mapping[str, Any] | None,
        headers: Mapping[str, str],
    ) -> tuple[Any, int]:
        session = self._ensure_cloudscraper()

        def _do() -> tuple[Any, int]:
            r = session.get(url, params=dict(params or {}), headers=dict(headers), timeout=self._timeout)
            if r.status_code >= 400:
                raise FetchError(f"HTTP {r.status_code} for {url}", status=r.status_code)
            try:
                return r.json(), r.status_code
            except ValueError as exc:
                raise FetchError(f"non-JSON response from {url}: {exc}") from exc

        return await asyncio.to_thread(_do)

    # ------------------------------------------------------------------
    # playwright / selenium backends (lazy, optional)

    async def _get_browser(
        self,
        url: str,
        params: Mapping[str, Any] | None,
        headers: Mapping[str, str],
    ) -> tuple[Any, int]:
        # Browser-based scraping is intentionally heavy and depends on
        # optional extras. We keep it as a placeholder rather than a full
        # implementation: providers should set ``backend='playwright'`` only
        # after the user has installed the corresponding extra.
        raise FetchError(
            f"backend '{self.backend}' is not implemented in this build. "
            "Install playwright/selenium and provide a custom HttpFetcher."
        )
