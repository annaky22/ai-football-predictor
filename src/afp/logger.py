"""Loguru-based logger that emits to stderr and a rotating file."""

from __future__ import annotations

import sys

from loguru import logger

from afp.config import REPO_ROOT, get_settings

LOG_DIR = REPO_ROOT / "logs"
_configured = False


def setup_logging() -> None:
    """Configure loguru sinks. Idempotent."""

    global _configured
    if _configured:
        return

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    settings = get_settings()

    logger.remove()
    logger.add(
        sys.stderr,
        level=settings.log_level,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level:<8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
            "<level>{message}</level>"
        ),
    )
    logger.add(
        LOG_DIR / "afp.log",
        level=settings.log_level,
        rotation="20 MB",
        retention=5,
        compression="zip",
        enqueue=True,
    )
    _configured = True


def get_logger(name: str | None = None):
    """Return a logger bound to ``name``."""

    setup_logging()
    return logger.bind(component=name) if name else logger
