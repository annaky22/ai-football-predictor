"""Google Gemini provider via ``google-generativeai``."""

from __future__ import annotations

import asyncio

from afp.ai.base import AIProvider, AIResponse
from afp.config import get_settings
from afp.logger import get_logger
from afp.schemas.match import MatchSnapshot
from afp.strategies.base import StrategyResult

log = get_logger("ai.gemini")


class GeminiProvider(AIProvider):
    name = "gemini"

    def __init__(self, model: str = "gemini-1.5-flash") -> None:
        self.model_name = model
        self._client = None
        api_key = get_settings().gemini_api_key
        if api_key:
            try:
                import google.generativeai as genai  # type: ignore

                genai.configure(api_key=api_key)
                self._client = genai.GenerativeModel(model)
            except Exception as exc:  # pragma: no cover
                log.warning("Gemini init failed: {}", exc)

    async def describe_signal(
        self, snapshot: MatchSnapshot, result: StrategyResult, strategy_name: str
    ) -> AIResponse:
        if self._client is None:
            return AIResponse(text="", provider=self.name, error="not configured")
        prompt = self.build_prompt(snapshot, result, strategy_name)
        try:
            resp = await asyncio.to_thread(self._client.generate_content, prompt)
            text = (resp.text or "").strip()
            return AIResponse(text=text, provider=self.name, model=self.model_name)
        except Exception as exc:  # pragma: no cover
            log.warning("Gemini generate failed: {}", exc)
            return AIResponse(text="", provider=self.name, error=str(exc))

    async def health_check(self) -> bool:
        return self._client is not None
