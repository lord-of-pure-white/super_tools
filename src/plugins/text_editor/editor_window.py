"""文本编辑器插件 —— 多光标编辑器 + 文件管理 + 查找替换 + Diff"""
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QAction
from PySide6.QtWidgets import (
    QMainWindow, QMenuBar, QMessageBox, QFileDialog, QVBoxLayout, QWidget,
)

from src.core.plugin_base import BasePlugin
from src.core.animations import fade_in
from src.config.theme import plugin_style
from src.plugins.text_editor.file_manager import FileManager
from src.plugins.text_editor.search_replace import SearchReplacePanel
from src.plugins.text_editor.text_diff import DiffPanel


class TextEditorWindow(QMainWindow):
    """文本编辑器主窗口 —— 集成多光标编辑/列编辑/正则替换/文本Diff"""

    def __init__(self, config: dict):
        super().__init__()
        self._config = config
        self._file_manager = FileManager()

        self.setWindowTitle("文本编辑器 - 万能工作台")
        self.setMinimumSize(900, 600)
        self.resize(1200, 750)

        # 深色主题
        self.setStyleSheet("""
            QMainWindow {
                background: #1e1e22;
            }
            QMenuBar {
                background: #252529; color: #ccc; border-bottom: 1px solid #3a3a3e;
                padding: 2px;
            }
            QMenuBar::item:selected {
                background: #3a6fbf; color: #fff; border-radius: 4px;
            }
            QMenu {
                background: #2a2a2e; color: #ddd; border: 1px solid #555; border-radius: 6px;
            }
            QMenu::item {
                padding: 6px 28px;
            }
            QMenu::item:selected {
                background: #4a6fbf; color: #fff;
            }
            QMenu::separator {
                height: 1px; background: #444; margin: 4px 10px;
            }
        """)

        # 主布局：编辑器 + 查找面板 + Diff面板
        self._central_container = QWidget()
        central_layout = QVBoxLayout(self._central_container)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)
        central_layout.addWidget(self._file_manager, 1)

        # 查找替换面板（默认隐藏）
        self._search_panel: SearchReplacePanel | None = None

        # Diff 对比面板（默认隐藏）
        self._diff_panel: DiffPanel | None = None

        central_layout.addWidget(self._file_manager, 1)
        self.setCentralWidget(self._central_container)

        self._setup_menu()
        self._setup_shortcuts()

        # 延迟初始化查找面板（需要编辑器存在）
        QTimer.singleShot(100, self._init_search_panel)

    def _init_search_panel(self) -> None:
        """初始化查找替换面板"""
        current_editor = self._current_editor()
        if current_editor is None:
            return
        self._search_panel = SearchReplacePanel(current_editor)
        self._search_panel.closed.connect(self._on_search_closed)
        self._search_panel.hide()
        layout = self._central_container.layout()
        layout.addWidget(self._search_panel)

    def _init_diff_panel(self) -> None:
        """初始化 Diff 面板"""
        if self._diff_panel is not None:
            return
        self._diff_panel = DiffPanel()
        self._diff_panel.closed.connect(self._on_diff_closed)
        self._diff_panel.hide()
        layout = self._central_container.layout()
        layout.addWidget(self._diff_panel)

    def _current_editor(self):
        """获取当前活动的编辑器"""
        idx = self._file_manager._tab_widget.currentIndex()
        if idx >= 0 and idx < len(self._file_manager._tabs):
            return self._file_manager._tabs[idx].edit
        return None

    def _setup_menu(self) -> None:
        """菜单栏"""
        menubar = self.menuBar()

        # ── 文件菜单 ──
        file_menu = menubar.addMenu("文件(&F)")

        new_action = QAction("新建(&N)", self)
        new_action.setShortcut(QKeySequence("Ctrl+N"))
        new_action.triggered.connect(self._file_manager._new_file)
        file_menu.addAction(new_action)

        open_action = QAction("打开(&O)...", self)
        open_action.setShortcut(QKeySequence("Ctrl+O"))
        open_action.triggered.connect(self._file_manager._open_file)
        file_menu.addAction(open_action)

        file_menu.addSeparator()

        save_action = QAction("保存(&S)", self)
        save_action.setShortcut(QKeySequence("Ctrl+S"))
        save_action.triggered.connect(self._save_current)
        file_menu.addAction(save_action)

        save_as_action = QAction("另存为...", self)
        save_as_action.setShortcut(QKeySequence("Ctrl+Shift+S"))
        save_as_action.triggered.connect(self._save_as_current)
        file_menu.addAction(save_as_action)

        save_all_action = QAction("全部保存", self)
        save_all_action.setShortcut(QKeySequence("Ctrl+Shift+L"))
        save_all_action.triggered.connect(self._file_manager._auto_save_all)
        file_menu.addAction(save_all_action)

        file_menu.addSeparator()

        close_action = QAction("关闭标签(&W)", self)
        close_action.setShortcut(QKeySequence("Ctrl+W"))
        close_action.triggered.connect(lambda: self._file_manager._close_tab(
            self._file_manager._tab_widget.currentIndex()
        ))
        file_menu.addAction(close_action)

        # ── 编辑菜单 ──
        edit_menu = menubar.addMenu("编辑(&E)")

        undo_action = QAction("撤销(&Z)", self)
        undo_action.setShortcut(QKeySequence("Ctrl+Z"))
        undo_action.triggered.connect(self._undo)
        edit_menu.addAction(undo_action)

        redo_action = QAction("重做(&Y)", self)
        redo_action.setShortcut(QKeySequence("Ctrl+Y"))
        redo_action.triggered.connect(self._redo)
        edit_menu.addAction(redo_action)

        edit_menu.addSeparator()

        # 多光标操作
        add_cursor_down_action = QAction("向下添加光标", self)
        add_cursor_down_action.setShortcut(QKeySequence("Ctrl+Alt+Down"))
        add_cursor_down_action.triggered.connect(self._add_cursor_down)
        edit_menu.addAction(add_cursor_down_acti