from afp.strategies.over_2_5 import Over25Scanner


def test_pre_match_high_xg(snapshot_prematch):
    snapshot_prematch.pre_match.home_form.avg_xg = 2.0
    snapshot_prematch.pre_match.away_form.avg_xg = 1.7
    r = Over25Scanner().evaluate(snapshot_prematch)
    assert r.market == "over_2.5"
    assert 0.0 <= r.probability <= 1.0


def test_live_already_over(snapshot_live):
    snapshot_live.live.home_score = 2
    snapshot_live.live.away_score = 1
    r = Over25Scanner().evaluate(snapshot_live)
    assert r.confidence == 100
    assert r.features["already_total_goals"] == 3
