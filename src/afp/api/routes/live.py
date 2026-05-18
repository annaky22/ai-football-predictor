"""Live monitor control, last-snapshots endpoint and provider health."""

from __future__ import annotations

from fastapi import APIRouter

from afp.api.app import get_live_monitor

router = APIRouter(prefix="/live", tags=["live"])


@router.get("/status")
def status() -> dict[str, object]:
    mon = get_live_monitor()
    return {
        "running": mon.is_running(),
        "snapshots_in_memory": len(mon.latest_snapshots),
        "active_provider": mon.active_provider(),
    }


@router.post("/start")
async def start() -> dict[str, bool]:
    mon = get_live_monitor()
    await mon.start()
    return {"running": True}


@router.post("/stop")
async def stop() -> dict[str, bool]:
    mon = get_live_monitor()
    await mon.stop()
    return {"running": False}


@router.get("/snapshots")
def snapshots() -> list[dict]:
    mon = get_live_monitor()
    return [s.model_dump(mode="json") for s in mon.latest_snapshots]


@router.get("/providers")
def providers() -> dict[str, object]:
    """Per-provider health + which one is currently serving live data."""

    mon = get_live_monitor()
    health = [h.model_dump(mode="json") for h in mon.provider_health()]
    return {
        "active": mon.active_provider(),
        "providers": health,
    }
