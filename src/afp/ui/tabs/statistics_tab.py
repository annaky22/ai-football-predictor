"""Statistics tab — summary counts + per-strategy breakdown."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from afp.ui.api_client import BackendClient


class StatisticsTab(QWidget):
    def __init__(self, client: BackendClient) -> None:
        super().__init__()
        self.client = client

        layout = QVBoxLayout(self)
        self.refresh_btn = QPushButton("⟳ Refresh")
        self.refresh_btn.clicked.connect(self._refresh)
        layout.addWidget(self.refresh_btn)

        self.total_lbl = QLabel("—")
        self.posted_lbl = QLabel("—")
        self.winrate_lbl = QLabel("—")
        for lbl in (self.total_lbl, self.posted_lbl, self.winrate_lbl):
            lbl.setStyleSheet("font-size: 14px;")
            layout.addWidget(lbl)

        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Strategy", "Signals"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table)

        self._refresh()

    def _refresh(self) -> None:
        try:
            s = self.client.stats()
        except Exception as exc:
            self.total_lbl.setText(f"⚠ {exc}")
            return
        self.total_lbl.setText(f"Total signals: {s.get('total_signals', 0)}")
        self.posted_lbl.setText(f"Posted to Telegram: {s.get('posted_signals', 0)}")
        wr = s.get("winrate_pct")
        self.winrate_lbl.setText(
            "Winrate: not enough data" if wr is None else f"Winrate: {wr:.1f}%"
        )
        per = s.get("per_strategy") or {}
        self.table.setRowCount(len(per))
        for i, (k, v) in enumerate(per.items()):
            self.table.setItem(i, 0, QTableWidgetItem(k))
            self.table.setItem(i, 1, QTableWidgetItem(str(v)))
