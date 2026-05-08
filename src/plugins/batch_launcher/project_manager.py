"""项目管理器 —— 项目配置的增删改查"""
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, Signal, QMimeData, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QListWidget, QListWidgetItem, QMessageBox, QInputDialog,
    QMenu, QAbstractItemView, QFileDialog, QFrame, QSplitter,
    QTextEdit, QGroupBox, QLineEdit,
)

from src.config.settings import PROJECTS_DIR, load_json, save_json


@dataclass
class ProjectEntry:
    """项目中的单个启动项"""
    name: str = ""
    path: str = ""        # exe/shortcut 路径
    args: str = ""        # 命令行参数
    working_dir: str = "" # 工作目录
    run_as_admin: bool = False
    delay_after: float = 0  # 启动后延迟秒数


@dataclass
class Project:
    """一个启动项目"""
    name: str = "新项目"
    entries: list[dict] = field(default_factory=list)


def project_file_path(project_name: str) -> Path:
    safe = "".join(c for c in project_name if c.isalnum() or c in " _-()（)）")
    return PROJECTS_DIR / f"{safe}.json"


class ProjectListWidget(QListWidget):
    """支持拖放的项目列表"""

    item_dropped = Signal(str)  # 拖放的文件路径

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDragDropMode(QAbstractItemView.DropOnly)
        self.setDefaultDropAction(Qt.CopyAction)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        for url in event.mimeData().urls():
            local_path = url.toLocalFile()
            self.item_dropped.emit(local_path)
        event.acceptProposedAction()


