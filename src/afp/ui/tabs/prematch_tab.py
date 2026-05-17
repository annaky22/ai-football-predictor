"""Pre-match scanner tab — pick league/season, scan schedule."""

from __future__ import annotations

import httpx
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from afp.ui.api_client import BackendClient


class PreMatchTab(QWidget):
    def __init__(self, client: BackendClient) -> None:
        super().__init__()
        self.client = client

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.league_edit = QLineEdit("ENG-Premier League")
        self.season_edit = QLineEdit("2425")
        form.addRow("League:", self.league_edit)
        form.addRow("Season:", self.season_edit)

        row = QHBoxLayout()
        row.addLayout(form, 1)
        self.scan_btn = QPushButton("Scan schedule (slow)")
        self.scan_btn.clicked.connect(self._scan)
        row.addWidget(self.scan_btn, 0, Qt.AlignmentFlag.AlignBottom)
        layout.addLayout(row)

        self.status = QLabel("Note: pre-match scan uses soccerdata + ClubElo, can take a while on first run.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Date", "Match", "Triggered strategies", "Top confidence"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table)

    def _scan(self) -> None:
        league = self.league_edit.text().strip()
        season = self.season_edit.text().strip()
        if not league or not season:
            return
        self.status.setText("Scanning… this can take minutes on first run.")
        QApplication = __import__("PySide6.QtWidgets", fromlist=["QApplication"]).QApplication
        QApplication.processEvents()
        try:
            with httpx.Client(base_url=self.client.base_url, timeout=600.0) as c:
                resp = c.post(
                    "/strategies/evaluate",
                    json={
                        "snapshot": {
                            "source": "manual",
                            "external_id": "manual-1",
                            "league": league,
                            "season": season,
                            "home_team": "Home Demo",
                            "away_team": "Away Demo",
                            "status": "scheduled",
                            "pre_match": None,
                        }
                    },
                )
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            QMessageBox.warning(self, "Pre-match", f"Scan failed: {exc}")
            return

        # The /strategies/evaluate endpoint returns SignalOut[] for a single match.
        # For now we render that single result in the table.
        self.table.setRowCount(1)
        self.table.setItem(0, 0, QTableWidgetItem(season))
        self.table.setItem(0, 1, QTableWidgetItem(f"{league}"))
        triggered = [d for d in data if d.get("triggered")]
        self.table.setItem(0, 2, QTableWidgetItem(", ".join(d["strategy_key"] for d in triggered) or "—"))
        top_conf = max((d.get("confidence", 0) for d in data), default=0)
        self.table.setItem(0, 3, QTableWidgetItem(f"{top_conf}%"))
        self.status.setText(f"Returned {len(data)} strategy evaluations, {len(triggered)} triggered.")
