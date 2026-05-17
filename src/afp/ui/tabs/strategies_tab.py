"""Strategies tab — enable/disable + tune min_confidence per strategy."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QHeaderView,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from afp.ui.api_client import BackendClient


class StrategiesTab(QWidget):
    HEADERS = ["Key", "Name", "Description", "Enabled", "Min confidence"]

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

        self._refresh()

    def _refresh(self) -> None:
        try:
            rows = self.client.list_strategies()
        except Exception as exc:
            QMessageBox.warning(self, "Strategies", f"Failed to load: {exc}")
            return
        self.table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            self.table.setItem(i, 0, QTableWidgetItem(row["key"]))
            self.table.setItem(i, 1, QTableWidgetItem(row["name"]))
            desc_item = QTableWidgetItem(row.get("description") or "")
            desc_item.setToolTip(row.get("description") or "")
            self.table.setItem(i, 2, desc_item)

            cb = QCheckBox()
            cb.setChecked(bool(row.get("enabled", True)))
            cb.toggled.connect(
                lambda checked, k=row["key"]: self._on_toggle(k, checked)
            )
            self.table.setCellWidget(i, 3, cb)

            sp = QSpinBox()
            sp.setRange(0, 100)
            sp.setValue(int(row.get("min_confidence") or row.get("default_min_confidence") or 60))
            sp.editingFinished.connect(
                lambda k=row["key"], s=sp: self._on_conf(k, s.value())
            )
            self.table.setCellWidget(i, 4, sp)

    def _on_toggle(self, key: str, checked: bool) -> None:
        try:
            self.client.update_strategy(key, enabled=checked)
        except Exception as exc:
            QMessageBox.warning(self, "Strategies", f"Toggle failed: {exc}")

    def _on_conf(self, key: str, value: int) -> None:
        try:
            self.client.update_strategy(key, min_confidence=value)
        except Exception as exc:
            QMessageBox.warning(self, "Strategies", f"Update failed: {exc}")
