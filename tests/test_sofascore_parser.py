"""Helper-level tests for the Sofascore live provider."""

from afp.live.providers._pressure import derive_pressure, to_float, to_int
from afp.live.providers.sofascore import SofascoreProvider, _safe
from afp.schemas.match import LiveStats


def test_to_int_handles_percent_and_fraction():
    assert to_int("50%") == 50
    assert to_int("12/18") == 12
    assert to_int(None) == 0
    assert to_int("") == 0
    assert to_int(3) == 3


def test_to_float_handles_strings():
    assert to_float("1.23") == 1.23
    assert to_float("80%") == 80.0
    assert to_float(None) == 0.0


def test_safe_returns_tuple_from_block():
    block = [
        {"name": "Total shots", "home": 10, "away": 5},
        {"name": "Corner kicks", "home": "7", "away": "3"},
    ]
    assert _safe(block, "Total shots") == (10, 5)
    assert _safe(block, "Corner kicks") == ("7", "3")
    assert _safe(None, "x") == (None, None)


def test_extract_minute_from_status_description():
    e1 = {"status": {"description": "1st half"}, "time": {}}
    e2 = {"status": {"description": "2nd half"}, "time": {}}
    e3 = {"status": {"description": "Halftime"}, "time": {}}
    assert SofascoreProvider._extract_minute(e1) == 30
    assert SofascoreProvider._extract_minute(e2) == 75
    assert SofascoreProvider._extract_minute(e3) == 45


def test_derive_pressure_bounded():
    live = LiveStats(
        minute=70,
        home_shots=15, away_shots=5,
        home_dangerous_attacks=30, away_dangerous_attacks=10,
        home_corners=8, away_corners=2,
        home_possession=65, away_possession=35,
    )
    pressure, momentum = derive_pressure(live)
    assert 0.0 <= pressure <= 100.0
    assert -100.0 <= momentum <= 100.0
    assert momentum > 0  # home is pressing
