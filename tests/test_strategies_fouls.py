from afp.strategies.fouls_cards import FoulsAndCards


def test_pre_match_uses_form(snapshot_prematch):
    snapshot_prematch.pre_match.home_form.avg_yellow = 3.0
    snapshot_prematch.pre_match.away_form.avg_yellow = 3.2
    snapshot_prematch.pre_match.is_derby = True
    snapshot_prematch.pre_match.referee_strictness = 5.0
    r = FoulsAndCards().evaluate(snapshot_prematch)
    assert r.market == "over_4.5_yellow"


def test_live_pace_triggers(snapshot_live):
    snapshot_live.live.minute = 70
    snapshot_live.live.home_fouls = 11
    snapshot_live.live.away_fouls = 12
    snapshot_live.live.home_yellow = 3
    snapshot_live.live.away_yellow = 3
    snapshot_live.pre_match.is_derby = True
    r = FoulsAndCards().evaluate(snapshot_live)
    assert r.features["total_fouls"] == 23
