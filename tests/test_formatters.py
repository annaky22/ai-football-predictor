from afp.strategies.base import StrategyResult
from afp.telegram_bot.formatters import format_signal


def test_format_signal_contains_match_and_pick(snapshot_live):
    result = StrategyResult(
        triggered=True,
        market="over_0.5_2H",
        pick="yes",
        probability=0.71,
        confidence=71,
        risk="medium",
        reasoning="test",
        features={},
        minute=60,
    )
    text = format_signal(snapshot_live, result, "Second Half Goal", ai_text="AI note")
    assert "Home FC" in text and "Away FC" in text
    assert "over_0.5_2H" in text
    assert "AI note" in text
    assert "Second Half Goal" in text
