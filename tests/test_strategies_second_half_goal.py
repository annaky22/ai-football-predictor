from afp.strategies.second_half_goal import SecondHalfGoal


def test_triggers_when_pressure_high(snapshot_live):
    strat = SecondHalfGoal()
    r = strat.evaluate(snapshot_live)
    assert r.market == "over_0.5_match"
    assert r.confidence >= 60
    assert r.triggered is True


def test_skipped_if_too_early(snapshot_live):
    snapshot_live.live.minute = 30
    r = SecondHalfGoal().evaluate(snapshot_live)
    assert r.triggered is False
    assert "minute" in r.reasoning


def test_skipped_if_no_live(snapshot_prematch):
    r = SecondHalfGoal().evaluate(snapshot_prematch)
    assert r.triggered is False


def test_skipped_if_too_many_goals(snapshot_live):
    snapshot_live.live.home_score = 2
    snapshot_live.live.away_score = 1
    r = SecondHalfGoal().evaluate(snapshot_live)
    assert r.triggered is False
