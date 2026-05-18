"""Shared types for live providers."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ProviderStatus = Literal["ok", "degraded", "blocked", "disabled", "unknown"]


class LiveMatchHeader(BaseModel):
    """Lightweight 'this is a live match' record.

    Returned by :meth:`LiveProvider.list_live_matches`. Enough metadata for
    the manager to deduplicate across providers and trigger a full snapshot
    fetch on demand.
    """

    provider: str
    external_id: str
    home_team: str
    away_team: str
    league: str | None = None
    season: str | None = None
    minute: int | None = None
    home_score: int = 0
    away_score: int = 0
    kickoff_at: datetime | None = None
    raw_id: str | None = None  # provider-internal id if it differs from external_id

    @property
    def key(self) -> str:
        """A loose dedup key across providers: home/away/league normalized."""

        def _norm(s: str) -> str:
            return "".join(ch for ch in s.lower() if ch.isalnum())

        return f"{_norm(self.home_team)}--{_norm(self.away_team)}"


class ProviderHealth(BaseModel):
    """Rolling health stats per provider for the UI."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    name: str
    enabled: bool = True
    status: ProviderStatus = "unknown"
    consecutive_failures: int = 0
    total_requests: int = 0
    total_failures: int = 0
    last_status_code: int | None = None
    last_error: str | None = None
    last_ok_at: datetime | None = None
    last_attempt_at: datetime | None = None
    avg_latency_ms: float | None = None
    note: str | None = Field(
        default=None, description="Free-form note (e.g. 'API key missing')"
    )
