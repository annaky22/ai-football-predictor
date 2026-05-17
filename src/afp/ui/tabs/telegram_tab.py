"""Telegram tab — manage multiple channels."""

from __future__ import annotations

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
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from afp.ui.api_client import BackendClient


class TelegramTab(QWidget):
    HEADERS = ["ID", "Title", "Chat ID", "Min conf", "Enabled", "Actions"]

    def __init__(self, client: BackendClient) -> None:
        super().__init__()
        self.client = client

        layout = QVBoxLayout(self)

        # Add new channel
        form = QFormLayout()
        self.title_edit = QLineEdit()
        self.chat_id_edit = QLineEdit()
        self.min_conf_spin = QSpinBox()
        self.min_conf_spin.setRange(0, 100)
        self.min_conf_spin.setValue(0)
        form.addRow("Title:", self.title_edit)
        form.addRow("Chat ID (e.g. @channel or -1001234567890):", self.chat_id_edit)
        form.addRow("Channel min confidence:", self.min_conf_spin)
        layout.addLayout(form)

        btn_row = QHBoxLayout()
        self.add_btn = QPushButton("➕ Add channel")
        self.test_btn = QPushButton("📡 Test bot connection")
        self.refresh_btn = QPushButton("⟳ Refresh")
        btn_row.addWidget(self.add_btn)
        btn_row.addWidget(self.test_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(self.refresh_btn)
        layout.addLayout(btn_row)

        self.status = QLabel("")
        layout.addWidget(self.status)

        # Existing channels table
        self.table = QTableWidget(0, len(self.HEADERS))
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        layout.addWidget(self.table)

        self.add_btn.clicked.connect(self._add)
        self.test_btn.clicked.connect(self._test_bot)
        self.refresh_btn.clicked.connect(self._refresh)
        self._refresh()

    def _refresh(self) -> None:
        try:
            rows = self.client.telegram_channels()
        except Exception as exc:
            self.status.setText(f"⚠ {exc}")
            return
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            self.table.setItem(i, 0, QTableWidgetItem(str(r["id"])))
            self.table.setItem(i, 1, QTableWidgetItem(r["title"]))
            self.table.setItem(i, 2, QTableWidgetItem(r["chat_id"]))
            self.table.setItem(i, 3, QTableWidgetItem(str(r["min_confidence"])))
            en = QTableWidgetItem("✓" if r["enabled"] else "—")
            en.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(i, 4, en)

            container = QWidget()
            box = QHBoxLayout(container)
            box.setContentsMargins(0, 0, 0, 0)
            test_btn = QPushButton("Test")
            del_btn = QPushButton("Delete")
            test_btn.clicked.connect(lambda _, cid=r["chat_id"]: self._test_channel(cid))
            del_btn.clicked.connect(lambda _, i=r["id"]: self._delete(i))
            box.addWidget(test_btn)
            box.addWidget(del_btn)
            self.table.setCellWidget(i, 5, container)

    def _add(self) -> None:
        title = self.title_edit.text().strip()
        chat_id = self.chat_id_edit.text().strip()
        if not title or not chat_id:
            QMessageBox.warning(self, "Telegram", "Title and chat_id are required.")
            return
        try:
            self.client.add_telegram_channel(
                title=title,
                chat_id=chat_id,
                min_confidence=self.min_conf_spin.value(),
            )
            self.title_edit.clear()
            self.chat_id_edit.clear()
            self._refresh()
        except Exception as exc:
            QMessageBox.warning(self, "Telegram", f"Failed: {exc}")

    def _delete(self, channel_id: int) -> None:
        try:
            self.client.delete_telegram_channel(channel_id)
            self._refresh()
        except Exception as exc:
            QMessageBox.warning(self, "Telegram", f"Delete failed: {exc}")

    def _test_bot(self) -> None:
        try:
            data = self.client.check_telegram()
            ok = data.get("ok")
            self.status.setText("✅ Bot OK" if ok else "⚠ Bot not configured / unreachable")
        except Exception as exc:
            self.status.setText(f"⚠ {exc}")

    def _test_channel(self, chat_id: str) -> None:
        try:
            res = self.client.test_telegram(chat_id, "📡 AFP test ping")
            if res.get("success"):
                QMessageBox.information(self, "Telegram", "Sent ✅")
            else:
                QMessageBox.warning(self, "Telegram", f"Failed: {res.get('error')}")
        except Exception as exc:
            QMessageBox.warning(self, "Telegram", f"Failed: {exc}")
