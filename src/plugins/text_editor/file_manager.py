"""文件管理器 —— 管理文本编辑器中打开的文件标签页"""
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, Signal, QTimer, QPoint
from PySide6.QtGui import QFont, QPainter, QColor, QBrush, QPen
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTabWidget, QPlainTextEdit,
    QPushButton, QFileDialog, QMessageBox, QLabel, QListWidget,
    QListWidgetItem, QSplitter, QFrame, QMenu,
)

from src.plugins.text_editor.multi_cursor_editor import MultiCursorEditor


@dataclass
class FileTab:
    """单个文件标签页信息"""
    filepath: Path | None = None
    title: str = "未命名"
    modified: bool = False
    edit: QPlainTextEdit | None = None


class FileManager(QWidget):
    """左侧文件浏览器 + 右侧多标签编辑器"""

    file_opened = Signal(Path)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._tabs: list[FileTab] = []
        self._auto_save_timer = QTimer(self)
        self._auto_save_timer.setInterval(30000)  # 30s
        self._auto_save_timer.timeout.connect(self._auto_save_all)

        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        splitter = QSplitter(Qt.Horizontal)

        # 左侧文件列表
        left_panel = QFrame()
        left_panel.setFixedWidth(200)
        left_panel.setStyleSheet("background: #252529; border-right: 1px solid #3a3a3e;")
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)

        # 文件列表标题
        header = QLabel(" 📁 文件列表")
        header.setStyleSheet("color: #aaa; padding: 8px; font-size: 12px;")
        left_layout.addWidget(header)

        # 文件列表
        self._file_list = QListWidget()
        self._file_list.setStyleSheet("""
            QListWidget {
                background: transparent; color: #ccc; border: none;
                font-size: 12px;
            }
            QListWidget::item {
                padding: 6px 10px; border-bottom: 1px solid #333;
            }
            QListWidget::item:selected {
                background: #3a6fbf; color: #fff;
            }
            QListWidget::item:hover {
                background: #333;
            }
        """)
        self._file_list.itemClicked.connect(self._on_file_selected)
        self._file_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self._file_list.customContextMenuRequested.connect(self._show_context_menu)
        left_layout.addWidget(self._file_list)

        # 新建文件按钮
        btn_layout = QHBoxLayout()
        btn_layout.setContentsMargins(4, 4, 4, 8)
        for text, slot in [
            ("＋ 新建", self._new_file),
            ("📂 打开", self._open_file),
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

        splitter.addWidget(left_panel)

        # 右侧编辑区（多标签）
        self._tab_widget = QTabWidget()
        self._tab_widget.setTabsClosable(True)
        self._tab_widget.setMovable(True)
        self._tab_widget.tabCloseRequested.connect(self._close_tab)
        self._tab_widget.currentChanged.connect(self._on_tab_changed)
        self._tab_widget.setStyleSheet("""
            QTabWidget::pane {
                border: none; background: #1e1e22;
            }
            QTabBar::tab {
                background: #2a2a2e; color: #999; padding: 6px 14px;
                border-right: 1px solid #3a3a3e; min-width: 80px;
            }
            QTabBar::tab:selected {
                background: #1e1e22; color: #fff; border-bottom: 2px solid #5a9fd4;
            }
            QTabBar::tab:hover { color: #ddd; }
            QTabBar::close-button {
                image: none;
            }
        """)
        splitter.addWidget(self._tab_widget)
        splitter.setStretchFactor(1, 1)

        layout.addWidget(splitter)

        # 默认新建一个标签页
        self._new_file()

    def _create_editor(self) -> QPlainTextEdit:
        """创建带有多光标支持的编辑器"""
        editor = MultiCursorEditor()
        editor.setStyleSheet("""
            QPlainTextEdit {
                background: #1e1e22; color: #ddd;
                border: none; padding: 12px;
                font-family: 'Consolas', 'Microsoft YaHei';
                font-size: 14px;
                selection-background-color: #3a6fbf;
            }
        """)
        editor.setTabStopDistance(32)
        editor.setLineWrapMode(QPlainTextEdit.NoWrap)
        editor.textChanged.connect(lambda: self._on_text_changed(editor))
        return editor

    def _new_file(self) -> None:
        """新建文件标签页"""
        editor = self._create_editor()
        idx = len(self._tabs) + 1
        tab = FileTab(title=f"未命名-{idx}", edit=editor)
        self._tabs.append(tab)

        self._tab_widget.addTab(editor, tab.title)
        self._tab_widget.setCurrentWidget(editor)

        # 文件列表项
        item = QListWidgetItem(f"📄 {tab.title}")
        item.setData(Qt.UserRole, len(self._tabs) - 1)
        self._file_list.addItem(item)

        editor.setFocus()

    def _open_file(self) -> None:
        """打开文件"""
        path, _ = QFileDialog.getOpenFileName(
            self, "打开文本文件", "",
            "文本文件 (*.txt *.md *.py *.json *.yaml *.log *.csv);;所有文件 (*.*)",
        )
        if not path:
            return
        self.open_file(Path(path))

    def open_file(self, filepath: Path) -> None:
        """打开指定文件"""
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read()
        except UnicodeDecodeError:
            try:
                with open(filepath, "r", encoding="gbk") as f:
                    content = f.read()
            except Exception as e:
                QMessageBox.warning(self, "打开失败", str(e))
                return
        except Exception as e:
            QMessageBox.warning(self, "打开失败", str(e))
            return

        editor = self._create_editor()
        editor.setPlainText(content)
        editor.document().setModified(False)

        tab = FileTab(filepath=filepath, title=filepath.name, edit=editor)
        self._tabs.append(tab)

        self._tab_widget.addTab(editor, tab.title)
        self._tab_widget.setCurrentWidget(editor)

        item = QListWidgetItem(f"📄 {tab.title}")
        item.setData(Qt.UserRole, len(self._tabs) - 1)
        item.setToolTip(str(filepath))
        self._file_list.addItem(item)

        self.file_opened.emit(filepath)
        editor.setFocus()

    def _close_tab(self, index: int) -> None:
        """关闭标签页"""
        if index < 0 or index >= len(self._tabs):
            return

        tab = self._tabs[index]
        if tab.modified:
            ret = QMessageBox.question(
                self, "保存更改",
                f"'{tab.title}' 有未保存的更改，要保存吗？",
                QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
            )
            if ret == QMessageBox.Save:
                self._save_tab(index)
            elif ret == QMessageBox.Cancel:
                return

        self._tab_widget.removeTab(index)
        self._tabs.pop(index)

        # 更新文件列表
        self._file_list.takeItem(index)
        self._refresh_file_list_indices()

    def _save_tab(self, index: int) -> None:
        """保存指定标签页"""
        tab = self._tabs[index]
        if tab.filepath:
            self._do_save(tab)
        else:
            self._save_as(index)

    def _save_as(self, index: int) -> None:
        """另存为"""
        tab = self._tabs[index]
        path, _ = QFileDialog.getSaveFileName(
            self, "保存文件", tab.title, "文本文件 (*.txt);;所有文件 (*.*)",
        )
        if not path:
            return
        tab.filepath = Path(path)
        tab.title = tab.filepath.name
        self._tab_widget.setTabText(index, tab.title)
        self._file_list.item(index).setText(f"📄 {tab.title}")
        self._file_list.item(index).setToolTip(str(tab.filepath))
        self._do_save(tab)

    def _do_save(self, tab: FileTab) -> None:
        """实际写入文件"""
        try:
            with open(tab.filepath, "w", encoding="utf-8") as f:
                f.write(tab.edit.toPlainText())
            tab.modified = False
            tab.edit.document().setModified(False)
            self._update_tab_title(tab)
        except Exception as e:
            QMessageBox.warning(self, "保存失败", str(e))

    def _on_text_changed(self, editor: QPlainTextEdit) -> None:
        """文本变化时标记修改"""
        for tab in self._tabs:
            if tab.edit is editor:
                if not tab.modified:
                    tab.modified = True
                    self._update_tab_title(tab)
                break

    def _update_tab_title(self, tab: FileTab) -> None:
        """更新标签标题"""
        idx = self._tabs.index(tab)
        title = tab.title
        if tab.modified:
            title = f"● {tab.title}"
        self._tab_widget.setTabText(idx, title)

    def _auto_save_all(self) -> None:
        """自动保存所有修改过的文件"""
        for i, tab in enumerate(self._tabs):
            if tab.modified and tab.filepath:
                self._do_save(tab)

    def _on_file_selected(self, item: QListWidgetItem) -> None:
        """文件列表项被选中"""
        idx = item.data(Qt.UserRole)
        if idx is not None and idx < len(self._tabs):
            self._tab_widget.setCurrentIndex(idx)

    def _on_tab_changed(self, index: int) -> None:
        """标签切换时同步列表选中"""
        if 0 <= index < self._file_list.count():
            self._file_list.setCurrentRow(index)

    def _refresh_file_list_indices(self) -> None:
        """刷新文件列表项的索引数据"""
        for i in range(self._file_list.count()):
            self._file_list.item(i).setData(Qt.UserRole, i)

    def _show_context_menu(self, pos) -> None:
        """文件列表右键菜单"""
        item = self._file_list.itemAt(pos)
        if not item:
            return
        idx = item.data(Qt.UserRole)
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu { background: #2b2b2b; color: #ddd; border: 1px solid #555; border-radius: 6px; }
            QMenu::item { padding: 6px 20px; }
            QMenu::item:selected { background: #4a6fbf; }
        """)

        save_action = menu.addAction("💾 保存")
        save_action.triggered.connect(lambda: self._save_tab(idx))

        save_as_action = menu.addAction("📋 另存为...")
        save_as_action.triggered.connect(lambda: self._save_as(idx))

        menu.addSeparator()

        close_action = menu.addAction("✕ 关闭")
        close_action.triggered.connect(lambda: self._close_tab(idx))

        menu.exec(self._file_list.mapToGlobal(pos))

    def start_auto_save(self) -> None:
        self._auto_save_timer.start()

    def stop_auto_save(self) -> None:
        self._auto_save_timer.stop()



                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                