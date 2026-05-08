"""文本 Diff 对比工具

功能：
- 对比两个文本 / 两个文件
- 左右分栏显示
- 新增/删除/修改高亮
- 忽略空格/大小写/空行选项
"""
import difflib
import re
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QRect
from PySide6.QtGui import (
    QPainter, QColor, QBrush, QPen, QTextCursor, QFont,
    QTextCharFormat, QSyntaxHighlighter, QTextBlockUserData,
)
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPlainTextEdit,
    QPushButton, QCheckBox, QLabel, QFileDialog, QSplitter,
    QTabWidget, QTextEdit, QGroupBox, QGridLayout, QFrame,
)

# 颜色定义
ADD_COLOR = QColor(40, 100, 60, 80)       # 新增 - 绿色
DEL_COLOR = QColor(120, 50, 50, 80)       # 删除 - 红色
MOD_COLOR = QColor(100, 80, 40, 80)       # 修改 - 黄色
ADD_LINE_COLOR = QColor(50, 200, 80, 30)   # 整行新增
DEL_LINE_COLOR = QColor(220, 60, 60, 30)   # 整行删除
MOD_LINE_COLOR = QColor(200, 160, 40, 30)  # 整行修改
GUTTER_COLOR = QColor(40, 40, 50)


class DiffLineType:
    EQUAL = 0
    INSERT = 1
    DELETE = 2
    REPLACE = 3


class DiffBlock:
    """单个差异块"""
    def __init__(self, old_start: int, old_end: int,
                 new_start: int, new_end: int, tag: str):
        self.old_start = old_start
        self.old_end = old_end
        self.new_start = new_start
        self.new_end = new_end
        self.tag = tag  # 'equal', 'insert', 'delete', 'replace'


class DiffHighlighter(QSyntaxHighlighter):
    """差异高亮器"""

    def __init__(self, document, diff_blocks: list[DiffBlock], side: str = 'left'):
        super().__init__(document)
        self._blocks = diff_blocks
        self._side = side  # 'left' or 'right'
        self._add_fmt = QTextCharFormat()
        self._add_fmt.setBackground(ADD_COLOR)
        self._del_fmt = QTextCharFormat()
        self._del_fmt.setBackground(DEL_COLOR)
        self._mod_fmt = QTextCharFormat()
        self._mod_fmt.setBackground(MOD_COLOR)

    def highlightBlock(self, text: str) -> None:
        block_num = self.currentBlock().blockNumber()
        for db in self._blocks:
            if self._side == 'left':
                if db.tag == 'delete':
                    if db.old_start <= block_num < db.old_end:
                        self.setFormat(0, len(text), self._del_fmt)
                elif db.tag == 'replace':
                    if db.old_start <= block_num < db.old_end:
                        self.setFormat(0, len(text), self._mod_fmt)
            else:
                if db.tag == 'insert':
                    if db.new_start <= block_num < db.new_end:
                        self.setFormat(0, len(text), self._add_fmt)
                elif db.tag == 'replace':
                    if db.new_start <= block_num < db.new_end:
                        self.setFormat(0, len(text), self._mod_fmt)


