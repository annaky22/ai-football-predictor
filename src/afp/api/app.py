"""FastAPI application factory and ``uvicorn`` runner."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from afp.config import get_settings
from afp.db import init_db
from afp.logger import get_logger, setup_logging
from afp.services.live_monitor import LiveMonitor

log = get_logger("api")

_live_monitor: LiveMonitor | None = None


def get_live_monitor() -> LiveMonitor:
    global _live_monitor
    if _live_monitor is None:
        _live_monitor = LiveMonitor()
    return _live_monitor


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    setup_logging()
    init_db()
    _seed_strategies()
    log.info("AFP backend ready on http://{}:{}", get_settings().backend_host, get_settings().backend_port)
    try:
        yield
    finally:
        monitor = get_live_monitor()
        # Full shutdown: stops the polling loop AND releases provider HTTP
        # clients. The plain ``/live/stop`` endpoint only stops the loop so
        # the monitor can be restarted later.
        await monitor.shutdown()


def _seed_strategies() -> None:
    """Insert any missing strategy rows so the UI has them on first run."""

    from sqlalchemy import select

    from afp.db import get_session
    from afp.db.models import Strategy
    from afp.strategies import ALL_STRATEGIES

    with get_session() as session:
        existing = {
            r.key for r in session.execute(select(Strategy)).scalars().all()
        }
        for meta in ALL_STRATEGIES:
            if meta.key in existing:
                continue
            session.add(
                Strategy(
                    key=meta.key,
                    name=meta.name,
                    description=meta.description,
                    enabled=True,
                    min_confidence=meta.default_min_confidence,
                )
            )


def create_app() -> FastAPI:
    app = FastAPI(
        title="AI Football Predictor",
        version="0.1.0",
        description="Backend API for the AFP desktop app.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
        allow_credentials=False,
    )

    # Register routers
    from afp.api.routes import (
        ai as ai_routes,
    )
    from afp.api.routes import (
        live as live_routes,
    )
    from afp.api.routes import (
        matches as match_routes,
    )
    from afp.api.routes import (
        settings as settings_routes,
    )
    from afp.api.routes import (
        signals as signal_routes,
    )
    from afp.api.routes import (
        statistics as stat_routes,
    )
    from afp.api.routes import (
        strategies as strat_routes,
    )
    from afp.api.routes import (
        telegram as tg_routes,
    )

    app.include_router(match_routes.router)
    app.include_router(live_routes.router)
    app.include_router(strat_routes.router)
    app.include_router(signal_routes.router)
    app.include_router(tg_routes.router)
    app.include_router(ai_routes.router)
    app.include_router(settings_routes.router)
    app.include_router(stat_routes.router)

    @app.get("/health", tags=["meta"])
    def health() -> dict[str, str]:
        return {"status": "ok", "version": "0.1.0"}

    return app


def run() -> None:
    """Entry point for ``afp-backend`` console script."""

    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "afp.api.app:create_app",
        host=settings.backend_host,
        port=settings.backend_port,
        factory=True,
        log_level=settings.log_level.lower(),
        reload=False,
    )


# Convenience module-level app for ``uvicorn afp.api.app:app``
app = create_app()
