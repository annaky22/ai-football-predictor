"""Telegram channel management."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from afp.db import get_session
from afp.db.models import TelegramChannel
from afp.telegram_bot.publisher import TelegramPublisher

router = APIRouter(prefix="/telegram", tags=["telegram"])


class ChannelIn(BaseModel):
    title: str
    chat_id: str
    enabled: bool = True
    strategy_filter: list[str] | None = None
    min_confidence: int = 0


class ChannelPatch(BaseModel):
    title: str | None = None
    enabled: bool | None = None
    strategy_filter: list[str] | None = None
    min_confidence: int | None = None


@router.get("/check")
async def check_bot() -> dict[str, bool]:
    publisher = TelegramPublisher()
    return {"configured": publisher.configured(), "ok": await publisher.check()}


@router.get("/channels")
def list_channels() -> list[dict]:
    with get_session() as session:
        return [
            {
                "id": c.id,
                "title": c.title,
                "chat_id": c.chat_id,
                "enabled": c.enabled,
                "strategy_filter": c.strategy_filter,
                "min_confidence": c.min_confidence,
            }
            for c in session.execute(select(TelegramChannel)).scalars().all()
        ]


@router.post("/channels")
def add_channel(payload: ChannelIn) -> dict:
    with get_session() as session:
        existing = session.execute(
            select(TelegramChannel).where(TelegramChannel.chat_id == payload.chat_id)
        ).scalar_one_or_none()
        if existing:
            raise HTTPException(status_code=409, detail="chat_id already registered")
        ch = TelegramChannel(
            title=payload.title,
            chat_id=payload.chat_id,
            enabled=payload.enabled,
            strategy_filter=payload.strategy_filter,
            min_confidence=payload.min_confidence,
        )
        session.add(ch)
        session.flush()
        return {"id": ch.id, "chat_id": ch.chat_id}


@router.patch("/channels/{channel_id}")
def update_channel(channel_id: int, payload: ChannelPatch) -> dict:
    with get_session() as session:
        ch = session.get(TelegramChannel, channel_id)
        if not ch:
            raise HTTPException(status_code=404, detail="channel not found")
        if payload.title is not None:
            ch.title = payload.title
        if payload.enabled is not None:
            ch.enabled = payload.enabled
        if payload.strategy_filter is not None:
            ch.strategy_filter = payload.strategy_filter
        if payload.min_confidence is not None:
            ch.min_confidence = payload.min_confidence
        return {"id": ch.id}


@router.delete("/channels/{channel_id}")
def delete_channel(channel_id: int) -> dict[str, bool]:
    with get_session() as session:
        ch = session.get(TelegramChannel, channel_id)
        if not ch:
            raise HTTPException(status_code=404, detail="channel not found")
        session.delete(ch)
        return {"deleted": True}


class TestPostIn(BaseModel):
    chat_id: str
    text: str = "📡 AFP test message"


@router.post("/test")
async def test_post(payload: TestPostIn) -> dict:
    publisher = TelegramPublisher()
    res = await publisher.send_message(payload.chat_id, payload.text)
    return {
        "success": res.success,
        "message_id": res.message_id,
        "error": res.error,
    }