class ProjectManager(QWidget):
    """批量启动项目管理器"""

    project_launched = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._projects: list[Project] = []
        self._current_project: Project | None = None

        self._load_all_projects()
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        splitter = QSplitter(Qt.Horizontal)

        # 左侧项目列表
        left = QFrame()
        left.setMinimumWidth(220)
        left.setStyleSheet("background: #252529; border-right: 1px solid #3a3a3e;")
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(8, 8, 8, 8)

        title = QLabel("🚀 项目列表")
        title.setStyleSheet("color: #a0d0ff; font-size: 14px; font-weight: bold; padding: 4px;")
        left_layout.addWidget(title)

        self._project_list = QListWidget()
        self._project_list.setStyleSheet("""
            QListWidget {
                background: transparent; color: #ccc; border: none;
                font-size: 12px;
            }
            QListWidget::item {
                padding: 8px 10px; border-bottom: 1px solid #333; border-radius: 4px;
            }
            QListWidget::item:selected { background: #4a6fbf; color: #fff; }
            QListWidget::item:hover { background: #333; }
        """)
        self._project_list.itemClicked.connect(self._on_project_selected)
        self._project_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self._project_list.customContextMenuRequested.connect(self._project_context_menu)
        left_layout.addWidget(self._project_list)

        # 新建项目按钮
        btn_layout = QHBoxLayout()
        for text, slot in [
            ("＋ 新建", self._new_project),
            ("🗑 删除", self._delete_project),
        ]:
            btn = QPushButton(text)
            btn.setStyleSheet("""
                QPushButton {
                    background: #3a3a3e; color: #ccc; border: none;
                    border-radius: 4px; padding: 6px 10px; font-size: 11px;
                }
                QPushButton:hover { background: #4a6fbf; color: #fff; }
            """)
            btn.clicked.connect(slot)
            btn_layout.addWidget(btn)
        left_layout.addLayout(btn_layout)

        # 启动按钮
        launch_btn = QPushButton("▶  一键启动")
        launch_btn.setStyleSheet("""
            QPushButton {
                background: #4caf50; color: #fff; border: none;
                border-radius: 6px; padding: 10px; font-size: 14px; font-weight: bold;
            }
            QPushButton:hover { background: #5cbf60; }
        """)
        launch_btn.clicked.connect(self._launch_current)
        left_layout.addWidget(launch_btn)

        splitter.addWidget(left)

        # 右侧项目详情
        right = QFrame()
        right.setStyleSheet("background: #1e1e22;")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(16, 16, 16, 16)

        # 项目名称编辑
        name_layout = QHBoxLayout()
        name_label = QLabel("项目名：")
        name_label.setStyleSheet("color: #aaa; font-size: 12px;")
        name_layout.addWidget(name_label)

        self._name_edit = QLineEdit()
        self._name_edit.setStyleSheet("""
            QLineEdit {
                background: #2a2a2e; color: #ddd; border: 1px solid #555;
                border-radius: 6px; padding: 6px 10px; font-size: 13px;
            }
            QLineEdit:focus { border-color: #5a9fd4; }
        """)
        self._name_edit.textChanged.connect(self._on_name_changed)
        name_layout.addWidget(self._name_edit)
        right_layout.addLayout(name_layout)

        # 提示
        hint = QLabel("将 exe、快捷方式(.lnk)拖放到下方列表快速添加启动项")
        hint.setStyleSheet("color: #666; font-size: 11px; padding: 4px 0;")
        right_layout.addWidget(hint)

        # 启动项列表
        self._entry_list = ProjectListWidget()
        self._entry_list.setStyleSheet("""
            QListWidget {
                background: #1a1a1e; color: #ddd; border: 2px dashed #3a3a3e;
                border-radius: 8px; font-size: 13px; padding: 4px;
            }
            QListWidget::item {
                padding: 8px 12px; border-bottom: 1px solid #2a2a2e;
            }
            QListWidget::item:selected { background: #3a5a7e; }
            QListWidget::item:hover { background: #2a2a2e; }
        """)
        self._entry_list.item_dropped.connect(self._on_item_dropped)
        self._entry_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self._entry_list.customContextMenuRequested.connect(self._entry_context_menu)
        right_layout.addWidget(self._entry_list)

        # 条目工具栏
        entry_btn_layout = QHBoxLayout()
        add_file_btn = QPushButton("＋ 添加程序")
        add_file_btn.setStyleSheet("""
            QPushButton {
                background: #3a3a3e; color: #ccc; border: none;
                border-radius: 4px; padding: 6px 14px; font-size: 11px;
            }
            QPushButton:hover { background: #4a6fbf; color: #fff; }
        """)
        add_file_btn.clicked.connect(self._add_entry)
        entry_btn_layout.addWidget(add_file_btn)

        entry_btn_layout.addStretch()

        delete_entry_btn = QPushButton("移除选中")
        delete_entry_btn.setStyleSheet("""
            QPushButton {
                background: #5a3a3a; color: #e88; border: none;
                border-radius: 4px; padding: 6px 14px; font-size: 11px;
            }
            QPushButton:hover { background: #6a4a4a; }
        """)
        delete_entry_btn.clicked.connect(self._remove_entry)
        entry_btn_layout.addWidget(delete_entry_btn)

        right_layout.addLayout(entry_btn_layout)

        splitter.addWidget(right)
        splitter.setStretchFactor(1, 1)

        layout.addWidget(splitter)

        # 刷新列表
        self._refresh_project_list()

    # ------------------- 项目管理 -------------------

    def _load_all_projects(self) -> None:
        self._projects.clear()
        PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
        for f in sorted(PROJECTS_DIR.glob("*.json")):
            try:
                data = load_json(f, default={})
                proj = Project(
                    name=data.get("name", f.stem),
                    entries=data.get("entries", []),
                )
                self._projects.append(proj)
            except Exception:
                pass

    def _save_project(self, project: Project) -> None:
        filepath = project_file_path(project.name)
        data = {"name": project.name, "entries": project.entries}
        save_json(filepath, data)

    def _refresh_project_list(self) -> None:
        self._project_list.clear()
        for proj in self._projects:
            count = len(proj.entries)
            item = QListWidgetItem(f"📁 {proj.name}  ({count}项)")
            item.setData(Qt.UserRole, proj.name)
            self._project_list.addItem(item)

    def _new_project(self) -> None:
        name, ok = QInputDialog.getText(
            self, "新建项目", "请输入项目名称：",
            text=f"项目-{len(self._projects) + 1}",
        )
        if ok and name.strip():
            proj = Project(name=name.strip())
            self._projects.append(proj)
            self._save_project(proj)
            self._refresh_project_list()
            self._select_project(proj)

    def _delete_project(self) -> None:
        if not self._current_project:
            QMessageBox.information(self, "提示", "请先选择要删除的项目")
            return

        ret = QMessageBox.question(
            self, "确认删除",
            f"确定要删除项目 \"{self._current_project.name}\" 吗？",
        )
        if ret == QMessageBox.Yes:
            filepath = project_file_path(self._current_project.name)
            if filepath.exists():
                os.remove(filepath)
            self._projects = [p for p in self._projects if p.name != self._current_project.name]
            self._current_project = None
            self._refresh_project_list()
            self._clear_detail()

    def _select_project(self, project: Project) -> None:
        self._current_project = project
        self._name_edit.blockSignals(True)
        self._name_edit.setText(project.name)
        self._name_edit.blockSignals(False)
        self._refresh_entry_list()

    def _on_project_selected(self, item: QListWidgetItem) -> None:
        name = item.data(Qt.UserRole)
        for proj in self._projects:
            if proj.name == name:
                self._select_project(proj)
                break

    def _project_context_menu(self, pos) -> None:
        item = self._project_list.itemAt(pos)
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu { background: #2b2b2b; color: #ddd; border: 1px solid #555; border-radius: 6px; }
            QMenu::item { padding: 6px 20px; }
            QMenu::item:selected { background: #4a6fbf; }
        """)

        if item:
            name = item.data(Qt.UserRole)
            launch_action = menu.addAction("▶ 启动")
            launch_action.triggered.connect(lambda: self._launch_by_name(name))

            rename_action = menu.addAction("✏ 重命名")
            rename_action.triggered.connect(lambda: self._rename_project(name))

            menu.addSeparator()

            delete_action = menu.addAction("🗑 删除")
            delete_action.triggered.connect(self._delete_project)
        else:
            add_action = menu.addAction("＋ 新建项目")
            add_action.triggered.connect(self._new_project)

        menu.exec(self._project_list.mapToGlobal(pos))

    def _rename_project(self, old_name: str) -> None:
        for proj in self._projects:
            if proj.name == old_name:
                new_name, ok = QInputDialog.getText(
                    self, "重命名项目", "新名称：", text=old_name,
                )
                if ok and new_name.strip():
                    # 删除旧文件
                    old_file = project_file_path(old_name)
                    if old_file.exists():
                        os.remove(old_file)
                    proj.name = new_name.strip()
                    self._save_project(proj)
                    self._refresh_project_list()
                    self._select_project(proj)
                break

    # ------------------- 条目管理 -------------------

    def _refresh_entry_list(self) -> None:
        self._entry_list.clear()
        if not self._current_project:
            return
        for entry in self._current_project.entries:
            name = entry.get("name", entry.get("path", ""))
            path = entry.get("path", "")
            exists = os.path.exists(path) if path else False
            icon = "✓" if exists else "❌"
            item_text = f"{icon} {name}"
            item = QListWidgetItem(item_text)
            item.setToolTip(f"路径: {path}\n参数: {entry.get('args', '')}")
            item.setData(Qt.UserRole, entry)
            self._entry_list.addItem(item)

    def _add_entry(self) -> None:
        """通过对话框添加程序"""
        if not self._current_project:
            QMessageBox.information(self, "提示", "请先选择一个项目")
            return

        path, _ = QFileDialog.getOpenFileName(
            self, "选择要启动的程序",
            "",
            "可执行文件 (*.exe *.bat *.cmd *.ps1);;快捷方式 (*.lnk);;所有文件 (*.*)",
        )
        if not path:
            return
        self._add_entry_path(path)

    def _add_entry_path(self, path: str) -> None:
        if not self._current_project:
            return

        p = Path(path)
        name = p.stem

        # 解析 .lnk 快捷方式
        if p.suffix.lower() == ".lnk":
            try:
                import pythoncom
                from win32com.client import Dispatch
                pythoncom.CoInitialize()
                shell = Dispatch("WScript.Shell")
                shortcut = shell.CreateShortCut(str(p))
                target_path = shortcut.TargetPath
                working_dir = shortcut.WorkingDirectory
                args = shortcut.Arguments
                if target_path:
                    path = target_path
                    p = Path(target_path)
                    name = p.stem
                pythoncom.CoUninitialize()
            except ImportError:
                pass  # 没有 win32com 时直接用 .lnk 路径

        entry = {
            "name": name,
            "path": path,
            "args": "",
            "working_dir": str(p.parent),
            "run_as_admin": False,
            "delay_after": 1.0,
        }

        # 去重
        if any(e.get("path") == path for e in self._current_project.entries):
            QMessageBox.information(self, "已存在", f"启动项已存在：{name}")
            return

        self._current_project.entries.append(entry)
        self._save_project(self._current_project)
        self._refresh_entry_list()
        self._refresh_project_list()

    def _on_item_dropped(self, filepath: str) -> None:
        """拖放文件到启动项列表"""
        self._add_entry_path(filepath)

    def _remove_entry(self) -> None:
        """移除选中的启动项"""
        if not self._current_project:
            return
        row = self._entry_list.currentRow()
        if row < 0:
            return
        del self._current_project.entries[row]
        self._save_project(self._current_project)
        self._refresh_entry_list()
        self._refresh_project_list()

    def _entry_context_menu(self, pos) -> None:
        item = self._entry_list.itemAt(pos)
        if not item:
            return

        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu { background: #2b2b2b; color: #ddd; border: 1px solid #555; border-radius: 6px; }
            QMenu::item { padding: 6px 20px; }
            QMenu::item:selected { background: #4a6fbf; }
        """)

        remove_action = menu.addAction("🗑 移除")
        remove_action.triggered.connect(self._remove_entry)

        menu.exec(self._entry_list.mapToGlobal(pos))

    def _on_name_changed(self, text: str) -> None:
        if self._current_project and text.strip():
            old_file = project_file_path(self._current_project.name)
            self._current_project.name = text.strip()
            self._save_project(self._current_project)
            if old_file.exists() and old_file != project_file_path(self._current_project.name):
                os.remove(old_file)
            self._refresh_project_list()

    def _clear_detail(self) -> None:
        self._name_edit.clear()
        self._entry_list.clear()

    def _launch_current(self) -> None:
        if self._current_project:
            self._launch_by_name(self._current_project.name)

    def _launch_by_name(self, name: str) -> None:
        for proj in self._projects:
            if proj.name == name:
                self._do_launch(proj)
                break

    def _do_launch(self, project: Project) -> None:
        """执行批量启动"""
        import subprocess
        import time

        if not project.entries:
            QMessageBox.information(self, "提示", f"项目 \"{project.name}\" 没有启动项")
            return

        launched = 0
        errors = []

        for entry in project.entries:
            path = entry.get("path", "")
            if not path or not os.path.exists(path):
                errors.append(f"未找到: {entry.get('name', path)}")
                continue

            try:
                args = entry.get("args", "")
                working_dir = entry.get("working_dir", "") or None
                cmd = [path]
                if args:
                    cmd.extend(args.split())

                if entry.get("run_as_admin"):
                    cmd = ["powershell", "Start-Process", f"'{path}'", "-Verb", "RunAs"]

                subprocess.Popen(
                    cmd,
                    cwd=working_dir,
                    shell=True if path.endswith(('.bat', '.cmd', '.ps1')) else False,
                )
                launched += 1

                delay = entry.get("delay_after", 0)
                if delay > 0:
                    time.sleep(delay)
            except Exception as e:
                errors.append(f"{entry.get('name', path)}: {e}")

        if errors:
            msg = f"成功启动 {launched} 项\n\n错误：\n" + "\n".join(errors)
            QMessageBox.warning(self, "启动结果", msg)
        elif launched > 0:
            QMessageBox.information(self, "启动完成", f"已成功启动 {launched} 个程序")
