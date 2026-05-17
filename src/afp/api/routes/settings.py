"""Read & update generic app settings (key/value)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from afp.config import get_settings, reload_settings
from afp.db import get_session
from afp.db.models import AppSetting

router = APIRouter(prefix="/settings", tags=["settings"])


class SettingIn(BaseModel):
    value: str | None


@router.get("")
def list_settings() -> dict[str, object]:
    s = get_settings()
    with get_session() as session:
        rows = session.execute(select(AppSetting)).scalars().all()
        overrides = {r.key: r.value for r in rows}
    return {
        "config": {
            "ai_provider": s.ai_provider,
            "backend_host": s.backend_host,
            "backend_port": s.backend_port,
            "live_poll_interval_sec": s.live_poll_interval_sec,
            "min_signal_confidence": s.min_signal_confidence,
            "gemini_configured": bool(s.gemini_api_key),
            "openai_configured": bool(s.openai_api_key),
            "deepseek_configured": bool(s.deepseek_api_key),
            "telegram_configured": bool(s.telegram_bot_token),
            "soccerdata_dir": s.soccerdata_dir,
        },
        "overrides": overrides,
    }


@router.put("/{key}")
def update_setting(key: str, payload: SettingIn) -> dict:
    if not key.replace("_", "").replace(".", "").isalnum():
        raise HTTPException(status_code=400, detail="invalid key")
    with get_session() as session:
        row = session.execute(
            select(AppSetting).where(AppSetting.key == key)
        ).scalar_one_or_none()
        if row is None:
            row = AppSetting(key=key, value=payload.value)
            session.add(row)
        else:
            row.value = payload.value
        return {"key": row.key, "value": row.value}


@router.post("/reload")
def reload_env() -> dict[str, str]:
    reload_settings()
    return {"status": "reloaded"}
