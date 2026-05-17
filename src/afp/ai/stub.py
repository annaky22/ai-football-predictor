"""Stub AI provider — used when no API key is configured.

Generates a deterministic, template-based description from the rule-based
result so the app remains usable without any API key.
"""

from __future__ import annotations

from afp.ai.base import AIProvider, AIResponse
from afp.schemas.match import MatchSnapshot
from afp.strategies.base import StrategyResult


class StubProvider(AIProvider):
    name = "stub"

    async def describe_signal(
        self, snapshot: MatchSnapshot, result: StrategyResult, strategy_name: str
    ) -> AIResponse:
        live = snapshot.live
        head = f"⚽ {snapshot.home_team} — {snapshot.away_team}"
        if live:
            head += f" • {live.minute}' • {live.home_score}-{live.away_score}"
        lines = [
            head,
            f"🎯 {strategy_name}: {result.market} = {result.pick}",
            f"📈 P={result.probability:.2f} | confidence {result.confidence}% | risk {result.risk}",
            f"🧠 {result.reasoning}",
        ]
        return AIResponse(text="\n".join(lines), provider=self.name)

    async def health_check(self) -> bool:
        return True
