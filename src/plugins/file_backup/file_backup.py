"""文件备份与恢复 —— 时间戳备份、版本管理、快速恢复"""
import os
import shutil
import time
from pathlib import Path
from datetime import datetime

from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QFont, QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QListWidget, QListWidgetItem, QFileDialog, QMessageBox,
    QFrame, QSplitter, QCheckBox, QAbstractItemView, QMenu,
)

from src.core.plugin_base import BasePlugin
from src.core.animations import fade_in
from src.config.theme import plugin_style
from src.config.settings import load_json, save_json

BACKUP_DIR = Path(__file__).parent.parent.parent.parent / "data" / "backups"
BACKUP_DIR.mkdir(parents=True, exist_ok=True)
BACKUP_INDEX_FILE = BACKUP_DIR / "index.json"


class FileBackupWidget(QWidget):
    """文件备份主界面"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._watched_files: dict[str, dict] = {}  # {path: {name, last_backup, versions: [...]}}
        self._load_index()
        self._setup_ui()
        self._refresh_list()
        self.setAcceptDrops(True)

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        # 标题
        title = QLabel("💾 文件备份与恢复")
        title.setStyleSheet("color: #a0d0ff; font-size: 16px; font-weight: bold;")
        layout.addWidget(title)

        hint = QLabel("拖放文件到列表添加监控 · 双击恢复历史版本")
        hint.setStyleSheet("color: #666; font-size: 11px;")
        layout.addWidget(hint)

        # 工具栏
        toolbar = QHBoxLayout()
        for text, slot in [
            ("＋ 添加文件", self._add_file),
            ("📁 添加文件夹", self._add_folder),
            ("🔄 立即备份全部", self._backup_all),
        ]:
            btn = QPushButton(text)
            btn.setStyleSheet("""
                QPushButton { background: #3a6fbf; color: #fff; border: none; border-radius: 4px; padding: 6px 14px; font-size: 12px; }
                QPushButton:hover { background: #4a7fcf; }
            """)
            btn.clicked.connect(slot)
            toolbar.addWidget(btn)
        toolbar.addStretch()
        layout.addLayout(toolbar)

        # 文件列表
        self._file_list = QListWidget()
        self._file_list.setStyleSheet("""
            QListWidget { background: #1e1e22; color: #ddd; border: 1px solid #3a3a3e; border-radius: 8px; font-size: 12px; }
            QListWidget::item { padding: 8px 12px; border-bottom: 1px solid #2a2a2e; }
            QListWidget::item:selected { background: #3a5a7e; }
            QListWidget::item:hover { background: #2a2a2e; }
        """)
        self._file_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self._file_list.customContextMenuRequested.connect(self._context_menu)
        self._file_list.itemDoubleClicked.connect(self._show_versions)
        layout.addWidget(self._file_list)

        # 统计
        self._stats_label = QLabel()
        self._stats_label.setStyleSheet("color: #666; font-size: 11px;")
        layout.addWidget(self._stats_label)

    # ---- 数据管理 ----

    def _load_index(self) -> None:
        self._watched_files = load_json(BACKUP_INDEX_FILE, default={})

    def _save_index(self) -> None:
        save_json(BACKUP_INDEX_FILE, self._watched_files)

    def _refresh_list(self) -> None:
        self._file_list.clear()
        total_versions = 0
        for path, info in self._watched_files.items():
            exists = os.path.exists(path)
            icon = "✓" if exists else "❌"
            vcount = len(info.get("versions", []))
            total_versions += vcount
            text = f"{icon} {info.get('name', Path(path).name)}   [{vcount} 个备份]"
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, path)
            item.setToolTip(f"原始路径: {path}")
            self._file_list.addItem(item)
        self._stats_label.setText(f"监控 {len(self._watched_files)} 个文件，共 {total_versions} 个备份版本")

    # ---- 文件管理 ----

    def _add_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "选择要监控的文件")
        if path:
            self._watch_path(path)

    def _add_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择要监控的文件夹")
        if path:
            self._watch_path(path, is_dir=True)

    def _watch_path(self, path: str, is_dir: bool = False) -> None:
        if path in self._watched_files:
            QMessageBox.information(self, "已存在", "该路径已在监控列表中")
            return
        self._watched_files[path] = {
            "name": Path(path).name,
            "is_dir": is_dir,
            "versions": [],
            "added_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        self._save_index()
        self._backup_one(path)
        self._refresh_list()

    def _backup_all(self) -> None:
        count = 0
        for path in list(self._watched_files.keys()):
            if os.path.exists(path):
                self._backup_one(path)
                count += 1
        self._refresh_list()
        QMessageBox.information(self, "备份完成", f"已备份 {count} 个文件")

    def _backup_one(self, path: str) -> str | None:
        """备份单个文件，返回备份路径"""
        if not os.path.exists(path):
            return None

        info = self._watched_files.get(path)
        if not info:
            return None

        name = info["name"]
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        # 备份目录结构: backups/{filename}/{timestamp}_{filename}
        dest_dir = BACKUP_DIR / name
        dest_dir.mkdir(parents=True, exist_ok=True)

        if info.get("is_dir"):
            dest = dest_dir / f"{timestamp}_{name}.zip"
            shutil.make_archive(str(dest.with_suffix("")), "zip", path)
        else:
            dest = dest_dir / f"{timestamp}_{name}"
            shutil.copy2(path, dest)

        version = {
            "timestamp": timestamp,
            "path": str(dest),
            "size": os.path.getsize(dest) if os.path.exists(dest) else 0,
        }

        # 限制版本数量（最多保留 20 个）
        versions = info.get("versions", [])
        versions.insert(0, version)
        if len(versions) > 20:
            old = versions.pop()
            old_path = Path(old["path"])
            if old_path.exists():
                os.remove(old_path)

        info["versions"] = versions
        info["last_backup"] = timestamp
        self._save_index()
        return str(dest)

    def _show_versions(self, item: QListWidgetItem) -> None:
        """显示版本列表"""
        path = item.data(Qt.UserRole)
        info = self._watched_files.get(path, {})
        versions = info.get("versions", [])

        if not versions:
            QMessageBox.information(self, "无备份", "该文件还没有备份版本")
            return

        # 弹出版本选择对话框
        from PySide6.QtWidgets import QDialog, QVBoxLayout as QVL, QPushButton, QListWidget as QLW
        dlg = QDialog(self)
        dlg.setWindowTitle(f"版本历史 - {info.get('name', '')}")
        dlg.resize(500, 400)
        dlg.setStyleSheet("QDialog { background: #1e1e22; color: #ddd; }")

        dlg_layout = QVL(dlg)
        dlg_layout.addWidget(QLabel(f"共 {len(versions)} 个版本:"))

        vlist = QLW()
        vlist.setStyleSheet("""
            QListWidget { background: #2a2a2e; color: #ddd; border: 1px solid #555; border-radius: 6px; }
            QListWidget::item { padding: 8px 12px; }
            QListWidget::item:selected { background: #4a6fbf; }
        """)
        for v in versions:
            ts = v["timestamp"]
            size = v.get("size", 0)
            size_str = f"{size / 1024:.1f} KB" if size < 1024 * 1024 else f"{size / 1024 / 1024:.1f} MB"
            vlist.addItem(f"{ts}  ({size_str})")
        dlg_layout.addWidget(vlist)

        btn_layout = QHBoxLayout()
        restore_btn = QPushButton("🔄 恢复此版本")
        restore_btn.setStyleSheet("background: #4caf50; color:#fff; border:none; border-radius:4px; padding:8px 16px;")
        restore_btn.clicked.connect(lambda: self._restore_version(path, versions, vlist.currentRow(), dlg))
        btn_layout.addWidget(restore_btn)

        close_btn = QPushButton("关闭")
        close_btn.setStyleSheet("background: #555; color:#ddd; border:none; border-radius:4px; padding:8px 16px;")
        close_btn.clicked.connect(dlg.accept)
        btn_layout.addWidget(close_btn)
        dlg_layout.addLayout(btn_layout)

        dlg.exec()

    def _restore_version(self, path: str, versions: list, idx: int, dlg) -> None:
        """恢复指定版本"""
        if idx < 0 or idx >= len(versions):
            return
        version = versions[idx]
        src = version["path"]
        if not os.path.exists(src):
            QMessageBox.warning(self, "错误", "备份文件不存在")
            return

        # 先备份当前版本
        self._backup_one(path)

        try:
            info = self._watched_files.get(path, {})
            if info.get("is_dir"):
                # Zip restore would need extraction
                import zipfile
                # Clean target first
                if os.path.exists(path):
                    shutil.rmtree(path)
                with zipfile.ZipFile(src, 'r') as zf:
                    zf.extractall(path)
            else:
                shutil.copy2(src, path)
            self._refresh_list()
            dlg.accept()
            QMessageBox.information(self, "恢复成功", f"已恢复到版本: {version['timestamp']}")
        except Exception as e:
            QMessageBox.warning(self, "恢复失败", str(e))

    def _remove_watch(self, path: str) -> None:
        if path in self._watched_files:
            # 清理备份文件
            info = self._watched_files[path]
            for v in info.get("versions", []):
                vp = Path(v["path"])
                if vp.exists():
                    os.remove(vp)
            del self._watched_files[path]
            self._save_index()
            self._refresh_list()

    def _context_menu(self, pos) -> None:
        item = self._file_list.itemAt(pos)
        if not item:
            return
        path = item.data(Qt.UserRole)
        menu = QMenu(self)
        menu.setStyleSheet("QMenu { background: #2b2b2b; color: #ddd; border: 1px solid #555; border-radius: 6px; } QMenu::item { padding: 6px 20px; } QMenu::item:selected { background: #4a6fbf; }")

        menu.addAction("🔄 立即备份").triggered.connect(lambda: self._backup_one(path))
        menu.addAction("📋 查看版本").triggered.connect(lambda: self._show_versions(item))
        menu.addSeparator()
        menu.addAction("🗑 移除监控").triggered.connect(lambda: self._remove_watch(path))
        menu.exec(self._file_list.mapToGlobal(pos))

    # ---- 拖放支持 ----

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        for url in event.mimeData().urls():
            p = url.toLocalFile()
            if os.path.isdir(p):
                self._watch_path(p, is_dir=True)
            else:
                self._watch_path(p)
        event.acceptProposedAction()


class FileBackupPlugin(BasePlugin):
    name = "file_backup"
    display_name = "文件备份"
    icon = "💾"

    def __init__(self, config: dict):
        super().__init__(config)
        self._window = None

    def activate(self) -> None:
        if self._window is None:
            self._window = FileBackupWidget()
            self._window.setWindowTitle("文件备份与恢复 - 万能工作台")
            self._window.resize(600, 500)
            self._window.setStyleSheet(plugin_style())
            self._widget = self._window
        self._window.show()
        self._window.raise_()
        self._window.activateWindow()
        fade_in(self._window, 200)
