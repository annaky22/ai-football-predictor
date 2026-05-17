from afp.strategies import ALL_STRATEGIES, STRATEGY_REGISTRY, get_strategy, list_strategies


def test_registry_has_eight_strategies():
    assert len(ALL_STRATEGIES) == 8
    keys = {m.key for m in ALL_STRATEGIES}
    assert keys == {
        "second_half_goal",
        "fouls_cards",
        "corners_pressure",
        "late_goal_hunter",
        "btts",
        "over_2_5",
        "underdog_pressure",
        "red_card_impact",
    }


def test_registry_lookup_returns_instance():
    for key in STRATEGY_REGISTRY:
        instance = get_strategy(key)
        assert instance.key == key


def test_list_strategies_returns_metadata():
    metas = list_strategies()
    assert all(m.name for m in metas)
    assert all(m.description for m in metas)