class DiffPanel(QWidget):
    """文本差异对比面板

    支持：
    - 左右分栏对比
    - 同步滚动
    - 差异高亮
    - 内联字符级差异
    """

    closed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._diff_blocks: list[DiffBlock] = []
        self._setup_ui()

    def _setup_ui(self) -> None:
        self.setStyleSheet("DiffPanel { background: #1e1e22; }")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 顶部控制栏
        ctrl_bar = QFrame()
        ctrl_bar.setStyleSheet("background: #252529; border-bottom: 1px solid #3a3a3e;")
        ctrl_layout = QHBoxLayout(ctrl_bar)
        ctrl_layout.setContentsMargins(8, 4, 8, 4)
        ctrl_layout.setSpacing(8)

        # 左侧文件
        ctrl_layout.addWidget(QLabel(" 文件A:"))
        self._left_path_label = QLabel("(粘贴文本或打开文件)")
        self._left_path_label.setStyleSheet("color: #888; font-size: 11px;")
        ctrl_layout.addWidget(self._left_path_label)
        self._left_open_btn = QPushButton("📂")
        self._left_open_btn.setFixedWidth(36)
        self._left_open_btn.setToolTip("打开左侧文件")
        self._left_open_btn.clicked.connect(lambda: self._open_file('left'))
        self._left_open_btn.setStyleSheet(
            "QPushButton { background: #3a3a3e; color: #ccc; border: none; "
            "border-radius: 3px; padding: 4px; } "
            "QPushButton:hover { background: #5a9fd4; }"
        )
        ctrl_layout.addWidget(self._left_open_btn)

        ctrl_layout.addWidget(QLabel(" 文件B:"))
        self._right_path_label = QLabel("(粘贴文本或打开文件)")
        self._right_path_label.setStyleSheet("color: #888; font-size: 11px;")
        ctrl_layout.addWidget(self._right_path_label)
        self._right_open_btn = QPushButton("📂")
        self._right_open_btn.setFixedWidth(36)
        self._right_open_btn.setToolTip("打开右侧文件")
        self._right_open_btn.clicked.connect(lambda: self._open_file('right'))
        self._right_open_btn.setStyleSheet(
            "QPushButton { background: #3a3a3e; color: #ccc; border: none; "
            "border-radius: 3px; padding: 4px; } "
            "QPushButton:hover { background: #5a9fd4; }"
        )
        ctrl_layout.addWidget(self._right_open_btn)

        self._compare_btn = QPushButton("对比")
        self._compare_btn.clicked.connect(self._run_diff)
        self._compare_btn.setStyleSheet(
            "QPushButton { background: #4a6fbf; color: #fff; border: none; "
            "border-radius: 4px; padding: 4px 14px; font-weight: bold; } "
            "QPushButton:hover { background: #5a8fdf; }"
        )
        ctrl_layout.addWidget(self._compare_btn)

        ctrl_layout.addStretch()

        # 选项
        self._ignore_space_cb = QCheckBox("忽略空格")
        self._ignore_space_cb.setStyleSheet("QCheckBox { color: #aaa; font-size: 11px; }")
        ctrl_layout.addWidget(self._ignore_space_cb)

        self._ignore_case_cb = QCheckBox("忽略大小写")
        self._ignore_case_cb.setStyleSheet("QCheckBox { color: #aaa; font-size: 11px; }")
        ctrl_layout.addWidget(self._ignore_case_cb)

        self._ignore_blank_cb = QCheckBox("忽略空行")
        self._ignore_blank_cb.setStyleSheet("QCheckBox { color: #aaa; font-size: 11px; }")
        ctrl_layout.addWidget(self._ignore_blank_cb)

        self._stats_label = QLabel("")
        self._stats_label.setStyleSheet("color: #8ac; font-size: 12px;")
        ctrl_layout.addWidget(self._stats_label)

        close_btn = QPushButton("✕")
        close_btn.setFixedWidth(28)
        close_btn.clicked.connect(self._close)
        close_btn.setStyleSheet(
            "QPushButton { background: #3a3a3e; color: #ccc; border: none; "
            "border-radius: 3px; padding: 4px; } "
            "QPushButton:hover { background: #c04040; }"
        )
        ctrl_layout.addWidget(close_btn)

        layout.addWidget(ctrl_bar)

        # 编辑器布局
        editors_layout = QHBoxLayout()
        editors_layout.setContentsMargins(0, 0, 0, 0)
        editors_layout.setSpacing(2)

        # 左侧编辑器
        self._left_editor = QPlainTextEdit()
        self._left_editor.setReadOnly(True)
        self._left_editor.setStyleSheet("""
            QPlainTextEdit {
                background: #1a1a1e; color: #ddd; border: none; padding: 8px;
                font-family: 'Consolas', 'Microsoft YaHei'; font-size: 13px;
            }
        """)
        self._left_editor.setTabStopDistance(32)
        self._left_editor.setLineWrapMode(QPlainTextEdit.NoWrap)
        editors_layout.addWidget(self._left_editor)

        # 右侧编辑器
        self._right_editor = QPlainTextEdit()
        self._right_editor.setReadOnly(True)
        self._right_editor.setStyleSheet("""
            QPlainTextEdit {
                background: #1a1a1e; color: #ddd; border: none; padding: 8px;
                font-family: 'Consolas', 'Microsoft YaHei'; font-size: 13px;
            }
        """)
        self._right_editor.setTabStopWidth(32)
        self._right_editor.setLineWrapMode(QPlainTextEdit.NoWrap)
        editors_layout.addWidget(self._right_editor)

        # 同步滚动
        self._left_editor.verticalScrollBar().valueChanged.connect(
            self._right_editor.verticalScrollBar().setValue
        )
        self._right_editor.verticalScrollBar().valueChanged.connect(
            self._left_editor.verticalScrollBar().setValue
        )
        self._left_editor.horizontalScrollBar().valueChanged.connect(
            self._right_editor.horizontalScrollBar().setValue
        )
        self._right_editor.horizontalScrollBar().valueChanged.connect(
            self._left_editor.horizontalScrollBar().setValue
        )

        layout.addLayout(editors_layout)

    def _open_file(self, side: str) -> None:
        """打开文件"""
        path, _ = QFileDialog.getOpenFileName(
            self, f"选择{'左' if side == 'left' else '右'}侧文件", "",
            "文本文件 (*.txt *.md *.py *.json *.yaml *.log *.csv *.xml *.html);;所有文件 (*.*)",
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
        except UnicodeDecodeError:
            try:
                with open(path, "r", encoding="gbk") as f:
                    content = f.read()
            except Exception as e:
                content = f"[读取失败: {e}]"

        if side == 'left':
            self._left_path_label.setText(Path(path).name)
            self._left_path_label.setStyleSheet("color: #ccc; font-size: 11px;")
            self._left_editor.setPlainText(content)
        else:
            self._right_path_label.setText(Path(path).name)
            self._right_path_label.setStyleSheet("color: #ccc; font-size: 11px;")
            self._right_editor.setPlainText(content)

    def _preprocess_text(self, text: str) -> str:
        """预处理文本"""
        if self._ignore_case_cb.isChecked():
            text = text.lower()
        if self._ignore_blank_cb.isChecked():
            lines = [l for l in text.split('\n') if l.strip()]
            text = '\n'.join(lines)
        if self._ignore_space_cb.isChecked():
            text = re.sub(r'\s+', ' ', text)
        return text

    def _run_diff(self) -> None:
        """执行差异对比"""
        left_text = self._left_editor.toPlainText()
        right_text = self._right_editor.toPlainText()

        if not left_text and not right_text:
            self._stats_label.setText("请输入文本或打开文件")
            return

        # 用于比较的预处理文本
        cmp_left = self._preprocess_text(left_text)
        cmp_right = self._preprocess_text(right_text)

        left_lines = left_text.split('\n')
        right_lines = right_text.split('\n')
        cmp_left_lines = cmp_left.split('\n')
        cmp_right_lines = cmp_right.split('\n')

        # 使用 difflib 进行对比
        matcher = difflib.SequenceMatcher(None, cmp_left_lines, cmp_right_lines)
        opcodes = matcher.get_opcodes()

        self._diff_blocks = []
        for tag, i1, i2, j1, j2 in opcodes:
            if tag == 'equal':
                continue
            self._diff_blocks.append(DiffBlock(i1, i2, j1, j2, tag))

        # 统计
        added = sum(1 for db in self._diff_blocks if db.tag == 'insert')
        deleted = sum(1 for db in self._diff_blocks if db.tag == 'delete')
        modified = sum(1 for db in self._diff_blocks if db.tag == 'replace')

        add_lines = sum(db.new_end - db.new_start for db in self._diff_blocks
                        if db.tag in ('insert', 'replace'))
        del_lines = sum(db.old_end - db.old_start for db in self._diff_blocks
                        if db.tag in ('delete', 'replace'))

        self._stats_label.setText(f" +{add_lines}  -{del_lines}  ~{modified}块")

        # 带颜色编码重新渲染两侧文本
        self._render_diff_side(self._left_editor, left_lines, self._diff_blocks, 'left')
        self._render_diff_side(self._right_editor, right_lines, self._diff_blocks, 'right')

    def _render_diff_side(self, editor: QPlainTextEdit,
                          lines: list[str], blocks: list[DiffBlock],
                          side: str) -> None:
        """渲染单侧差异文本，带 HTML 颜色标记"""
        html_parts = ['<pre style="font-family:Consolas,\'Microsoft YaHei\'; font-size:13px; color:#ddd; margin:0;">']

        line_idx = 0
        for db in blocks:
            if side == 'left':
                # 输出 equal 部分
                if db.tag in ('delete', 'replace'):
                    end = db.old_start if db.old_start > line_idx else line_idx
                    # equal 行（在差异块之前）
                    for i in range(line_idx, db.old_start):
                        html_parts.append(
                            f'<span style="display:block;padding:1px 8px;">'
                            f'{self._escape_html(lines[i]) or "&nbsp;"}'
                            f'</span>'
                        )
                    # 差异行
                    bg = '#782828' if db.tag == 'delete' else '#7a6a30'
                    for i in range(db.old_start, db.old_end):
                        html_parts.append(
                            f'<span style="display:block;padding:1px 8px;background:{bg};">'
                            f'{self._escape_html(lines[i]) if i < len(lines) else "&nbsp;"}'
                            f'</span>'
                        )
                    line_idx = db.old_end
            else:
                # equal 部分
                for i in range(line_idx, db.new_start):
                    if i < len(lines):
                        html_parts.append(
                            f'<span style="display:block;padding:1px 8px;">'
                            f'{self._escape_html(lines[i]) or "&nbsp;"}'
                            f'</span>'
                        )
                # 差异行
                bg = '#2a6b3a' if db.tag == 'insert' else '#7a6a30'
                for i in range(db.new_start, db.new_end):
                    html_parts.append(
                        f'<span style="display:block;padding:1px 8px;background:{bg};">'
                        f'{self._escape_html(lines[i]) if i < len(lines) else "&nbsp;"}'
                        f'</span>'
                    )
                line_idx = db.new_end

        # 输出剩余 equal 行
        if side == 'left':
            last_end = max((db.old_end for db in blocks), default=0)
        else:
            last_end = max((db.new_end for db in blocks), default=0)

        for i in range(line_idx, len(lines)):
            html_parts.append(
                f'<span style="display:block;padding:1px 8px;">'
                f'{self._escape_html(lines[i]) or "&nbsp;"}'
                f'</span>'
            )

        html_parts.append('</pre>')
        editor.setHtml(''.join(html_parts))

    @staticmethod
    def _escape_html(text: str) -> str:
        """转义 HTML 特殊字符"""
        return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')

    def set_texts(self, left: str, right: str,
                  left_label: str = "文本A", right_label: str = "文本B") -> None:
        """设置左右文本"""
        self._left_editor.setPlainText(left)
        self._right_editor.setPlainText(right)
        self._left_path_label.setText(left_label)
        self._left_path_label.setStyleSheet("color: #ccc; font-size: 11px;")
        self._right_path_label.setText(right_label)
        self._right_path_label.setStyleSheet("color: #ccc; font-size: 11px;")

    def compare_files(self, file_a: Path, file_b: Path) -> None:
        """对比两个文件"""
        try:
            with open(file_a, "r", encoding="utf-8") as f:
                a_text = f.read()
        except Exception:
            try:
                with open(file_a, "r", encoding="gbk") as f:
                    a_text = f.read()
            except Exception as e:
                a_text = f"[读取失败: {e}]"

        try:
            with open(file_b, "r", encoding="utf-8") as f:
                b_text = f.read()
        except Exception:
            try:
                with open(file_b, "r", encoding="gbk") as f:
                    b_text = f.read()
            except Exception as e:
                b_text = f"[读取失败: {e}]"

        self._left_path_label.setText(file_a.name)
        self._left_path_label.setStyleSheet("color: #ccc; font-size: 11px;")
        self._right_path_label.setText(file_b.name)
        self._right_path_label.setStyleSheet("color: #ccc; font-size: 11px;")
        self._left_editor.setPlainText(a_text)
        self._right_editor.setPlainText(b_text)
        self._run_diff()

    def _close(self) -> None:
        self.hide()
        self.closed.emit()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self._close()
            return
        super().keyPressEvent(event)


