import pytest

from afp.ai.stub import StubProvider
from afp.strategies.base import StrategyResult


@pytest.mark.asyncio
async def test_stub_returns_text(snapshot_live):
    stub = StubProvider()
    result = StrategyResult(
        triggered=True,
        market="over_0.5_2H",
        pick="yes",
        probability=0.7,
        confidence=70,
        risk="medium",
        reasoning="test reasoning",
        features={},
        minute=62,
    )
    resp = await stub.describe_signal(snapshot_live, result, "Test Strategy")
    assert "Test Strategy" in resp.text
    assert resp.error is None
    assert resp.provider == "stub"


@pytest.mark.asyncio
async def test_stub_health_check():
    stub = StubProvider()
    assert await stub.health_check() is True
