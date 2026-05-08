"""正则查找替换面板"""
import re
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import (
    QTextCursor, QColor, QTextCharFormat, QKeySequence, QKeyEvent,
)
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QPushButton,
    QCheckBox, QLabel, QPlainTextEdit, QFrame, QSplitter,
)


class SearchReplacePanel(QWidget):
    """查找替换面板

    功能：
    - 普通查找 / 正则查找
    - 单文件替换 / 全部替换
    - 大小写匹配、全词匹配、多行模式
    - 高亮匹配内容
    - 替换结果统计
    """

    closed = Signal()

    def __init__(self, editor: QPlainTextEdit, parent=None):
        super().__init__(parent)
        self._editor = editor
        self._matches: list[tuple[int, int]] = []  # (start, length)
        self._current_match_idx = -1
        self._highlight_format = QTextCharFormat()
        self._highlight_format.setBackground(QColor(255, 200, 50, 100))
        self._current_match_format = QTextCharFormat()
        self._current_match_format.setBackground(QColor(255, 150, 30, 180))
        self._match_selections: list = []
        self._setup_ui()

    def _setup_ui(self) -> None:
        self.setStyleSheet("""
            SearchReplacePanel {
                background: #252529; border-top: 1px solid #3a3a3e;
            }
            QLineEdit {
                background: #1e1e22; color: #ddd; border: 1px solid #444;
                border-radius: 4px; padding: 4px 8px; font-size: 13px;
            }
            QLineEdit:focus { border-color: #5a9fd4; }
            QPushButton {
                background: #3a3a3e; color: #ccc; border: none;
                border-radius: 4px; padding: 4px 12px; font-size: 12px;
            }
            QPushButton:hover { background: #4a6fbf; color: #fff; }
            QCheckBox {
                color: #aaa; font-size: 11px;
            }
            QCheckBox::indicator {
                width: 14px; height: 14px; border: 1px solid #555;
                border-radius: 2px; background: #2a2a2e;
            }
            QCheckBox::indicator:checked {
                background: #5a9fd4; border-color: #5a9fd4;
            }
            QLabel { color: #aaa; font-size: 12px; }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        # 查找行
        find_layout = QHBoxLayout()
        find_layout.setSpacing(6)

        find_label = QLabel("查找:")
        find_layout.addWidget(find_label)

        self._find_input = QLineEdit()
        self._find_input.setPlaceholderText("输入搜索文本或正则表达式...")
        self._find_input.textChanged.connect(self._on_find_text_changed)
        self._find_input.returnPressed.connect(self._find_next)
        find_layout.addWidget(self._find_input, 1)

        self._find_prev_btn = QPushButton("▲")
        self._find_prev_btn.setFixedWidth(32)
        self._find_prev_btn.setToolTip("上一个匹配 (Shift+Enter)")
        self._find_prev_btn.clicked.connect(self._find_prev)
        find_layout.addWidget(self._find_prev_btn)

        self._find_next_btn = QPushButton("▼")
        self._find_next_btn.setFixedWidth(32)
        self._find_next_btn.setToolTip("下一个匹配 (Enter)")
        self._find_next_btn.clicked.connect(self._find_next)
        find_layout.addWidget(self._find_next_btn)

        layout.addLayout(find_layout)

        # 替换行
        replace_layout = QHBoxLayout()
        replace_layout.setSpacing(6)

        replace_label = QLabel("替换:")
        replace_layout.addWidget(replace_label)

        self._replace_input = QLineEdit()
        self._replace_input.setPlaceholderText("替换文本（支持 \\1 \\2 分组引用）...")
        self._replace_input.returnPressed.connect(self._replace_next)
        replace_layout.addWidget(self._replace_input, 1)

        self._replace_btn = QPushButton("替换")
        self._replace_btn.setToolTip("替换当前匹配")
        self._replace_btn.clicked.connect(self._replace_next)
        replace_layout.addWidget(self._replace_btn)

        self._replace_all_btn = QPushButton("全部替换")
        self._replace_all_btn.setToolTip("替换所有匹配")
        self._replace_all_btn.clicked.connect(self._replace_all)
        replace_layout.addWidget(self._replace_all_btn)

        layout.addLayout(replace_layout)

        # 选项行
        option_layout = QHBoxLayout()
        option_layout.setSpacing(12)

        self._regex_cb = QCheckBox("正则表达式")
        self._regex_cb.toggled.connect(self._on_options_changed)
        option_layout.addWidget(self._regex_cb)

        self._case_sensitive_cb = QCheckBox("大小写匹配")
        self._case_sensitive_cb.toggled.connect(self._on_options_changed)
        option_layout.addWidget(self._case_sensitive_cb)

        self._whole_word_cb = QCheckBox("全词匹配")
        self._whole_word_cb.toggled.connect(self._on_options_changed)
        option_layout.addWidget(self._whole_word_cb)

        self._multiline_cb = QCheckBox("多行模式")
        self._multiline_cb.toggled.connect(self._on_options_changed)
        option_layout.addWidget(self._multiline_cb)

        option_layout.addStretch()

        self._match_count_label = QLabel("")
        option_layout.addWidget(self._match_count_label)

        close_btn = QPushButton("✕")
        close_btn.setFixedWidth(28)
        close_btn.clicked.connect(self._close)
        option_layout.addWidget(close_btn)

        layout.addLayout(option_layout)

    # ── 搜索逻辑 ──────────────────────────────────────────

    def _build_pattern(self) -> re.Pattern | None:
        """构建搜索模式"""
        text = self._find_input.text()
        if not text:
            return None

        flags = re.NOFLAG
        if not self._case_sensitive_cb.isChecked():
            flags |= re.IGNORECASE
        if self._multiline_cb.isChecked():
            flags |= re.MULTILINE | re.DOTALL

        try:
            if self._regex_cb.isChecked():
                pattern = re.compile(text, flags)
            else:
                pattern_text = re.escape(text)
                if self._whole_word_cb.isChecked():
                    pattern_text = r'\b' + pattern_text + r'\b'
                pattern = re.compile(pattern_text, flags)
            return pattern
        except re.error as e:
            self._match_count_label.setText(f"正则错误: {e}")
            self._match_count_label.setStyleSheet("color: #e06060; font-size: 12px;")
            return None

    def _find_all_matches(self) -> list[tuple[int, int]]:
        """查找所有匹配位置"""
        pattern = self._build_pattern()
        if pattern is None:
            return []

        doc_text = self._editor.toPlainText()
        matches = []
        for m in pattern.finditer(doc_text):
            matches.append((m.start(), m.end() - m.start()))
        return matches

    def _on_find_text_changed(self) -> None:
        """搜索文本变化时即时搜索"""
        self._matches = self._find_all_matches()
        self._current_match_idx = -1
        self._update_highlight()
        self._update_count_label()

        if self._matches:
            self._current_match_idx = 0
            self._goto_match(0)

    def _on_options_changed(self) -> None:
        self._on_find_text_changed()

    def _find_next(self) -> None:
        """下一个匹配"""
        if not self._matches:
            self._matches = self._find_all_matches()
            self._update_highlight()
            self._update_count_label()

        if not self._matches:
            return

        self._current_match_idx = (self._current_match_idx + 1) % len(self._matches)
        self._goto_match(self._current_match_idx)

    def _find_prev(self) -> None:
        """上一个匹配"""
        if not self._matches:
            self._matches = self._find_all_matches()
            self._update_highlight()
            self._update_count_label()

        if not self._matches:
            return

        self._current_match_idx = (self._current_match_idx - 1) % len(self._matches)
        self._goto_match(self._current_match_idx)

    def _goto_match(self, idx: int) -> None:
        """跳转到指定匹配位置"""
        if 0 <= idx < len(self._matches):
            start, length = self._matches[idx]
            tc = self._editor.textCursor()
            tc.setPosition(start)
            tc.setPosition(start + length, QTextCursor.KeepAnchor)
            self._editor.setTextCursor(tc)
            self._editor.centerCursor()
            self._update_highlight()
            self._update_count_label()

    def _update_count_label(self) -> None:
        """更新匹配计数"""
        if not self._find_input.text():
            self._match_count_label.setText("")
            return

        total = len(self._matches)
        current = self._current_match_idx + 1 if self._matches and self._current_match_idx >= 0 else 0
        if total > 0 and current > 0:
            self._match_count_label.setText(f"{current}/{total} 个匹配")
            self._match_count_label.setStyleSheet("color: #8ac; font-size: 12px;")
        elif total > 0:
            self._match_count_label.setText(f"{total} 个匹配")
            self._match_count_label.setStyleSheet("color: #8ac; font-size: 12px;")
        else:
            self._match_count_label.setText("无匹配")
            self._match_count_label.setStyleSheet("color: #e06060; font-size: 12px;")

    def _update_highlight(self) -> None:
        """高亮所有匹配"""
        self._clear_highlight()

        for i, (start, length) in enumerate(self._matches):
            extra_sel = QPlainTextEdit.ExtraSelection()
            extra_sel.cursor = QTextCursor(self._editor.document())
            extra_sel.cursor.setPosition(start)
            extra_sel.cursor.setPosition(start + length, QTextCursor.KeepAnchor)

            if i == self._current_match_idx:
                extra_sel.format = self._current_match_format
            else:
                extra_sel.format = self._highlight_format

            self._match_selections.append(extra_sel)

        self._editor.setExtraSelections(self._match_selections)

    def _clear_highlight(self) -> None:
        """清除高亮"""
        self._match_selections.clear()
        self._editor.setExtraSelections([])

    # ── 替换逻辑 ──────────────────────────────────────────

    def _replace_next(self) -> None:
        """替换当前匹配并跳转到下一个"""
        if not self._matches:
            self._matches = self._find_all_matches()
            self._update_highlight()

        if not self._matches or self._current_match_idx < 0:
            return

        start, length = self._matches[self._current_match_idx]
        pattern = self._build_pattern()
        if pattern is None:
            return

        doc_text = self._editor.toPlainText()
        match_text = doc_text[start:start + length]
        replacement = self._build_replacement(match_text)

        tc = self._editor.textCursor()
        tc.beginEditBlock()
        tc.setPosition(start)
        tc.setPosition(start + length, QTextCursor.KeepAnchor)
        tc.insertText(replacement)
        tc.endEditBlock()

        # 更新匹配列表
        delta = len(replacement) - length
        self._matches = self._update_match_positions(self._matches, self._current_match_idx, delta)
        # 移除当前匹配
        self._matches.pop(self._current_match_idx)

        self._update_count_label()
        self._update_highlight()

        # 跳转到下一个
        if self._matches:
            if self._current_match_idx >= len(self._matches):
                self._current_match_idx = 0
            self._goto_match(self._current_match_idx)
        else:
            self._current_match_idx = -1

    def _replace_all(self) -> None:
        """替换所有匹配"""
        pattern = self._build_pattern()
        if pattern is None:
            return

        doc_text = self._editor.toPlainText()

        # 构建替换
        def replacer(m):
            return self._build_replacement(m.group(0))

        new_text = pattern.sub(replacer, doc_text)
        replace_count = len(pattern.findall(doc_text))

        tc = self._editor.textCursor()
        tc.beginEditBlock()
        tc.select(QTextCursor.Document)
        tc.insertText(new_text)
        tc.endEditBlock()

        self._matches.clear()
        self._current_match_idx = -1
        self._clear_highlight()
        self._match_count_label.setText(f"已替换 {replace_count} 处")
        self._match_count_label.setStyleSheet("color: #8c8; font-size: 12px;")

    def _build_replacement(self, matched_text: str) -> str:
        """构建替换文本（处理分组引用）"""
        replacement = self._replace_input.text()
        if not self._regex_cb.isChecked():
            return replacement

        # 处理 \1, \2 等分组引用
        pattern = self._build_pattern()
        if pattern:
            try:
                m = pattern.search(matched_text)
                if m:
                    return m.expand(replacement)
            except Exception:
                pass

        return replacement

    @staticmethod
    def _update_match_positions(
        matches: list[tuple[int, int]], replaced_idx: int, delta: int
    ) -> list[tuple[int, int]]:
        """替换后更新匹配位置"""
        replaced_start = matches[replaced_idx][0]
        result = []
        for i, (start, length) in enumerate(matches):
            if start > replaced_start:
                result.append((start + delta, length))
            else:
                result.append((start, length))
        return result

    # ── 公共接口 ──────────────────────────────────────────

    def open(self, find_text: str = "") -> None:
        """打开面板并可选预填查找文本"""
        self.show()
        if find_text:
            self._find_input.setText(find_text)
        self._find_input.setFocus()
        self._find_input.selectAll()

    def _close(self) -> None:
        """关闭面板"""
        self._clear_highlight()
        self.hide()
        self.closed.emit()

    def keyPressEvent(self, event) -> None:
        """键盘事件"""
        if event.key() == Qt.Key_Escape:
            self._close()
            return
        if event.key() == Qt.Key_Return and event.modifiers() == Qt.ShiftModifier:
            self._find_prev()
            return
        super().keyPressEvent(event)
