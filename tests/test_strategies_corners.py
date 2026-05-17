from afp.strategies.corners_pressure import CornersPressure


def test_triggers_when_favourite_chases(snapshot_live):
    snapshot_live.live.minute = 55
    snapshot_live.live.home_corners = 7
    snapshot_live.live.away_corners = 2
    snapshot_live.live.home_shots = 12
    snapshot_live.live.away_shots = 4
    snapshot_live.live.home_possession = 65.0
    snapshot_live.live.away_possession = 35.0
    snapshot_live.live.pressure_index = 60.0
    snapshot_live.live.away_score = 1  # favourite (home) chasing
    r = CornersPressure().evaluate(snapshot_live)
    assert r.market.startswith("over_") and r.market.endswith("_corners")
    assert r.features["pressing_team"] == "Home FC"


def test_skipped_too_early(snapshot_live):
    snapshot_live.live.minute = 10
    r = CornersPressure().evaluate(snapshot_live)
    assert r.triggered is False
