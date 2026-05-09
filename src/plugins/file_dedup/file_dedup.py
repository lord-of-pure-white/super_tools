"""文件去重 —— 哈希比对查找重复文件"""
import os
import hashlib
from pathlib import Path
from collections import defaultdict

from PySide6.QtCore import Qt, Signal, QThread
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QListWidget, QListWidgetItem, QFileDialog, QMessageBox,
    QProgressBar, QTreeWidget, QTreeWidgetItem, QCheckBox,
)

from src.core.plugin_base import BasePlugin
from src.core.animations import fade_in
from src.config.theme import plugin_style


def hash_file(filepath: str, block_size: int = 65536) -> str:
    """计算文件 SHA256"""
    sha = hashlib.sha256()
    with open(filepath, "rb") as f:
        for block in iter(lambda: f.read(block_size), b""):
            sha.update(block)
    return sha.hexdigest()


class ScanWorker(QThread):
    progress = Signal(int, str)  # percentage, current file
    finished = Signal(dict)       # {hash: [paths]}
    error = Signal(str)

    def __init__(self, directories: list[str], min_size: int = 0):
        super().__init__()
        self._dirs = directories
        self._min_size = min_size
        self._cancelled = False

    def run(self) -> None:
        result = defaultdict(list)
        size_map = defaultdict(list)

        # First pass: group by size
        files = []
        for d in self._dirs:
            for root, dirs, filenames in os.walk(d):
                for name in filenames:
                    fp = os.path.join(root, name)
                    try:
                        size = os.path.getsize(fp)
                        if size >= self._min_size:
                            files.append((size, fp))
                    except OSError:
                        pass

        total = len(files)
        # Group by size
        for size, fp in files:
            size_map[size].append(fp)

        # Second pass: hash same-size files
        potential_dupes = {k: v for k, v in size_map.items() if len(v) > 1}
        processed = 0
        total_hashes = sum(len(v) for v in potential_dupes.values())

        for size, paths in potential_dupes.items():
            for fp in paths:
                if self._cancelled:
                    return
                try:
                    h = hash_file(fp)
                    result[h].append(fp)
                except Exception:
                    pass
                processed += 1
                self.progress.emit(int(processed / total_hashes * 100), fp)

        # Filter out unique files
        dupes = {h: paths for h, paths in result.items() if len(paths) > 1}
        self.finished.emit(dupes)

    def cancel(self) -> None:
        self._cancelled = True


