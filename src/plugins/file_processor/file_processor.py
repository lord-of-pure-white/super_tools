"""文件处理接口 —— 拖入文件 → 选择处理脚本 → 自动执行

内置处理器:
- 批量重命名 (正则/序号/替换)
- 文本替换 (单文件/多文件)
- 格式转换 (图片压缩、文本编码转换)
- 可扩展自定义脚本
"""
import os, re, shutil, subprocess
from pathlib import Path
from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import Qt, Signal, QThread
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QListWidget, QListWidgetItem, QComboBox, QTextEdit,
    QLineEdit, QFileDialog, QMessageBox, QFrame, QSplitter,
    QGroupBox, QSpinBox, QCheckBox, QProgressBar,
)

from src.core.plugin_base import BasePlugin
from src.core.animations import fade_in
from src.config.theme import plugin_style


class ProcessWorker(QThread):
    """后台处理线程"""
    progress = Signal(int)
    finished = Signal(str)
    error = Signal(str)

    def __init__(self, files: list, processor, params: dict):
        super().__init__()
        self._files = files
        self._processor = processor
        self._params = params

    def run(self) -> None:
        total = len(self._files)
        try:
            for i, f in enumerate(self._files):
                self._processor(f, self._params)
                self.progress.emit(int((i + 1) / total * 100))
            self.finished.emit(f"处理完成: {total} 个文件")
        except Exception as e:
            self.error.emit(str(e))


