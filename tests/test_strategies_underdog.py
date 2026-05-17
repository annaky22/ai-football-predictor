from afp.strategies.underdog_pressure import UnderdogPressure


def test_underdog_pressure_triggers(snapshot_live):
    snapshot_live.live.minute = 55
    snapshot_live.live.home_score = 0  # underdog (away) is level despite lower Elo
    snapshot_live.live.away_score = 0
    snapshot_live.live.away_shots = 10
    snapshot_live.live.home_shots = 6
    snapshot_live.live.away_xg = 1.0
    snapshot_live.live.home_xg = 0.5
    snapshot_live.live.away_dangerous_attacks = 18
    snapshot_live.live.momentum = -25.0
    r = UnderdogPressure().evaluate(snapshot_live)
    assert r.features["underdog"] == "Away FC"


def test_skipped_when_no_elo(snapshot_live):
    snapshot_live.pre_match.home_elo = None
    snapshot_live.pre_match.away_elo = None
    r = UnderdogPressure().evaluate(snapshot_live)
    assert r.triggered is False
