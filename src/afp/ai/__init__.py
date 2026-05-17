"""AI provider abstraction (Gemini / OpenAI / DeepSeek / stub)."""

from afp.ai.base import AIProvider, AIResponse
from afp.ai.factory import get_ai_provider

__all__ = ["AIProvider", "AIResponse", "get_ai_provider"]
