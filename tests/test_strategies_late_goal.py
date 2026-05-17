from afp.strategies.late_goal import LateGoalHunter


def test_triggers_when_open_and_tied(snapshot_live):
    snapshot_live.live.minute = 78
    snapshot_live.live.home_shots = 16
    snapshot_live.live.away_shots = 12
    snapshot_live.live.home_xg = 1.7
    snapshot_live.live.away_xg = 1.2
    r = LateGoalHunter().evaluate(snapshot_live)
    assert r.market == "over_0.5_75plus"
    assert r.triggered is True


def test_skipped_before_70(snapshot_live):
    snapshot_live.live.minute = 60
    r = LateGoalHunter().evaluate(snapshot_live)
    assert r.triggered is False
