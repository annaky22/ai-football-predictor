"""Signals tab — list of generated AI signals."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from afp.ui.api_client import BackendClient


class SignalsTab(QWidget):
    HEADERS = [
        "When",
        "Match",
        "League",
        "Strategy",
        "Market",
        "Pick",
        "Conf%",
        "Risk",
        "Posted",
        "Result",
    ]

    def __init__(self, client: BackendClient) -> None:
        super().__init__()
        self.client = client
        layout = QVBoxLayout(self)
        self.refresh_btn = QPushButton("⟳ Refresh")
        self.refresh_btn.clicked.connect(self._refresh)
        layout.addWidget(self.refresh_btn)

        self.table = QTableWidget(0, len(self.HEADERS))
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        layout.addWidget(self.table)

        self._timer = QTimer(self)
        self._timer.setInterval(15000)
        self._timer.timeout.connect(self._refresh)
        self._timer.start()
        self._refresh()

    def _refresh(self) -> None:
        try:
            rows = self.client.list_signals(limit=200)
        except Exception:
            return
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            values = [
                r.get("created_at", ""),
                r.get("match") or "",
                r.get("league") or "",
                r.get("strategy_key", ""),
                r.get("market", ""),
                r.get("pick", ""),
                str(r.get("confidence", "")),
                r.get("risk", ""),
                "✓" if r.get("posted") else "—",
                r.get("result") or "—",
            ]
            for col, v in enumerate(values):
                item = QTableWidgetItem(v)
                if col >= 6:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(i, col, item)
