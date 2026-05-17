"""DeepSeek provider via its OpenAI-compatible REST endpoint."""

from __future__ import annotations

import httpx

from afp.ai.base import AIProvider, AIResponse
from afp.config import get_settings
from afp.logger import get_logger
from afp.schemas.match import MatchSnapshot
from afp.strategies.base import StrategyResult

log = get_logger("ai.deepseek")


class DeepSeekProvider(AIProvider):
    name = "deepseek"

    def __init__(self, model: str = "deepseek-chat") -> None:
        self.model_name = model
        self._api_key = get_settings().deepseek_api_key
        self._base_url = "https://api.deepseek.com"

    async def describe_signal(
        self, snapshot: MatchSnapshot, result: StrategyResult, strategy_name: str
    ) -> AIResponse:
        if not self._api_key:
            return AIResponse(text="", provider=self.name, error="not configured")
        prompt = self.build_prompt(snapshot, result, strategy_name)
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{self._base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self.model_name,
                        "messages": [
                            {"role": "system", "content": "Ти спортивний аналітик-помічник."},
                            {"role": "user", "content": prompt},
                        ],
                        "temperature": 0.5,
                        "max_tokens": 300,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                text = data["choices"][0]["message"]["content"].strip()
                return AIResponse(text=text, provider=self.name, model=self.model_name)
        except Exception as exc:  # pragma: no cover
            log.warning("DeepSeek generate failed: {}", exc)
            return AIResponse(text="", provider=self.name, error=str(exc))

    async def health_check(self) -> bool:
        return bool(self._api_key)