class FileDedupWidget(QWidget):
    """文件去重界面"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._dupes: dict = {}
        self._worker: ScanWorker | None = None
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)

        title = QLabel("🔍 文件去重")
        title.setStyleSheet("color: #a0d0ff; font-size: 16px; font-weight: bold;")
        layout.addWidget(title)

        # 选择目录
        dir_layout = QHBoxLayout()
        self._dir_label = QLabel("未选择目录")
        self._dir_label.setStyleSheet("color: #888; background:#2a2a2e; padding:6px; border-radius:4px;")
        dir_layout.addWidget(self._dir_label, 1)
        browse_btn = QPushButton("📁 选择目录")
        browse_btn.setStyleSheet("background:#3a6fbf; color:#fff; border:none; border-radius:4px; padding:6px 14px;")
        browse_btn.clicked.connect(self._browse)
        dir_layout.addWidget(browse_btn)
        layout.addLayout(dir_layout)

        # 选项
        opt_layout = QHBoxLayout()
        self._min_size_check = QCheckBox("忽略小于")
        self._min_size_check.setStyleSheet("color:#aaa;")
        opt_layout.addWidget(self._min_size_check)
        from PySide6.QtWidgets import QSpinBox
        self._min_size_spin = QSpinBox()
        self._min_size_spin.setRange(0, 1000000)
        self._min_size_spin.setValue(1024)
        self._min_size_spin.setSuffix(" bytes")
        self._min_size_spin.setStyleSheet("background:#2a2a2e; color:#ddd; border:1px solid #555; border-radius:4px; padding:2px 6px;")
        opt_layout.addWidget(self._min_size_spin)
        opt_layout.addStretch()
        layout.addLayout(opt_layout)

        # 扫描按钮
        scan_btn = QPushButton("🔍 开始扫描")
        scan_btn.setStyleSheet("background:#4caf50; color:#fff; border:none; border-radius:6px; padding:8px 20px; font-weight:bold; font-size:13px;")
        scan_btn.clicked.connect(self._scan)
        layout.addWidget(scan_btn)

        # 进度
        self._progress = QProgressBar()
        self._progress.hide()
        self._progress.setStyleSheet("QProgressBar { border:1px solid #555; border-radius:4px; } QProgressBar::chunk { background:#4caf50; }")
        layout.addWidget(self._progress)

        # 结果树
        layout.addWidget(QLabel("重复文件组（每组第一个为原始文件）:"))
        self._tree = QTreeWidget()
        self._tree.setHeaderLabels(["文件路径", "大小"])
        self._tree.setStyleSheet("""
            QTreeWidget { background: #1e1e22; color: #ddd; border: 1px solid #3a3a3e; border-radius: 6px; font-size: 12px; }
            QTreeWidget::item { padding: 4px; }
            QTreeWidget::item:selected { background: #3a5a7e; }
            QHeaderView::section { background: #2a2a2e; color: #aaa; border: none; padding: 4px; }
        """)
        layout.addWidget(self._tree)

        # 操作按钮
        btn_layout = QHBoxLayout()
        self._delete_btn = QPushButton("🗑 删除选中的重复文件")
        self._delete_btn.setStyleSheet("background:#c44; color:#fff; border:none; border-radius:6px; padding:8px 16px; font-weight:bold;")
        self._delete_btn.clicked.connect(self._delete_selected)
        self._delete_btn.setEnabled(False)
        btn_layout.addWidget(self._delete_btn)

        export_btn = QPushButton("📊 导出结果")
        export_btn.setStyleSheet("background:#3a3a3e; color:#ccc; border:none; border-radius:4px; padding:8px 16px;")
        export_btn.clicked.connect(self._export)
        btn_layout.addWidget(export_btn)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)

    def _browse(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择要扫描的目录")
        if path:
            self._dir_label.setText(path)

    def _scan(self) -> None:
        target = self._dir_label.text()
        if not target or target == "未选择目录":
            QMessageBox.information(self, "提示", "请先选择要扫描的目录")
            return

        min_size = self._min_size_spin.value() if self._min_size_check.isChecked() else 0
        self._progress.setValue(0)
        self._progress.show()
        self._tree.clear()

        self._worker = ScanWorker([target], min_size)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_finished)
        self._worker.error.connect(lambda e: QMessageBox.warning(self, "错误", e))
        self._worker.start()

    def _on_progress(self, pct: int, current: str) -> None:
        self._progress.setValue(pct)

    def _on_finished(self, dupes: dict) -> None:
        self._progress.hide()
        self._dupes = dupes
        self._tree.clear()
        total = 0
        for h, paths in dupes.items():
            group = QTreeWidgetItem(self._tree)
            size = os.path.getsize(paths[0]) if os.path.exists(paths[0]) else 0
            size_str = f"{size / 1024:.1f} KB" if size < 1024 * 1024 else f"{size / 1024 / 1024:.1f} MB"
            group.setText(0, f"重复组 ({len(paths)} 个文件, 每组浪费 {size_str})")
            group.setText(1, "")
            for i, p in enumerate(paths):
                child = QTreeWidgetItem(group)
                child.setText(0, p)
                child.setText(1, f"{os.path.getsize(p) / 1024:.1f} KB" if os.path.exists(p) else "N/A")
                if i == 0:
                    child.setForeground(0, Qt.gray)  # 原始文件灰色
                child.setCheckState(0, Qt.Checked if i > 0 else Qt.Unchecked)
            total += len(paths) - 1
        self._tree.expandAll()
        self._delete_btn.setEnabled(total > 0)
        QMessageBox.information(self, "扫描完成",
            f"发现 {len(dupes)} 组重复文件，共 {total} 个可清理文件")

    def _delete_selected(self) -> None:
        to_delete = []
        for i in range(self._tree.topLevelItemCount()):
            group = self._tree.topLevelItem(i)
            for j in range(group.childCount()):
                child = group.child(j)
                if child.checkState(0) == Qt.Checked:
                    to_delete.append(child.text(0))
        if not to_delete:
            return
        r = QMessageBox.question(self, "确认删除", f"确定要删除 {len(to_delete)} 个文件吗？此操作不可恢复！")
        if r != QMessageBox.Yes:
            return
        deleted = 0
        for fp in to_delete:
            try:
                os.remove(fp)
                deleted += 1
            except Exception:
                pass
        QMessageBox.information(self, "完成", f"已删除 {deleted} 个文件")
        self._scan()

    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "导出结果", "duplicates.txt", "Text (*.txt)")
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            for h, paths in self._dupes.items():
                f.write(f"\n--- 重复组 ({len(paths)} 个文件) ---\n")
                for p in paths:
                    f.write(f"  {p}\n")
        QMessageBox.information(self, "导出完成", f"结果已保存到 {path}")


class FileDedupPlugin(BasePlugin):
    name = "file_dedup"
    display_name = "文件去重"
    icon = "🔍"

    def __init__(self, config: dict):
        super().__init__(config)
        self._window = None

    def activate(self) -> None:
        if self._window is None:
            self._window = FileDedupWidget()
            self._window.setWindowTitle("文件去重 - 万能工作台")
            self._window.resize(700, 550)
            self._window.setStyleSheet(plugin_style())
            self._widget = self._window
        self._window.show()
        self._window.raise_()
        self._window.activateWindow()
        fade_in(self._window, 200)
