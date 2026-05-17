"""Pick the right AI provider based on app settings."""

from __future__ import annotations

from afp.ai.base import AIProvider
from afp.ai.deepseek import DeepSeekProvider
from afp.ai.gemini import GeminiProvider
from afp.ai.openai_provider import OpenAIProvider
from afp.ai.stub import StubProvider
from afp.config import get_settings


def get_ai_provider(name: str | None = None) -> AIProvider:
    """Return an AIProvider instance.

    ``name`` overrides the env var when provided.
    Falls back to :class:`StubProvider` if no key is configured.
    """

    settings = get_settings()
    chosen = (name or settings.ai_provider).lower()

    if chosen == "gemini" and settings.gemini_api_key:
        return GeminiProvider()
    if chosen == "openai" and settings.openai_api_key:
        return OpenAIProvider()
    if chosen == "deepseek" and settings.deepseek_api_key:
        return DeepSeekProvider()
    return StubProvider()


def list_available_providers() -> list[dict[str, object]]:
    s = get_settings()
    return [
        {"name": "gemini", "configured": bool(s.gemini_api_key)},
        {"name": "openai", "configured": bool(s.openai_api_key)},
        {"name": "deepseek", "configured": bool(s.deepseek_api_key)},
        {"name": "stub", "configured": True},
    ]
