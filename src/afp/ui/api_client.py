"""Thin HTTP client used by the Qt UI to call the local FastAPI backend."""

from __future__ import annotations

from typing import Any

import httpx

from afp.config import get_settings


class BackendClient:
    """Synchronous httpx client (we run inside Qt's main thread via signals)."""

    def __init__(self, base_url: str | None = None, timeout: float = 30.0) -> None:
        settings = get_settings()
        self.base_url = base_url or f"http://{settings.backend_host}:{settings.backend_port}"
        self._client = httpx.Client(base_url=self.base_url, timeout=timeout)

    def close(self) -> None:
        self._client.close()

    # ------------------------------------------------------------------
    # Generic helpers

    def _get(self, path: str, **kwargs: Any) -> Any:
        r = self._client.get(path, **kwargs)
        r.raise_for_status()
        return r.json()

    def _post(self, path: str, json: Any | None = None) -> Any:
        r = self._client.post(path, json=json)
        r.raise_for_status()
        return r.json()

    def _patch(self, path: str, json: Any) -> Any:
        r = self._client.patch(path, json=json)
        r.raise_for_status()
        return r.json()

    def _delete(self, path: str) -> Any:
        r = self._client.delete(path)
        r.raise_for_status()
        return r.json()

    # ------------------------------------------------------------------
    # API

    def health(self) -> dict:
        return self._get("/health")

    def list_strategies(self) -> list[dict]:
        return self._get("/strategies")

    def update_strategy(self, key: str, **payload: Any) -> dict:
        return self._patch(f"/strategies/{key}", json=payload)

    def list_signals(self, limit: int = 100) -> list[dict]:
        return self._get(f"/signals?limit={limit}")

    def list_matches(self, limit: int = 50) -> list[dict]:
        return self._get(f"/matches?limit={limit}")

    def live_status(self) -> dict:
        return self._get("/live/status")

    def live_start(self) -> dict:
        return self._post("/live/start")

    def live_stop(self) -> dict:
        return self._post("/live/stop")

    def live_snapshots(self) -> list[dict]:
        return self._get("/live/snapshots")

    def live_providers(self) -> dict:
        """Return ``{active: name|None, providers: [ProviderHealth dict]}``."""

        return self._get("/live/providers")

    def telegram_channels(self) -> list[dict]:
        return self._get("/telegram/channels")

    def add_telegram_channel(self, title: str, chat_id: str, **kwargs: Any) -> dict:
        return self._post(
            "/telegram/channels", json={"title": title, "chat_id": chat_id, **kwargs}
        )

    def delete_telegram_channel(self, channel_id: int) -> dict:
        return self._delete(f"/telegram/channels/{channel_id}")

    def test_telegram(self, chat_id: str, text: str) -> dict:
        return self._post("/telegram/test", json={"chat_id": chat_id, "text": text})

    def check_telegram(self) -> dict:
        return self._get("/telegram/check")

    def ai_providers(self) -> list[dict]:
        return self._get("/ai/providers")

    def settings(self) -> dict:
        return self._get("/settings")

    def stats(self) -> dict:
        return self._get("/statistics/summary")
