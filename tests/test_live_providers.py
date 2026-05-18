"""End-to-end-ish tests for the concrete live providers (Sofascore + Fotmob).

These mock the HTTP layer with ``respx`` and verify the providers correctly
parse the upstream JSON, return ``LiveMatchHeader`` lists, and surface
:class:`ProviderError` with the right status on 403.
"""

from __future__ import annotations

import httpx
import pytest
import respx

from afp.live.base import ProviderError
from afp.live.fetcher import HttpFetcher
from afp.live.providers.fotmob import FotmobProvider
from afp.live.providers.sofascore import SofascoreProvider

# ---------------------------------------------------------------------------
# Sofascore
# ---------------------------------------------------------------------------


SOFA_LIVE_RESPONSE = {
    "events": [
        {
            "id": 12345678,
            "homeTeam": {"name": "Arsenal"},
            "awayTeam": {"name": "Chelsea"},
            "homeScore": {"current": 1},
            "awayScore": {"current": 0},
            "tournament": {"name": "Premier League"},
            "season": {"year": "23/24"},
            "status": {"description": "2nd half"},
            "time": {},
        }
    ]
}


@pytest.mark.asyncio
@respx.mock
async def test_sofascore_provider_parses_live_list():
    respx.get("https://api.sofascore.com/api/v1/sport/football/events/live").mock(
        return_value=httpx.Response(200, json=SOFA_LIVE_RESPONSE)
    )

    provider = SofascoreProvider(HttpFetcher(backend="httpx"))
    headers = await provider.list_live_matches()
    await provider.close()

    assert len(headers) == 1
    h = headers[0]
    assert h.provider == "sofascore"
    assert h.home_team == "Arsenal"
    assert h.away_team == "Chelsea"
    assert h.league == "Premier League"
    assert h.home_score == 1


@pytest.mark.asyncio
@respx.mock
async def test_sofascore_provider_surfaces_403():
    respx.get("https://api.sofascore.com/api/v1/sport/football/events/live").mock(
        return_value=httpx.Response(403, text="forbidden")
    )

    provider = SofascoreProvider(HttpFetcher(backend="httpx"))
    with pytest.raises(ProviderError) as ei:
        await provider.list_live_matches()
    await provider.close()
    assert ei.value.status == 403


# ---------------------------------------------------------------------------
# Fotmob
# ---------------------------------------------------------------------------


FOTMOB_MATCHES_RESPONSE = {
    "leagues": [
        {
            "name": "Premier League",
            "matches": [
                {
                    "id": 4193468,
                    "home": {"name": "Arsenal", "score": 2},
                    "away": {"name": "Chelsea", "score": 1},
                    "status": {
                        "started": True,
                        "finished": False,
                        "liveTime": {"short": "67"},
                        "utcTime": "2026-05-17T19:00:00Z",
                    },
                },
                {
                    "id": 1,
                    "home": {"name": "Pre", "score": 0},
                    "away": {"name": "Game", "score": 0},
                    "status": {
                        "started": False,
                        "finished": False,
                        "utcTime": "2026-05-17T21:00:00Z",
                    },
                },
                {
                    "id": 2,
                    "home": {"name": "Done", "score": 1},
                    "away": {"name": "Match", "score": 2},
                    "status": {
                        "started": True,
                        "finished": True,
                        "utcTime": "2026-05-17T16:00:00Z",
                    },
                },
            ],
        }
    ]
}


@pytest.mark.asyncio
@respx.mock
async def test_fotmob_provider_filters_only_live_matches():
    respx.get("https://www.fotmob.com/api/matches").mock(
        return_value=httpx.Response(200, json=FOTMOB_MATCHES_RESPONSE)
    )

    provider = FotmobProvider(HttpFetcher(backend="httpx"))
    headers = await provider.list_live_matches()
    await provider.close()

    assert len(headers) == 1
    h = headers[0]
    assert h.provider == "fotmob"
    assert h.home_team == "Arsenal"
    assert h.away_team == "Chelsea"
    assert h.home_score == 2
    assert h.away_score == 1
    assert h.minute == 67
    assert h.league == "Premier League"


@pytest.mark.asyncio
@respx.mock
async def test_fotmob_provider_surfaces_403():
    respx.get("https://www.fotmob.com/api/matches").mock(
        return_value=httpx.Response(403, text="blocked")
    )

    provider = FotmobProvider(HttpFetcher(backend="httpx"))
    with pytest.raises(ProviderError) as ei:
        await provider.list_live_matches()
    await provider.close()
    assert ei.value.status == 403


@pytest.mark.asyncio
@respx.mock
async def test_fotmob_provider_parses_minute_with_apostrophe():
    """Fotmob returns minute as ``"45'"`` / ``"45+1"`` — must not collapse to 0."""

    payload = {
        "leagues": [
            {
                "name": "EPL",
                "matches": [
                    {
                        "id": 99,
                        "home": {"name": "X", "score": 0},
                        "away": {"name": "Y", "score": 0},
                        "status": {
                            "started": True,
                            "finished": False,
                            "liveTime": {"short": "45'", "long": "45 + 1'"},
                            "utcTime": "2026-05-17T19:00:00Z",
                        },
                    }
                ],
            }
        ]
    }
    respx.get("https://www.fotmob.com/api/matches").mock(
        return_value=httpx.Response(200, json=payload)
    )

    provider = FotmobProvider(HttpFetcher(backend="httpx"))
    headers = await provider.list_live_matches()
    await provider.close()
    assert len(headers) == 1
    assert headers[0].minute == 45


# ---------------------------------------------------------------------------
# API-Football disabled-by-default
# ---------------------------------------------------------------------------


def test_api_football_disabled_without_key():
    from afp.live.providers.api_football import ApiFootballProvider

    p = ApiFootballProvider(api_key=None)
    assert p.enabled is False
    assert p.disabled_reason is not None
    assert "API_FOOTBALL_KEY" in p.disabled_reason
