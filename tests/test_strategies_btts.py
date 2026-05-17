from afp.strategies.btts import BttsPredictor


def test_pre_match_triggers_with_high_btts_pct(snapshot_prematch):
    snapshot_prematch.pre_match.home_form.btts_pct = 75
    snapshot_prematch.pre_match.away_form.btts_pct = 70
    snapshot_prematch.pre_match.home_form.avg_xg = 1.6
    snapshot_prematch.pre_match.away_form.avg_xg = 1.5
    snapshot_prematch.pre_match.home_form.avg_xga = 1.4
    snapshot_prematch.pre_match.away_form.avg_xga = 1.5
    r = BttsPredictor().evaluate(snapshot_prematch)
    assert r.market == "btts"
    assert r.triggered is True


def test_live_skipped_when_btts_already(snapshot_live):
    snapshot_live.live.home_score = 1
    snapshot_live.live.away_score = 1
    r = BttsPredictor().evaluate(snapshot_live)
    assert r.triggered is False
    assert "BTTS already" in r.reasoning