class FileProcessorWidget(QWidget):
    """文件处理器主界面"""

    PROCESSORS = {
        "批量重命名 - 正则替换": {
            "desc": "用正则表达式替换文件名",
            "params": [("pattern", "匹配模式", "file"), ("replacement", "替换为", "doc")],
            "fn": lambda f, p: _rename_regex(f, p["pattern"], p["replacement"]),
        },
        "批量重命名 - 添加序号": {
            "desc": "添加序号前缀/后缀",
            "params": [("prefix", "前缀", ""), ("suffix", "后缀", ""), ("start_num", "起始序号", "1")],
            "fn": lambda f, p: _rename_numbered(f, p["prefix"], p["suffix"], int(p["start_num"])),
        },
        "批量重命名 - 替换文本": {
            "desc": "将文件名中的固定文本替换",
            "params": [("old", "查找文本", ""), ("new", "替换为", "")],
            "fn": lambda f, p: _rename_simple(f, p["old"], p["new"]),
        },
        "文本替换 - 文件内容": {
            "desc": "替换文件内容中的文本（支持正则）",
            "params": [("old", "查找文本", ""), ("new", "替换为", ""), ("use_regex", "使用正则", False)],
            "fn": lambda f, p: _text_replace(f, p["old"], p["new"], p.get("use_regex", False)),
        },
        "格式转换 - 编码转换": {
            "desc": "将文件从一种编码转换为另一种",
            "params": [("from_enc", "源编码", "gbk"), ("to_enc", "目标编码", "utf-8")],
            "fn": lambda f, p: _convert_encoding(f, p["from_enc"], p["to_enc"]),
        },
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self._files: list[str] = []
        self._worker: ProcessWorker | None = None
        self._counter = 0
        self._setup_ui()
        self.setAcceptDrops(True)

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)

        title = QLabel("🔧 文件处理器")
        title.setStyleSheet("color: #a0d0ff; font-size: 16px; font-weight: bold;")
        layout.addWidget(title)

        hint = QLabel("将文件或文件夹拖放到下方列表 · 选择处理器 · 点击执行")
        hint.setStyleSheet("color: #666; font-size: 11px;")
        layout.addWidget(hint)

        # 文件列表
        self._file_list = QListWidget()
        self._file_list.setMinimumHeight(120)
        self._file_list.setStyleSheet("""
            QListWidget { background: #1e1e22; color: #ddd; border: 2px dashed #3a3a3e; border-radius: 8px; font-size: 12px; }
            QListWidget::item { padding: 4px 8px; }
            QListWidget::item:selected { background: #3a5a7e; }
        """)
        layout.addWidget(self._file_list)

        # 文件操作按钮
        fl_btns = QHBoxLayout()
        for text, slot in [
            ("＋ 添加文件", self._add_files),
            ("📁 添加文件夹", self._add_folder),
            ("✕ 清空列表", self._clear_files),
        ]:
            btn = QPushButton(text)
            btn.setStyleSheet("""
                QPushButton { background: #3a3a3e; color: #ccc; border: none; border-radius: 4px; padding: 4px 10px; font-size: 11px; }
                QPushButton:hover { background: #4a6fbf; color: #fff; }
            """)
            btn.clicked.connect(slot)
            fl_btns.addWidget(btn)
        fl_btns.addStretch()
        layout.addLayout(fl_btns)

        # 处理器选择
        proc_layout = QHBoxLayout()
        proc_layout.addWidget(QLabel("处理器:"))
        self._proc_combo = QComboBox()
        self._proc_combo.setStyleSheet("""
            QComboBox { background: #2a2a2e; color: #ddd; border: 1px solid #555; border-radius: 4px; padding: 4px 8px; }
        """)
        self._proc_combo.addItems(list(self.PROCESSORS.keys()))
        self._proc_combo.currentTextChanged.connect(self._on_processor_changed)
        proc_layout.addWidget(self._proc_combo, 1)
        layout.addLayout(proc_layout)

        # 处理器描述
        self._desc_label = QLabel()
        self._desc_label.setStyleSheet("color: #888; font-size: 11px; padding: 0 0 4px 0;")
        layout.addWidget(self._desc_label)

        # 参数面板
        self._params_widget = QFrame()
        self._params_layout = QVBoxLayout(self._params_widget)
        self._params_layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._params_widget)

        # 执行
        exec_layout = QHBoxLayout()
        self._exec_btn = QPushButton("⚡ 执行处理")
        self._exec_btn.setStyleSheet("""
            QPushButton { background: #4caf50; color: #fff; border: none; border-radius: 6px; padding: 8px 20px; font-size: 13px; font-weight: bold; }
            QPushButton:hover { background: #5cbf60; }
            QPushButton:disabled { background: #444; color: #888; }
        """)
        self._exec_btn.clicked.connect(self._execute)
        exec_layout.addWidget(self._exec_btn)

        self._progress = QProgressBar()
        self._progress.setStyleSheet("""
            QProgressBar { border: 1px solid #555; border-radius: 4px; height: 20px; text-align: center; }
            QProgressBar::chunk { background: #4caf50; border-radius: 3px; }
        """)
        self._progress.hide()
        exec_layout.addWidget(self._progress, 1)
        layout.addLayout(exec_layout)

        self._on_processor_changed(self._proc_combo.currentText())

    def _on_processor_changed(self, name: str) -> None:
        """处理器变化时重建参数面板"""
        info = self.PROCESSORS.get(name, {})
        self._desc_label.setText(info.get("desc", ""))
        # 清空旧参数控件
        for i in reversed(range(self._params_layout.count())):
            w = self._params_layout.itemAt(i).widget()
            if w:
                w.deleteLater()
        # 创建新参数控件
        self._param_widgets = {}
        for key, label_text, default in info.get("params", []):
            row = QHBoxLayout()
            row.addWidget(QLabel(label_text + ":"))
            if isinstance(default, bool):
                chk = QCheckBox()
                chk.setChecked(default)
                row.addWidget(chk)
                self._param_widgets[key] = chk
            else:
                edit = QLineEdit(str(default))
                edit.setStyleSheet("background:#2a2a2e; color:#ddd; border:1px solid #555; border-radius:4px; padding:4px 8px;")
                row.addWidget(edit)
                self._param_widgets[key] = edit
            row.addStretch()
            self._params_layout.addLayout(row)

    def _add_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "选择要处理的文件")
        for f in files:
            if f not in self._files:
                self._files.append(f)
                self._file_list.addItem(Path(f).name)
        self._exec_btn.setEnabled(len(self._files) > 0)

    def _add_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择文件夹")
        if path:
            for root, dirs, files in os.walk(path):
                for f in files:
                    fp = os.path.join(root, f)
                    if fp not in self._files:
                        self._files.append(fp)
                        self._file_list.addItem(Path(fp).name)
        self._exec_btn.setEnabled(len(self._files) > 0)

    def _clear_files(self) -> None:
        self._files.clear()
        self._file_list.clear()
        self._exec_btn.setEnabled(False)

    def _execute(self) -> None:
        if not self._files:
            return
        proc_name = self._proc_combo.currentText()
        info = self.PROCESSORS.get(proc_name)
        if not info:
            return

        # 收集参数
        params = {}
        for key, w in self._param_widgets.items():
            if isinstance(w, QCheckBox):
                params[key] = w.isChecked()
            else:
                params[key] = w.text()

        # 重置计数器（用于序号重命名）
        if "start_num" in params:
            self._counter = int(params["start_num"])

        # 后台执行
        self._worker = ProcessWorker(
            self._files.copy(),
            lambda f, p: self._process_one(f, p, info["fn"]),
            params,
        )
        self._worker.progress.connect(self._progress.setValue)
        self._worker.finished.connect(self._on_finished)
        self._worker.error.connect(self._on_error)
        self._progress.setValue(0)
        self._progress.show()
        self._exec_btn.setEnabled(False)
        self._worker.start()

    def _process_one(self, filepath, params, fn):
        """处理单个文件（带计数）"""
        if "start_num" in params:
            params["start_num"] = str(self._counter)
        result = fn(filepath, params)
        if isinstance(params.get("start_num"), str):
            self._counter += 1
        return result

    def _on_finished(self, msg: str) -> None:
        self._progress.hide()
        self._exec_btn.setEnabled(True)
        QMessageBox.information(self, "处理完成", msg)

    def _on_error(self, msg: str) -> None:
        self._progress.hide()
        self._exec_btn.setEnabled(True)
        QMessageBox.warning(self, "处理错误", msg)

    # ---- 拖放 ----
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        for url in event.mimeData().urls():
            p = url.toLocalFile()
            if os.path.isfile(p) and p not in self._files:
                self._files.append(p)
                self._file_list.addItem(Path(p).name)
            elif os.path.isdir(p):
                for root, dirs, files in os.walk(p):
                    for f in files:
                        fp = os.path.join(root, f)
                        if fp not in self._files:
                            self._files.append(fp)
                            self._file_list.addItem(Path(fp).name)
        self._exec_btn.setEnabled(len(self._files) > 0)
        event.acceptProposedAction()


