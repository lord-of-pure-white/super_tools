"""文件编码工具 —— 自动识别编码、转换编码、批量转换"""
import os
import chardet
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QThread
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QListWidget, QListWidgetItem, QComboBox, QFileDialog,
    QMessageBox, QFrame, QTextEdit, QProgressBar,
)

from src.core.plugin_base import BasePlugin
from src.core.animations import fade_in
from src.config.theme import plugin_style


ENCODINGS = ["utf-8", "utf-16", "utf-16-le", "utf-16-be", "gbk", "gb2312", "big5",
             "shift_jis", "euc-kr", "latin-1", "cp1252", "ascii"]


class DetectWorker(QThread):
    result = Signal(int, str, str)  # index, encoding, preview
    finished = Signal()

    def __init__(self, filepath: str, index: int):
        super().__init__()
        self._path = filepath
        self._index = index

    def run(self) -> None:
        try:
            with open(self._path, "rb") as f:
                raw = f.read(100000)
            result = chardet.detect(raw)
            enc = result.get("encoding", "unknown")
            conf = result.get("confidence", 0)
            try:
                preview = raw[:500].decode(enc, errors="replace")
            except Exception:
                preview = raw[:500].decode("latin-1", errors="replace")
            self.result.emit(self._index, f"{enc} ({conf:.0%})", preview)
        except Exception as e:
            self.result.emit(self._index, f"error: {e}", "")
        self.finished.emit()


class EncodingToolWidget(QWidget):
    """编码工具主界面"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._files: list[str] = []
        self._setup_ui()
        self.setAcceptDrops(True)

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)

        title = QLabel("📄 文件编码工具")
        title.setStyleSheet("color: #a0d0ff; font-size: 16px; font-weight: bold;")
        layout.addWidget(title)

        hint = QLabel("拖放文件到列表自动检测编码 · 选择目标编码批量转换")
        hint.setStyleSheet("color: #666; font-size: 11px;")
        layout.addWidget(hint)

        # 工具栏
        tb = QHBoxLayout()
        for text, slot in [("＋ 添加文件", self._add_files), ("📁 添加文件夹", self._add_folder), ("🗑 清空", self._clear)]:
            btn = QPushButton(text)
            btn.setStyleSheet("background:#3a3a3e; color:#ccc; border:none; border-radius:4px; padding:4px 10px; font-size:11px;")
            btn.clicked.connect(slot)
            tb.addWidget(btn)
        tb.addStretch()
        layout.addLayout(tb)

        # 文件列表
        self._list = QListWidget()
        self._list.setStyleSheet("""
            QListWidget { background: #1e1e22; color: #ddd; border: 2px dashed #3a3a3e; border-radius: 8px; font-size: 12px; }
            QListWidget::item { padding: 6px 10px; border-bottom: 1px solid #333; }
        """)
        layout.addWidget(self._list)

        # 预览区
        layout.addWidget(QLabel("预览（选中文件的前500字符）:"))
        self._preview = QTextEdit()
        self._preview.setReadOnly(True)
        self._preview.setMaximumHeight(150)
        self._preview.setStyleSheet("background: #111; color: #aaa; border: 1px solid #555; border-radius: 4px; padding: 6px; font-family: Consolas; font-size: 12px;")
        layout.addWidget(self._preview)

        self._list.itemClicked.connect(self._on_item_clicked)

        # 转换操作栏
        conv_layout = QHBoxLayout()
        conv_layout.addWidget(QLabel("转换为:"))
        self._enc_combo = QComboBox()
        self._enc_combo.addItems(ENCODINGS)
        self._enc_combo.setCurrentText("utf-8")
        self._enc_combo.setStyleSheet("background:#2a2a2e; color:#ddd; border:1px solid #555; border-radius:4px; padding:4px 8px;")
        conv_layout.addWidget(self._enc_combo)

        self._convert_btn = QPushButton("⚡ 批量转换")
        self._convert_btn.setStyleSheet("background:#4caf50; color:#fff; border:none; border-radius:6px; padding:8px 16px; font-weight:bold;")
        self._convert_btn.clicked.connect(self._convert_all)
        conv_layout.addWidget(self._convert_btn)

        self._progress = QProgressBar()
        self._progress.hide()
        self._progress.setStyleSheet("QProgressBar { border:1px solid #555; border-radius:4px; } QProgressBar::chunk { background:#4caf50; }")
        conv_layout.addWidget(self._progress, 1)
        layout.addLayout(conv_layout)

    def _add_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "选择文件")
        for f in files:
            if f not in self._files:
                self._files.append(f)
                self._list.addItem(Path(f).name)
                self._detect_encoding(len(self._files) - 1, f)

    def _add_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择文件夹")
        if path:
            for root, dirs, files in os.walk(path):
                for f in files:
                    fp = os.path.join(root, f)
                    if fp not in self._files:
                        self._files.append(fp)
                        self._list.addItem(Path(fp).name)
                        self._detect_encoding(len(self._files) - 1, fp)

    def _detect_encoding(self, index: int, filepath: str) -> None:
        worker = DetectWorker(filepath, index)
        worker.result.connect(self._on_detect_result)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _on_detect_result(self, index: int, encoding: str, preview: str) -> None:
        if index < self._list.count():
            item = self._list.item(index)
            name = item.text()
            item.setText(f"{name}  [{encoding}]")
            item.setData(Qt.UserRole, {"path": self._files[index], "encoding": encoding, "preview": preview})

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        data = item.data(Qt.UserRole)
        if data:
            self._preview.setPlainText(data.get("preview", ""))

    def _clear(self) -> None:
        self._files.clear()
        self._list.clear()
        self._preview.clear()

    def _convert_all(self) -> None:
        target_enc = self._enc_combo.currentText()
        if not self._files:
            return
        self._progress.setMaximum(len(self._files))
        self._progress.setValue(0)
        self._progress.show()
        success = 0
        for i, fp in enumerate(self._files):
            try:
                # Detect source encoding
                with open(fp, "rb") as f:
                    raw = f.read()
                detected = chardet.detect(raw)
                src_enc = detected.get("encoding", "utf-8")
                content = raw.decode(src_enc, errors="replace")
                with open(fp, "w", encoding=target_enc) as f:
                    f.write(content)
                success += 1
            except Exception as e:
                pass
            self._progress.setValue(i + 1)
        self._progress.hide()
        QMessageBox.information(self, "转换完成", f"成功转换 {success}/{len(self._files)} 个文件")

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        for url in event.mimeData().urls():
            p = url.toLocalFile()
            if os.path.isfile(p) and p not in self._files:
                self._files.append(p)
                self._list.addItem(Path(p).name)
                self._detect_encoding(len(self._files) - 1, p)
        event.acceptProposedAction()


class FileEncodingPlugin(BasePlugin):
    name = "file_encoding"
    display_name = "文件编码"
    icon = "📄"

    def __init__(self, config: dict):
        super().__init__(config)
        self._window = None

    def activate(self) -> None:
        if self._window is None:
            self._window = EncodingToolWidget()
            self._window.setWindowTitle("文件编码工具 - 万能工作台")
            self._window.resize(650, 500)
            self._window.setStyleSheet(plugin_style())
            self._widget = self._window
        self._window.show()
        self._window.raise_()
        self._window.activateWindow()
        fade_in(self._window, 200)
