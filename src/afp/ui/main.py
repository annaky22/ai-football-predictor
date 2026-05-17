"""Entry point for the desktop application.

Boots the FastAPI backend in a background thread (so the UI talks HTTP to it),
then launches the PySide6 main window.
"""

from __future__ import annotations

import sys
import threading
import time

import httpx

from afp.config import get_settings
from afp.logger import get_logger, setup_logging

log = get_logger("ui.main")


def _wait_for_backend(base_url: str, timeout: float = 10.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = httpx.get(f"{base_url}/health", timeout=1.0)
            if r.status_code == 200:
                return True
        except Exception:
            time.sleep(0.2)
    return False


def _start_backend_thread() -> threading.Thread:
    import uvicorn

    from afp.api.app import create_app

    settings = get_settings()
    config = uvicorn.Config(
        app=create_app(),
        host=settings.backend_host,
        port=settings.backend_port,
        log_level=settings.log_level.lower(),
        access_log=False,
    )
    server = uvicorn.Server(config)

    thread = threading.Thread(target=server.run, name="afp-backend", daemon=True)
    thread.start()
    return thread


def main() -> int:
    setup_logging()
    log.info("Starting AI Football Predictor desktop app")

    _start_backend_thread()
    settings = get_settings()
    base_url = f"http://{settings.backend_host}:{settings.backend_port}"
    if not _wait_for_backend(base_url):
        log.error("Backend did not start in time at {}", base_url)
        return 1

    # Import Qt only after backend is up; this avoids spending startup time on
    # Qt setup when the backend fails.
    from PySide6.QtWidgets import QApplication

    from afp.ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("AI Football Predictor")
    app.setOrganizationName("AFP")

    window = MainWindow(base_url=base_url)
    window.resize(1280, 800)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
