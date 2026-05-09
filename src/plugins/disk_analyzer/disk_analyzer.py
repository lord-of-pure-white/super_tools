"""磁盘空间分析 —— 大文件定位、文件类型占比、可视化"""
import os
import time
from pathlib import Path
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

from PySide6.QtCore import Qt, Signal, QThread, QRect
from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QFont, QPainterPath
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QTreeWidget, QTreeWidgetItem, QFileDialog, QMessageBox,
    QProgressBar, QFrame, QComboBox, QSplitter,
)

from src.core.plugin_base import BasePlugin
from src.core.animations import fade_in
from src.config.theme import plugin_style


class ScanWorker(QThread):
    progress = Signal(int, str)
    finished = Signal(dict, list)  # type_stats, top_files
    error = Signal(str)

    def __init__(self, path: str, max_depth: int = 10):
        super().__init__()
        self._path = path
        self._max_depth = max_depth
        self._cancelled = False

    def run(self) -> None:
        type_sizes = defaultdict(int)
        type_counts = defaultdict(int)
        all_files = []
        total = 0

        # Count items first
        count = 0
        for root, dirs, files in os.walk(self._path):
            depth = root[len(self._path):].count(os.sep)
            if depth > self._max_depth:
                dirs.clear()
            count += len(files)

        processed = 0
        for root, dirs, files in os.walk(self._path):
            if self._cancelled:
                return
            depth = root[len(self._path):].count(os.sep)
            if depth > self._max_depth:
                dirs.clear()
            for f in files:
                if self._cancelled:
                    return
                fp = os.path.join(root, f)
                try:
                    size = os.path.getsize(fp)
                    ext = Path(f).suffix.lower() or "(无扩展名)"
                    type_sizes[ext] += size
                    type_counts[ext] += 1
                    all_files.append((fp, size, ext))
                    total += size
                    processed += 1
                    if processed % 50 == 0:
                        self.progress.emit(int(processed / count * 100), fp)
                except OSError:
                    processed += 1

        # Top 100 largest files
        all_files.sort(key=lambda x: x[1], reverse=True)
        top_files = all_files[:100]

        # Build type stats
        type_stats = {}
        for ext in type_sizes:
            pct = (type_sizes[ext] / total * 100) if total > 0 else 0
            type_stats[ext] = {
                "size": type_sizes[ext],
                "count": type_counts[ext],
                "percent": round(pct, 2),
            }

        self.finished.emit(type_stats, top_files)

    def cancel(self) -> None:
        self._cancelled = True


