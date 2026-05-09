"""剪贴板增强 —— 历史记录、固定常用内容、搜索"""
import json
import time
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QClipboard
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QListWidget, QListWidgetItem, QLineEdit, QTextEdit,
    QMessageBox, QApplication,
)

from src.core.plugin_base import BasePlugin
from src.core.animations import fade_in
from src.config.theme import plugin_style
from src.config.settings import load_json, save_json

HISTORY_FILE = Path(__file__).parent.parent.parent.parent / "data" / "clipboard_history.json"


class ClipboardManagerWidget(QWidget):
    """剪贴板管理器"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._history: list[dict] = []       # [{text, time, pinned}]
        self._pinned: list[dict] = []        # 固定的条目
        self._monitoring = False
        self._last_text = ""

        self._load()
        self._setup_ui()
        self._refresh_lists()

        # 剪贴板监控
        self._clipboard = QApplication.clipboard()
        self._timer = QTimer(self)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self._check_clipboard)
        self._timer.start()
        self._monitoring = True

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)

        title = QLabel("📋 剪贴板增强")
        title.setStyleSheet("color: #a0d0ff; font-size: 16px; font-weight: bold;")
        layout.addWidget(title)

        # 搜索
        search_layout = QHBoxLayout()
        self._search_edit = QLineEdit()
        self._search_edit.setPlaceholderText("搜索剪贴板历史...")
        self._search_edit.setStyleSheet("background:#2a2a2e; color:#ddd; border:1px solid #555; border-radius:6px; padding:8px; font-size:13px;")
        self._search_edit.textChanged.connect(self._filter_history)
        search_layout.addWidget(self._search_edit)
        layout.addLayout(search_layout)

        # 工具栏
        tb = QHBoxLayout()
        for text, slot in [
            ("📌 固定选中", self._pin_selected),
            ("🗑 清除历史", self._clear_history),
            ("⏸ 暂停监控", self._toggle_monitor),
        ]:
            btn = QPushButton(text)
            btn.setStyleSheet("background:#3a3a3e; color:#ccc; border:none; border-radius:4px; padding:4px 10px; font-size:11px;")
            btn.clicked.connect(slot)
            tb.addWidget(btn)
        tb.addStretch()
        layout.addLayout(tb)

        # 固定区
        layout.addWidget(QLabel("📌 已固定:"))
        self._pinned_list = QListWidget()
        self._pinned_list.setMaximumHeight(100)
        self._pinned_list.setStyleSheet("""
            QListWidget { background: #2a2a2e; color: #ffa; border: 1px solid #444; border-radius: 6px; }
            QListWidget::item { padding: 6px 10px; }
            QListWidget::item:hover { background: #3a3a3e; }
        """)
        self._pinned_list.itemDoubleClicked.connect(self._use_pinned)
        layout.addWidget(self._pinned_list)

        # 历史区
        layout.addWidget(QLabel("🕐 历史记录:"))
        self._history_list = QListWidget()
        self._history_list.setStyleSheet("""
            QListWidget { background: #1e1e22; color: #ddd; border: 1px solid #3a3a3e; border-radius: 6px; }
            QListWidget::item { padding: 8px 12px; border-bottom: 1px solid #2a2a2e; }
            QListWidget::item:hover { background: #2a2a2e; }
            QListWidget::item:selected { background: #3a5a7e; }
        """)
        self._history_list.itemDoubleClicked.connect(self._use_history)
        layout.addWidget(self._history_list)

        # 预览
        self._preview = QTextEdit()
        self._preview.setReadOnly(True)
        self._preview.setMaximumHeight(80)
        self._preview.setStyleSheet("background:#111; color:#aaa; border:1px solid #555; border-radius:4px; padding:6px; font-family:Consolas; font-size:12px;")
        layout.addWidget(self._preview)

        self._history_list.itemClicked.connect(self._on_history_clicked)

    # ---- 数据管理 ----

    def _load(self) -> None:
        data = load_json(HISTORY_FILE, default={"history": [], "pinned": []})
        self._history = data.get("history", [])
        self._pinned = data.get("pinned", [])

    def _save(self) -> None:
        save_json(HISTORY_FILE, {"history": self._history, "pinned": self._pinned})

    def _check_clipboard(self) -> None:
        if not self._monitoring:
            return
        text = self._clipboard.text()
        if text and text != self._last_text and len(text) < 10000:
            self._last_text = text
            # 去重
            self._history = [h for h in self._history if h["text"] != text]
            self._history.insert(0, {"text": text, "time": time.strftime("%H:%M:%S"), "pinned": False})
            if len(self._history) > 100:
                self._history = self._history[:100]
            self._save()
            self._refresh_lists()

    def _refresh_lists(self) -> None:
        filter_text = self._search_edit.text().lower()
        self._pinned_list.clear()
        for p in self._pinned:
            if not filter_text or filter_text in p["text"].lower():
                preview = p["text"][:80].replace("\n", " ")
                self._pinned_list.addItem(f"{preview}")

        self._history_list.clear()
        for h in self._history:
            if h.get("pinned"):
                continue
            if filter_text and filter_text not in h["text"].lower():
                continue
            preview = h["text"][:80].replace("\n", " ")
            item = QListWidgetItem(f"{h['time']}  {preview}")
            item.setData(Qt.UserRole, h["text"])
            self._history_list.addItem(item)

    def _filter_history(self) -> None:
        self._refresh_lists()

    def _on_history_clicked(self, item: QListWidgetItem) -> None:
        text = item.data(Qt.UserRole)
        if text:
            self._preview.setPlainText(text[:500])

    def _use_history(self, item: QListWidgetItem) -> None:
        text = item.data(Qt.UserRole)
        if text:
            self._clipboard.setText(text)
            self._preview.setPlainText("[已复制到剪贴板] " + text[:100])

    def _use_pinned(self, item: QListWidgetItem) -> None:
        idx = self._pinned_list.currentRow()
        if 0 <= idx < len(self._pinned):
            self._clipboard.setText(self._pinned[idx]["text"])
            self._preview.setPlainText("[已复制到剪贴板] " + self._pinned[idx]["text"][:100])

    def _pin_selected(self) -> None:
        row = self._history_list.currentRow()
        if row < 0:
            return
        text = self._history_list.item(row).data(Qt.UserRole)
        # 从历史移到固定
        for h in self._history:
            if h["text"] == text and not h.get("pinned"):
                h["pinned"] = True
                self._pinned.insert(0, {"text": text, "time": h["time"]})
                break
        self._save()
        self._refresh_lists()

    def _clear_history(self) -> None:
        r = QMessageBox.question(self, "确认", "清除所有剪贴板历史？")
        if r == QMessageBox.Yes:
            self._history = [h for h in self._history if h.get("pinned")]
            self._save()
            self._refresh_lists()

    def _toggle_monitor(self) -> None:
        self._monitoring = not self._monitoring
        status = "已恢复" if self._monitoring else "已暂停"
        self._preview.setPlainText(f"[剪贴板监控{status}]")

    def closeEvent(self, event) -> None:
        self._timer.stop()
        event.accept()


class ClipboardPlugin(BasePlugin):
    name = "clipboard_manager"
    display_name = "剪贴板"
    icon = "📋"

    def __init__(self, config: dict):
        super().__init__(config)
        self._window = None

    def activate(self) -> None:
        if self._window is None:
            self._window = ClipboardManagerWidget()
            self._window.setWindowTitle("剪贴板增强 - 万能工作台")
            self._window.resize(500, 600)
            self._window.setStyleSheet(plugin_style())
            self._widget = self._window
        self._window.show()
        self._window.raise_()
        self._window.activateWindow()
        fade_in(self._window, 200)
