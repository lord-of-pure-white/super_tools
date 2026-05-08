"""快捷目录 —— 管理常用目录，一键打开"""
import os
import subprocess
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QMimeData
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QFont, QAction
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QListWidget, QListWidgetItem, QFileDialog, QMessageBox,
    QFrame, QMenu, QAbstractItemView,
)

from src.core.plugin_base import BasePlugin
from src.config.settings import QUICK_DIRS_FILE, load_json, save_json


class QuickDirsWidget(QWidget):
    """快捷目录主界面"""

    dir_added = Signal()
    dir_removed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._dirs: list[dict] = []  # [{path, name, icon}]
        self._load_dirs()
        self._setup_ui()
        self._populate_list()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        # 标题栏
        header_layout = QHBoxLayout()
        title = QLabel("📂 快捷目录")
        title.setStyleSheet("color: #a0d0ff; font-size: 16px; font-weight: bold;")
        header_layout.addWidget(title)

        header_layout.addStretch()

        add_btn = QPushButton("＋ 添加目录")
        add_btn.setStyleSheet("""
            QPushButton {
                background: #4a6fbf; color: #fff; border: none;
                border-radius: 6px; padding: 6px 16px; font-size: 12px;
            }
            QPushButton:hover { background: #5a7fcf; }
        """)
        add_btn.clicked.connect(self._add_directory)
        header_layout.addWidget(add_btn)

        layout.addLayout(header_layout)

        # 提示
        hint = QLabel("将文件夹拖放到此处即可快速添加 · 双击打开目录")
        hint.setStyleSheet("color: #777; font-size: 11px; padding: 0 0 4px 0;")
        layout.addWidget(hint)

        # 目录列表
        self._list = QListWidget()
        self._list.setStyleSheet("""
            QListWidget {
                background: #1e1e22; color: #ddd; border: 1px solid #3a3a3e;
                border-radius: 8px; font-size: 13px; padding: 4px;
            }
            QListWidget::item {
                padding: 10px 12px; border-bottom: 1px solid #2a2a2e;
                border-radius: 6px;
            }
            QListWidget::item:hover {
                background: #2a2a2e;
            }
            QListWidget::item:selected {
                background: #3a3a5e;
            }
        """)
        self._list.setAlternatingRowColors(True)
        self._list.setDragDropMode(QAbstractItemView.DropOnly)
        self._list.setDefaultDropAction(Qt.CopyAction)
        self._list.setContextMenuPolicy(Qt.CustomContextMenu)
        self._list.customContextMenuRequested.connect(self._show_context_menu)
        self._list.itemDoubleClicked.connect(self._on_item_double_clicked)
        layout.addWidget(self._list)

        # 统计
        self._count_label = QLabel()
        self._count_label.setStyleSheet("color: #666; font-size: 11px;")
        layout.addWidget(self._count_label)

        self.setAcceptDrops(True)

    def _load_dirs(self) -> None:
        self._dirs = load_json(QUICK_DIRS_FILE, default=[])

    def _save_dirs(self) -> None:
        save_json(QUICK_DIRS_FILE, self._dirs)

    def _populate_list(self) -> None:
        self._list.clear()
        for d in self._dirs:
            path = Path(d["path"])
            exists = path.exists()
            icon = "📁" if exists else "❌"
            name = d.get("name", path.name)
            item_text = f"{icon}  {name}"
            sub_text = str(path) if exists else f"[不存在] {path}"
            item = QListWidgetItem(f"{item_text}\n   {sub_text}")
            item.setData(Qt.UserRole, d["path"])
            item.setToolTip(str(path))
            if not exists:
                item.setForeground(Qt.gray)
            self._list.addItem(item)

        count = len(self._dirs)
        valid = sum(1 for d in self._dirs if Path(d["path"]).exists())
        self._count_label.setText(f"共 {count} 个目录（{valid} 个有效）")

    def _add_directory(self) -> None:
        """通过对话框添加目录"""
        path = QFileDialog.getExistingDirectory(self, "选择要快速访问的目录")
        if not path:
            return
        self._add_path(Path(path))

    def _add_path(self, path: Path) -> None:
        """添加目录路径"""
        path_str = str(path.resolve())

        # 去重
        if any(d["path"] == path_str for d in self._dirs):
            QMessageBox.information(self, "已存在", f"目录已添加：{path_str}")
            return

        self._dirs.append({"path": path_str, "name": path.name})
        self._save_dirs()
        self._populate_list()
        self.dir_added.emit()

    def _open_directory(self, path: str) -> None:
        """在资源管理器中打开目录"""
        try:
            os.startfile(path)
        except Exception as e:
            QMessageBox.warning(self, "打开失败", f"无法打开目录：{e}")

    def _on_item_double_clicked(self, item: QListWidgetItem) -> None:
        """双击打开目录"""
        path = item.data(Qt.UserRole)
        if path and Path(path).exists():
            self._open_directory(path)

    def _show_context_menu(self, pos) -> None:
        """右键菜单"""
        item = self._list.itemAt(pos)
        if not item:
            # 空白处右键：添加目录
            menu = QMenu(self)
            menu.setStyleSheet("""
                QMenu { background: #2b2b2b; color: #ddd; border: 1px solid #555; border-radius: 6px; }
                QMenu::item { padding: 6px 20px; }
                QMenu::item:selected { background: #4a6fbf; }
            """)
            add_action = menu.addAction("＋ 添加目录")
            add_action.triggered.connect(self._add_directory)
            menu.exec(self._list.mapToGlobal(pos))
            return

        path = item.data(Qt.UserRole)
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu { background: #2b2b2b; color: #ddd; border: 1px solid #555; border-radius: 6px; }
            QMenu::item { padding: 6px 20px; }
            QMenu::item:selected { background: #4a6fbf; }
        """)

        open_action = menu.addAction("📂 打开")
        open_action.triggered.connect(lambda: self._open_directory(path))

        menu.addSeparator()

        remove_action = menu.addAction("🗑 删除")
        remove_action.triggered.connect(lambda: self._remove_dir(path))

        menu.exec(self._list.mapToGlobal(pos))

    def _remove_dir(self, path: str) -> None:
        """移除目录"""
        self._dirs = [d for d in self._dirs if d["path"] != path]
        self._save_dirs()
        self._populate_list()
        self.dir_removed.emit()

    # ------------------- 拖放支持 -------------------

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        """接受拖放的文件夹"""
        for url in event.mimeData().urls():
            local_path = url.toLocalFile()
            p = Path(local_path)
            if p.is_dir():
                self._add_path(p)
            elif p.is_file():
                # 如果是文件，添加到其父目录
                self._add_path(p.parent)
        event.acceptProposedAction()


class QuickDirsPlugin(BasePlugin):
    """快捷目录插件"""

    name = "quick_dirs"
    display_name = "快捷目录"
    icon = "📂"

    def __init__(self, config: dict):
        super().__init__(config)
        self._window: QWidget | None = None

    def activate(self) -> None:
        if self._window is None:
            self._window = QuickDirsWidget()
            self._window.setWindowTitle("快捷目录 - 万能工作台")
            self._window.setMinimumSize(400, 350)
            self._window.resize(500, 450)
            self._window.setStyleSheet("""
                QWidget {
                    background: #1e1e22; color: #ddd;
                    font-family: 'Microsoft YaHei';
                }
            """)
            self._widget = self._window
        self._window.show()
        self._window.raise_()
        self._window.activateWindow()
