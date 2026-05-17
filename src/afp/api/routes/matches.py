"""Read-only access to matches stored in the DB."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from afp.db import get_session
from afp.db.models import Match

router = APIRouter(prefix="/matches", tags=["matches"])


@router.get("")
def list_matches(limit: int = 100, status: str | None = None) -> list[dict]:
    with get_session() as session:
        stmt = select(Match).order_by(Match.kickoff_at.desc().nullslast()).limit(limit)
        if status:
            stmt = select(Match).where(Match.status == status).limit(limit)
        rows = session.execute(stmt).scalars().all()
        return [
            {
                "id": r.id,
                "source": r.source,
                "external_id": r.external_id,
                "league": r.league,
                "season": r.season,
                "kickoff_at": r.kickoff_at.isoformat() if r.kickoff_at else None,
                "home_team": r.home_team,
                "away_team": r.away_team,
                "status": r.status,
                "home_score": r.home_score,
                "away_score": r.away_score,
            }
            for r in rows
        ]


@router.get("/{match_id}")
def get_match(match_id: int) -> dict:
    with get_session() as session:
        m = session.get(Match, match_id)
        if not m:
            raise HTTPException(status_code=404, detail="match not found")
        return {
            "id": m.id,
            "source": m.source,
            "external_id": m.external_id,
            "league": m.league,
            "season": m.season,
            "kickoff_at": m.kickoff_at.isoformat() if m.kickoff_at else None,
            "home_team": m.home_team,
            "away_team": m.away_team,
            "status": m.status,
            "home_score": m.home_score,
            "away_score": m.away_score,
            "raw": m.raw,
        }
