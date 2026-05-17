"""Main Qt window — hosts the seven tabs."""

from __future__ import annotations

import contextlib

from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QLabel,
    QMainWindow,
    QMessageBox,
    QStatusBar,
    QTabWidget,
)

from afp.ui.api_client import BackendClient
from afp.ui.tabs.live_tab import LiveTab
from afp.ui.tabs.prematch_tab import PreMatchTab
from afp.ui.tabs.settings_tab import SettingsTab
from afp.ui.tabs.signals_tab import SignalsTab
from afp.ui.tabs.statistics_tab import StatisticsTab
from afp.ui.tabs.strategies_tab import StrategiesTab
from afp.ui.tabs.telegram_tab import TelegramTab


class MainWindow(QMainWindow):
    def __init__(self, base_url: str) -> None:
        super().__init__()
        self.setWindowTitle("AI Football Predictor")
        self.client = BackendClient(base_url=base_url)

        self.tabs = QTabWidget(self)
        self.tabs.setMovable(False)
        self.tabs.setTabPosition(QTabWidget.TabPosition.North)

        self.live_tab = LiveTab(self.client)
        self.prematch_tab = PreMatchTab(self.client)
        self.strategies_tab = StrategiesTab(self.client)
        self.signals_tab = SignalsTab(self.client)
        self.telegram_tab = TelegramTab(self.client)
        self.statistics_tab = StatisticsTab(self.client)
        self.settings_tab = SettingsTab(self.client)

        self.tabs.addTab(self.live_tab, "Live")
        self.tabs.addTab(self.prematch_tab, "Pre-match")
        self.tabs.addTab(self.strategies_tab, "Strategies")
        self.tabs.addTab(self.signals_tab, "AI Signals")
        self.tabs.addTab(self.telegram_tab, "Telegram")
        self.tabs.addTab(self.statistics_tab, "Statistics")
        self.tabs.addTab(self.settings_tab, "Settings")

        self.setCentralWidget(self.tabs)

        # Status bar with backend state
        bar = QStatusBar()
        self.setStatusBar(bar)
        self._status_label = QLabel("Connecting to backend…")
        bar.addWidget(self._status_label)

        self._timer = QTimer(self)
        self._timer.setInterval(5000)
        self._timer.timeout.connect(self._refresh_status)
        self._timer.start()
        self._refresh_status()

        # Menus
        menu = self.menuBar()
        file_menu = menu.addMenu("&File")
        quit_action = QAction("Quit", self)
        quit_action.setShortcut("Ctrl+Q")
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        help_menu = menu.addMenu("&Help")
        about_action = QAction("About", self)
        about_action.triggered.connect(self._about)
        help_menu.addAction(about_action)

    # ------------------------------------------------------------------

    def _refresh_status(self) -> None:
        try:
            data = self.client.live_status()
            running = "🟢 LIVE running" if data.get("running") else "⚪ LIVE stopped"
            snaps = data.get("snapshots_in_memory", 0)
            self._status_label.setText(f"{running} · {snaps} live matches in memory")
        except Exception as exc:
            self._status_label.setText(f"⚠ Backend error: {exc}")

    def _about(self) -> None:
        QMessageBox.information(
            self,
            "About AFP",
            "AI Football Predictor v0.1.0\n\n"
            "Pre-match scanner • Live AI analyst • Telegram signals.\n"
            "Powered by soccerdata + Sofascore.",
        )

    def closeEvent(self, event) -> None:
        with contextlib.suppress(Exception):
            self.client.close()
        super().closeEvent(event)
