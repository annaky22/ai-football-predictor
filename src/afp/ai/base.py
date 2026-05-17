"""AI provider interface + shared response dataclass."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from afp.schemas.match import MatchSnapshot
from afp.strategies.base import StrategyResult


@dataclass
class AIResponse:
    text: str
    provider: str
    model: str | None = None
    error: str | None = None


class AIProvider(ABC):
    """Abstract base for AI providers."""

    name: str = "base"

    @abstractmethod
    async def describe_signal(
        self, snapshot: MatchSnapshot, result: StrategyResult, strategy_name: str
    ) -> AIResponse:
        """Generate a short, human-readable Telegram-style description."""

    @abstractmethod
    async def health_check(self) -> bool:
        """Return True if the provider is configured and reachable."""

    # ---- prompt helpers ----------------------------------------------

    @staticmethod
    def build_prompt(
        snapshot: MatchSnapshot, result: StrategyResult, strategy_name: str
    ) -> str:
        live = snapshot.live
        pre = snapshot.pre_match
        lines: list[str] = []
        lines.append(f"Стратегія: {strategy_name}")
        lines.append(f"Матч: {snapshot.home_team} — {snapshot.away_team}")
        if snapshot.league:
            lines.append(f"Ліга: {snapshot.league}")
        if live:
            lines.append(
                f"Live: {live.minute}' рахунок {live.home_score}-{live.away_score}, "
                f"xG {live.home_xg:.2f}-{live.away_xg:.2f}, shots {live.home_shots}-{live.away_shots}, "
                f"corners {live.home_corners}-{live.away_corners}, "
                f"YEL {live.home_yellow}-{live.away_yellow}, RED {live.home_red}-{live.away_red}, "
                f"possession {live.home_possession:.0f}-{live.away_possession:.0f}, "
                f"pressure {live.pressure_index:.0f}, momentum {live.momentum:.0f}"
            )
        if pre:
            lines.append(
                f"Pre-match форма: {pre.home_form.streak or '—'} / {pre.away_form.streak or '—'}, "
                f"Elo {pre.home_elo or '—'} / {pre.away_elo or '—'}"
            )
        lines.append("")
        lines.append(
            f"Сигнал: ринок={result.market}, ставка={result.pick}, "
            f"probability={result.probability:.2f}, confidence={result.confidence}%, "
            f"risk={result.risk}."
        )
        lines.append(f"Обґрунтування правилами: {result.reasoning}")
        lines.append("")
        lines.append(
            "Напиши коротке (≤4 речення) пояснення українською мовою у стилі Telegram-сигналу: "
            "що відбувається в матчі, чому ставимо на цей ринок, який ризик. "
            "Не використовуй жодних markdown-таблиць, лише звичайний текст з емодзі за потреби."
        )
        return "\n".join(lines)