# ---- 处理器函数 ----

def _rename_regex(filepath: str, pattern: str, replacement: str) -> None:
    p = Path(filepath)
    new_name = re.sub(pattern, replacement, p.name)
    if new_name != p.name:
        new_path = p.parent / new_name
        if not new_path.exists():
            os.rename(filepath, new_path)

def _rename_numbered(filepath: str, prefix: str, suffix: str, start: int) -> None:
    p = Path(filepath)
    new_name = f"{prefix}{start}{suffix}{p.suffix}"
    new_path = p.parent / new_name
    if not new_path.exists() and new_name != p.name:
        os.rename(filepath, new_path)

def _rename_simple(filepath: str, old: str, new: str) -> None:
    p = Path(filepath)
    new_name = p.name.replace(old, new)
    if new_name != p.name:
        new_path = p.parent / new_name
        if not new_path.exists():
            os.rename(filepath, new_path)

def _text_replace(filepath: str, old: str, new: str, use_regex: bool) -> None:
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
    except UnicodeDecodeError:
        with open(filepath, "r", encoding="gbk") as f:
            content = f.read()
    if use_regex:
        new_content = re.sub(old, new, content)
    else:
        new_content = content.replace(old, new)
    if new_content != content:
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(new_content)

def _convert_encoding(filepath: str, from_enc: str, to_enc: str) -> None:
    with open(filepath, "r", encoding=from_enc) as f:
        content = f.read()
    with open(filepath, "w", encoding=to_enc) as f:
        f.write(content)


class FileProcessorPlugin(BasePlugin):
    name = "file_processor"
    display_name = "文件处理"
    icon = "🔧"

    def __init__(self, config: dict):
        super().__init__(config)
        self._window = None

    def activate(self) -> None:
        if self._window is None:
            self._window = FileProcessorWidget()
            self._window.setWindowTitle("文件处理器 - 万能工作台")
            self._window.resize(600, 550)
            self._window.setStyleSheet(plugin_style())
            self._widget = self._window
        self._window.show()
        self._window.raise_()
        self._window.activateWindow()
        fade_in(self._window, 200)
