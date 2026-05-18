"""Live dashboard — current live matches + start/stop monitor controls."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from afp.ui.api_client import BackendClient


class LiveTab(QWidget):
    HEADERS = [
        "Match",
        "League",
        "Min",
        "Score",
        "xG",
        "Shots",
        "Corners",
        "Cards (Y/R)",
        "Pressure",
        "Momentum",
    ]

    _STATUS_DOT = {
        "ok": "🟢",
        "degraded": "🟡",
        "blocked": "🔴",
        "disabled": "⚫",
        "unknown": "⚪",
    }

    def __init__(self, client: BackendClient) -> None:
        super().__init__()
        self.client = client

        layout = QVBoxLayout(self)

        # Controls
        controls = QHBoxLayout()
        self.start_btn = QPushButton("▶ Start LIVE monitor")
        self.stop_btn = QPushButton("⏹ Stop")
        self.refresh_btn = QPushButton("⟳ Refresh now")
        self.status_label = QLabel("status: —")
        controls.addWidget(self.start_btn)
        controls.addWidget(self.stop_btn)
        controls.addWidget(self.refresh_btn)
        controls.addStretch(1)
        controls.addWidget(self.status_label)
        layout.addLayout(controls)

        # Provider health bar — one line per configured provider.
        self.providers_label = QLabel("providers: —")
        self.providers_label.setWordWrap(True)
        self.providers_label.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(self.providers_label)

        # Table
        self.table = QTableWidget(0, len(self.HEADERS))
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(self.table)

        # Wiring
        self.start_btn.clicked.connect(self._start)
        self.stop_btn.clicked.connect(self._stop)
        self.refresh_btn.clicked.connect(self._refresh)

        self._timer = QTimer(self)
        self._timer.setInterval(10000)
        self._timer.timeout.connect(self._refresh)
        self._timer.start()
        self._refresh()

    # ------------------------------------------------------------------

    def _start(self) -> None:
        try:
            self.client.live_start()
            self._refresh()
        except Exception as exc:
            QMessageBox.warning(self, "Live", f"Failed to start: {exc}")

    def _stop(self) -> None:
        try:
            self.client.live_stop()
            self._refresh()
        except Exception as exc:
            QMessageBox.warning(self, "Live", f"Failed to stop: {exc}")

    def _refresh(self) -> None:
        try:
            status = self.client.live_status()
            running = status.get("running")
            active = status.get("active_provider") or "—"
            self.status_label.setText(
                f"status: {'🟢 running' if running else '⚪ stopped'} "
                f"· {status.get('snapshots_in_memory', 0)} matches "
                f"· source: {active}"
            )
            self.start_btn.setEnabled(not running)
            self.stop_btn.setEnabled(bool(running))

            try:
                providers_payload = self.client.live_providers()
                self._render_providers(providers_payload)
            except Exception as exc:
                self.providers_label.setText(f"providers: ⚠ {exc}")

            snapshots = self.client.live_snapshots()
        except Exception as exc:
            self.status_label.setText(f"⚠ {exc}")
            return

        self.table.setRowCount(len(snapshots))
        for row, s in enumerate(snapshots):
            live = s.get("live") or {}
            cards = f"{live.get('home_yellow', 0)+live.get('away_yellow', 0)}Y "
            cards += f"{live.get('home_red', 0)+live.get('away_red', 0)}R"
            vals = [
                f"{s.get('home_team', '')} — {s.get('away_team', '')}",
                s.get("league") or "",
                str(live.get("minute", "")),
                f"{live.get('home_score', 0)}-{live.get('away_score', 0)}",
                f"{live.get('home_xg', 0):.2f}-{live.get('away_xg', 0):.2f}",
                f"{live.get('home_shots', 0)}-{live.get('away_shots', 0)}",
                f"{live.get('home_corners', 0)}-{live.get('away_corners', 0)}",
                cards,
                f"{live.get('pressure_index', 0):.0f}",
                f"{live.get('momentum', 0):+.0f}",
            ]
            for col, value in enumerate(vals):
                item = QTableWidgetItem(value)
                if col >= 2:
                    item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, col, item)

    def _render_providers(self, payload: dict) -> None:
        providers = payload.get("providers") or []
        if not providers:
            self.providers_label.setText("providers: —")
            return
        chunks: list[str] = []
        for p in providers:
            dot = self._STATUS_DOT.get(p.get("status") or "unknown", "⚪")
            name = p.get("name") or "?"
            status = p.get("status") or "unknown"
            code = p.get("last_status_code")
            err = p.get("last_error")
            extras: list[str] = []
            if code is not None:
                extras.append(f"HTTP {code}")
            if status == "blocked" and err:
                extras.append(err[:40])
            elif status == "disabled":
                note = p.get("note") or "disabled"
                extras.append(note[:40])
            tail = f" ({'; '.join(extras)})" if extras else ""
            chunks.append(f"{dot} <b>{name}</b>: {status}{tail}")
        self.providers_label.setText("providers: " + " &nbsp;|&nbsp; ".join(chunks))
