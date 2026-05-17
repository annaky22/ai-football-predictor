from afp.strategies.red_card_impact import RedCardImpact


def test_skipped_without_red_card(snapshot_live):
    r = RedCardImpact().evaluate(snapshot_live)
    assert r.triggered is False
    assert "no red cards" in r.reasoning


def test_triggers_after_red_card(snapshot_live):
    snapshot_live.live.minute = 60
    snapshot_live.live.home_red = 1  # home is down to 10
    snapshot_live.live.away_xg = 1.4
    snapshot_live.live.away_shots = 12
    r = RedCardImpact().evaluate(snapshot_live)
    assert r.market == "next_goal"
    assert r.pick == "Away FC"
