"""OpenAI provider via the ``openai`` SDK."""

from __future__ import annotations

from afp.ai.base import AIProvider, AIResponse
from afp.config import get_settings
from afp.logger import get_logger
from afp.schemas.match import MatchSnapshot
from afp.strategies.base import StrategyResult

log = get_logger("ai.openai")


class OpenAIProvider(AIProvider):
    name = "openai"

    def __init__(self, model: str = "gpt-4o-mini") -> None:
        self.model_name = model
        self._client = None
        api_key = get_settings().openai_api_key
        if api_key:
            try:
                from openai import AsyncOpenAI  # type: ignore

                self._client = AsyncOpenAI(api_key=api_key)
            except Exception as exc:  # pragma: no cover
                log.warning("OpenAI init failed: {}", exc)

    async def describe_signal(
        self, snapshot: MatchSnapshot, result: StrategyResult, strategy_name: str
    ) -> AIResponse:
        if self._client is None:
            return AIResponse(text="", provider=self.name, error="not configured")
        prompt = self.build_prompt(snapshot, result, strategy_name)
        try:
            resp = await self._client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": "Ти спортивний аналітик-помічник."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.5,
                max_tokens=300,
            )
            text = (resp.choices[0].message.content or "").strip()
            return AIResponse(text=text, provider=self.name, model=self.model_name)
        except Exception as exc:  # pragma: no cover
            log.warning("OpenAI generate failed: {}", exc)
            return AIResponse(text="", provider=self.name, error=str(exc))

    async def health_check(self) -> bool:
        return self._client is not None
