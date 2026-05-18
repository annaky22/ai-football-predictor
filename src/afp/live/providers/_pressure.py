"""Shared helper for computing pressure_index + momentum from live stats."""

from __future__ import annotations

import re

from afp.schemas.match import LiveStats

# Fotmob/Sofascore happily return minute strings like "45'", "45+1", "HT",
# "Full time". ``_LEADING_INT`` extracts the first signed integer it sees so
# the parser degrades gracefully instead of silently returning zero.
_LEADING_INT = re.compile(r"-?\d+")


def derive_pressure(live: LiveStats) -> tuple[float, float]:
    """Compute (pressure_index, momentum), both in [-100, 100] for momentum
    and [0, 100] for pressure.
    """

    total_shots = live.home_shots + live.away_shots
    total_da = live.home_dangerous_attacks + live.away_dangerous_attacks
    total_corn = live.home_corners + live.away_corners
    intensity = (total_shots * 1.5) + (total_da * 1.0) + (total_corn * 2.0)
    pressure = min(100.0, intensity * 100.0 / 60.0)

    diff = (
        (live.home_shots - live.away_shots) * 1.5
        + (live.home_dangerous_attacks - live.away_dangerous_attacks)
        + (live.home_corners - live.away_corners) * 2
        + (live.home_possession - live.away_possession) / 10
    )
    momentum = max(-100.0, min(100.0, diff * 5))
    return pressure, momentum


def to_int(value: object) -> int:
    if value is None or value == "":
        return 0
    if isinstance(value, str):
        cleaned = value.split("/")[0].rstrip("%").rstrip("'").strip()
        try:
            return int(float(cleaned))
        except ValueError:
            match = _LEADING_INT.search(cleaned)
            if match:
                return int(match.group(0))
            return 0
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0


def to_float(value: object) -> float:
    if value is None or value == "":
        return 0.0
    if isinstance(value, str):
        cleaned = value.split("/")[0].rstrip("%").rstrip("'").strip()
        try:
            return float(cleaned)
        except ValueError:
            match = _LEADING_INT.search(cleaned)
            if match:
                return float(match.group(0))
            return 0.0
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0.0