class PieChart(QWidget):
    """简易饼图"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._data: list[tuple[str, float, QColor]] = []
        self.setMinimumSize(180, 180)

    def set_data(self, data: list[tuple[str, float]]) -> None:
        """data: [(label, percent), ...]"""
        colors = [
            QColor(80, 160, 255), QColor(255, 130, 80), QColor(80, 220, 120),
            QColor(255, 220, 80), QColor(200, 100, 255), QColor(80, 220, 220),
            QColor(255, 100, 150), QColor(150, 200, 100), QColor(100, 150, 255),
        ]
        self._data = [(label, pct, colors[i % len(colors)]) for i, (label, pct) in enumerate(data[:9])]
        self.update()

    def paintEvent(self, event) -> None:
        if not self._data:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        cx, cy = self.width() // 2, self.height() // 2
        r = min(cx, cy) - 20
        rect = QRect(cx - r, cy - r, 2 * r, 2 * r)

        angle = 0
        for label, pct, color in self._data:
            span = int(pct / 100 * 360 * 16)
            painter.setBrush(QBrush(color))
            painter.setPen(QPen(QColor(30, 30, 35), 2))
            painter.drawPie(rect, angle, span)
            angle += span

        # Legend
        legend_x = self.width() - 140
        legend_y = 10
        painter.setFont(QFont("Microsoft YaHei", 9))
        for i, (label, pct, color) in enumerate(self._data):
            y = legend_y + i * 20
            painter.setBrush(QBrush(color))
            painter.setPen(Qt.NoPen)
            painter.drawRect(legend_x, y, 12, 12)
            painter.setPen(QPen(QColor(200, 200, 200)))
            short_label = label[:8] if len(label) > 8 else label
            painter.drawText(legend_x + 18, y + 10, f"{short_label} ({pct:.1f}%)")

        painter.end()


class DiskAnalyzerWidget(QWidget):
    """磁盘分析器主界面"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._worker: ScanWorker | None = None
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        title = QLabel("💿 磁盘空间分析")
        title.setStyleSheet("color: #a0d0ff; font-size: 16px; font-weight: bold;")
        layout.addWidget(title)

        # 目录选择
        dir_layout = QHBoxLayout()
        self._dir_label = QLabel("未选择目录")
        self._dir_label.setStyleSheet("color: #888; background:#2a2a2e; padding:8px; border-radius:6px;")
        dir_layout.addWidget(self._dir_label, 1)

        for text, slot in [
            ("📁 选择目录", self._browse),
            ("🖥 C盘", lambda: self._set_path("C:\\")),
            ("🔍 开始扫描", self._scan),
        ]:
            btn = QPushButton(text)
            btn.setStyleSheet("background:#3a6fbf; color:#fff; border:none; border-radius:4px; padding:6px 14px; font-size:12px;")
            btn.clicked.connect(slot)
            dir_layout.addWidget(btn)
        layout.addLayout(dir_layout)

        # 进度
        self._progress = QProgressBar()
        self._progress.hide()
        self._progress.setStyleSheet("QProgressBar { border:1px solid #555; border-radius:4px; } QProgressBar::chunk { background:#4caf50; }")
        layout.addWidget(self._progress)

        # 主内容区
        splitter = QSplitter(Qt.Vertical)

        # 类型分析
        top_frame = QFrame()
        top_layout = QHBoxLayout(top_frame)
        top_layout.setContentsMargins(0, 0, 0, 0)

        # 饼图
        self._pie = PieChart()
        top_layout.addWidget(self._pie)

        # 类型列表
        self._type_tree = QTreeWidget()
        self._type_tree.setHeaderLabels(["类型", "大小", "文件数", "占比"])
        self._type_tree.setStyleSheet("""
            QTreeWidget { background: #1e1e22; color: #ddd; border: 1px solid #3a3a3e; border-radius: 6px; font-size: 12px; }
            QHeaderView::section { background: #2a2a2e; color: #aaa; border: none; padding: 4px; }
        """)
        self._type_tree.setColumnWidth(0, 100)
        self._type_tree.setColumnWidth(1, 80)
        self._type_tree.setColumnWidth(2, 60)
        self._type_tree.setColumnWidth(3, 60)
        top_layout.addWidget(self._type_tree, 1)

        splitter.addWidget(top_frame)

        # 大文件列表
        bottom_frame = QFrame()
        bottom_layout = QVBoxLayout(bottom_frame)
        bottom_layout.setContentsMargins(0, 0, 0, 0)

        bottom_layout.addWidget(QLabel("🔝 最大的 100 个文件:"))
        self._file_tree = QTreeWidget()
        self._file_tree.setHeaderLabels(["文件路径", "大小"])
        self._file_tree.setStyleSheet("""
            QTreeWidget { background: #1e1e22; color: #ddd; border: 1px solid #3a3a3e; border-radius: 6px; font-size: 12px; }
            QHeaderView::section { background: #2a2a2e; color: #aaa; border: none; padding: 4px; }
        """)
        self._file_tree.setColumnWidth(0, 450)
        self._file_tree.itemDoubleClicked.connect(self._open_file_location)
        bottom_layout.addWidget(self._file_tree)

        splitter.addWidget(bottom_frame)
        layout.addWidget(splitter, 1)

    def _browse(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择要分析的目录")
        if path:
            self._dir_label.setText(path)

    def _set_path(self, path: str) -> None:
        self._dir_label.setText(path)

    def _scan(self) -> None:
        target = self._dir_label.text()
        if not target or target == "未选择目录":
            QMessageBox.information(self, "提示", "请先选择目录")
            return

        self._progress.setValue(0)
        self._progress.show()
        self._type_tree.clear()
        self._file_tree.clear()

        self._worker = ScanWorker(target, max_depth=15)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_finished)
        self._worker.error.connect(lambda e: QMessageBox.warning(self, "错误", e))
        self._worker.start()

    def _on_progress(self, pct: int, current: str) -> None:
        self._progress.setValue(pct)

    def _on_finished(self, type_stats: dict, top_files: list) -> None:
        self._progress.hide()

        # Type stats
        sorted_types = sorted(type_stats.items(), key=lambda x: x[1]["size"], reverse=True)
        pie_data = []
        for ext, info in sorted_types[:9]:
            item = QTreeWidgetItem(self._type_tree)
            item.setText(0, ext)
            size = info["size"]
            item.setText(1, f"{size / 1024**2:.1f} MB" if size > 1024**2 else f"{size / 1024:.1f} KB")
            item.setText(2, str(info["count"]))
            item.setText(3, f"{info['percent']:.1f}%")
            pie_data.append((ext, info["percent"]))

        self._pie.set_data(pie_data)

        # Top files
        for fp, size, ext in top_files:
            item = QTreeWidgetItem(self._file_tree)
            item.setText(0, fp)
            item.setText(1, f"{size / 1024**2:.1f} MB" if size > 1024**2 else f"{size / 1024:.1f} KB")
            item.setToolTip(0, fp)

        QMessageBox.information(self, "扫描完成",
            f"分析完成: {len(type_stats)} 种文件类型, 最大的 {len(top_files)} 个文件已列出")

    def _open_file_location(self, item: QTreeWidgetItem) -> None:
        fp = item.text(0)
        if os.path.exists(fp):
            os.system(f'explorer /select,"{fp}"')


class DiskAnalyzerPlugin(BasePlugin):
    name = "disk_analyzer"
    display_name = "磁盘分析"
    icon = "💿"

    def __init__(self, config: dict):
        super().__init__(config)
        self._window = None

    def activate(self) -> None:
        if self._window is None:
            self._window = DiskAnalyzerWidget()
            self._window.setWindowTitle("磁盘空间分析 - 万能工作台")
            self._window.resize(800, 600)
            self._window.setStyleSheet(plugin_style())
            self._widget = self._window
        self._window.show()
        self._window.raise_()
        self._window.activateWindow()
        fade_in(self._window, 200)
