"""Telegram message formatters."""

from __future__ import annotations

from afp.schemas.match import MatchSnapshot
from afp.strategies.base import StrategyResult

RISK_EMOJI = {"low": "🟢", "medium": "🟡", "high": "🔴"}


def format_signal(
    snapshot: MatchSnapshot,
    result: StrategyResult,
    strategy_name: str,
    ai_text: str | None = None,
) -> str:
    """Return a Telegram HTML-formatted signal post."""

    live = snapshot.live
    header = f"<b>⚽ {snapshot.home_team} — {snapshot.away_team}</b>"
    if snapshot.league:
        header += f"\n<i>{snapshot.league}</i>"
    if live:
        header += (
            f"\n⏱ {live.minute}' • <b>{live.home_score}-{live.away_score}</b>"
            f" • xG {live.home_xg:.2f}-{live.away_xg:.2f}"
        )

    body = (
        f"\n\n🎯 <b>{strategy_name}</b>"
        f"\nРинок: <code>{result.market}</code>"
        f"\nСтавка: <b>{result.pick}</b>"
        f"\nProbability: <b>{result.probability:.2f}</b>"
        f"\nConfidence: <b>{result.confidence}%</b> {RISK_EMOJI.get(result.risk, '⚪')}"
        f" • Risk: <b>{result.risk}</b>"
    )

    reasoning = f"\n\n🧠 {result.reasoning}" if result.reasoning else ""
    ai = f"\n\n🤖 {ai_text}" if ai_text else ""

    return header + body + reasoning + ai
