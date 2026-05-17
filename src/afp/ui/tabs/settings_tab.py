"""Settings tab — view config + AI provider availability."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFormLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from afp.ui.api_client import BackendClient


class SettingsTab(QWidget):
    def __init__(self, client: BackendClient) -> None:
        super().__init__()
        self.client = client
        layout = QVBoxLayout(self)

        info = QLabel(
            "Settings are loaded from your <code>.env</code> file. "
            "Restart the desktop app after editing the .env."
        )
        info.setWordWrap(True)
        info.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(info)

        self.form = QFormLayout()
        layout.addLayout(self.form)

        self.refresh_btn = QPushButton("⟳ Reload from .env")
        self.refresh_btn.clicked.connect(self._refresh)
        layout.addWidget(self.refresh_btn)

        self._refresh()

    def _refresh(self) -> None:
        # Clear previous rows
        while self.form.rowCount() > 0:
            self.form.removeRow(0)
        try:
            data = self.client.settings()
            providers = self.client.ai_providers()
            health = self.client.check_telegram()
        except Exception as exc:
            self.form.addRow("Error:", QLabel(str(exc)))
            return

        cfg = data.get("config", {})
        for k, v in cfg.items():
            self.form.addRow(k, QLabel(str(v)))

        self.form.addRow(QLabel("<b>AI providers</b>"))
        for p in providers:
            self.form.addRow(
                p["name"], QLabel("✅ configured" if p["configured"] else "—")
            )

        self.form.addRow(QLabel("<b>Telegram</b>"))
        self.form.addRow(
            "bot configured", QLabel("✅" if health.get("configured") else "—")
        )
        self.form.addRow(
            "bot reachable", QLabel("✅" if health.get("ok") else "—")
        )
