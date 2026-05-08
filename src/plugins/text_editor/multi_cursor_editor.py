"""多光标编辑器 —— 支持多光标编辑 + 列/矩形编辑"""
from PySide6.QtCore import Qt, Signal, QRect, QTimer
from PySide6.QtGui import (
    QPainter, QColor, QBrush, QPen, QTextCursor,
    QFont, QKeySequence, QTextCharFormat, QPalette,
)
from PySide6.QtWidgets import QPlainTextEdit, QApplication


class MultiCursorEditor(QPlainTextEdit):
    """支持多光标和列编辑的文本编辑器

    多光标操作：
    - Ctrl+Click: 添加/移除光标
    - Ctrl+D: 选中下一个相同词
    - Ctrl+Shift+L: 在所选行的末尾添加光标（列模式）
    - Esc: 清除所有额外光标

    列编辑操作：
    - Alt+鼠标拖拽: 矩形选区
    - 列选区中输入: 在所有选中行的同一列插入
    - 列选区中删除: 在所有选中行删除
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._extra_cursors: list[QTextCursor] = []
        self._cursor_blink_timer = QTimer(self)
        self._cursor_blink_timer.timeout.connect(self._blink_cursors)
        self._cursor_blink_timer.start(530)
        self._cursor_visible = True

        # 列编辑矩形选区 (line_start, col_start, line_end, col_end)
        self._column_sel: tuple[int, int, int, int] | None = None
        self._col_selecting = False
        self._col_drag_start: tuple[int, int, int] | None = None  # (line, col, pos)

    # ── 光标管理 ──────────────────────────────────────────

    def _all_cursors(self) -> list[QTextCursor]:
        """获取所有光标（主光标 + 额外光标），排重"""
        main = self.textCursor()
        seen = {main.position()}
        result = [main]
        for c in self._extra_cursors:
            if c.position() not in seen:
                seen.add(c.position())
                result.append(c)
        return result

    def _merge_duplicates(self) -> None:
        """合并重复位置的光标"""
        seen = {self.textCursor().position()}
        merged = []
        for c in self._extra_cursors:
            pos = c.position()
            if pos not in seen:
                seen.add(pos)
                merged.append(c)
        self._extra_cursors = merged

    def _cursor_at_pos(self, pos: int) -> QTextCursor:
        """在指定位置创建光标"""
        c = QTextCursor(self.document())
        c.setPosition(pos)
        return c

    # ── 鼠标事件 ──────────────────────────────────────────

    def mousePressEvent(self, event) -> None:
        if event.modifiers() & Qt.AltModifier and event.button() == Qt.LeftButton:
            # Alt+Click: 开始矩形选区
            self._start_column_select(event)
            return

        if event.modifiers() & Qt.ControlModifier and event.button() == Qt.LeftButton:
            # Ctrl+Click: 添加/切换光标
            cursor = self.cursorForPosition(event.position().toPoint())
            pos = cursor.position()

            # 检查是否点击在已有光标上（移除它）
            found = False
            for i, extra in enumerate(self._extra_cursors):
                if extra.position() == pos:
                    del self._extra_cursors[i]
                    found = True
                    break

            if not found and pos != self.textCursor().position():
                self._extra_cursors.append(cursor)

            self._merge_duplicates()
            self.update()
            return

        # 普通点击：清除额外光标和列选区
        self._extra_cursors.clear()
        self._column_sel = None
        super().mousePressEvent(event)
        self.update()

    def mouseMoveEvent(self, event) -> None:
        if self._col_selecting and self._col_drag_start:
            self._update_column_select(event)
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._col_selecting:
            self._col_selecting = False
            self._col_drag_start = None
            self.update()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.modifiers() & Qt.ControlModifier:
            # Ctrl+双击: 选中单词并添加下一个相同词
            cursor = self.cursorForPosition(event.position().toPoint())
            cursor.select(QTextCursor.WordUnderCursor)
            word = cursor.selectedText()
            if word:
                self._select_next_occurrence(word)
            return
        super().mouseDoubleClickEvent(event)

    # ── 键盘事件 ──────────────────────────────────────────

    def keyPressEvent(self, event) -> None:
        key = event.key()
        mods = event.modifiers()

        # Esc: 清除额外光标和列选区
        if key == Qt.Key_Escape:
            self._extra_cursors.clear()
            self._column_sel = None
            self.update()
            return

        # Ctrl+D: 选中下一个相同词
        if key == Qt.Key_D and mods == Qt.ControlModifier:
            self._add_next_occurrence()
            return

        # Ctrl+Shift+L: 在选中行的末尾添加光标
        if key == Qt.Key_L and mods == (Qt.ControlModifier | Qt.ShiftModifier):
            self._add_cursors_at_line_ends()
            return

        # Alt+Shift+↓/↑: 向上/下扩展光标行
        if mods & Qt.AltModifier and mods & Qt.ShiftModifier:
            if key == Qt.Key_Down:
                self._extend_cursor_down()
                return
            if key == Qt.Key_Up:
                self._extend_cursor_up()
                return

        # 列选区中的操作
        if self._column_sel is not None:
            self._handle_column_key(event)
            return

        # 多光标操作
        if self._extra_cursors:
            self._handle_multi_cursor_key(event)
            return

        super().keyPressEvent(event)

    # ── 多光标输入核心 ────────────────────────────────────

    def _handle_multi_cursor_key(self, event) -> None:
        """在多光标模式下处理按键"""
        key = event.key()
        text = event.text()

        # 可打印字符插入
        if text and text.isprintable() and not (
            event.modifiers() & (Qt.ControlModifier | Qt.AltModifier)
        ):
            self._multi_insert(text)
            return

        # Tab
        if key == Qt.Key_Tab:
            self._multi_insert("\t")
            return

        # 回车
        if key in (Qt.Key_Return, Qt.Key_Enter):
            self._multi_insert("\n")
            return

        # 退格
        if key == Qt.Key_Backspace:
            self._multi_backspace()
            return

        # 删除
        if key == Qt.Key_Delete:
            self._multi_delete()
            return

        # 左移（清除多余光标，正常处理）
        if key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down,
                    Qt.Key_Home, Qt.Key_End, Qt.Key_PageUp, Qt.Key_PageDown):
            self._extra_cursors.clear()
            self.update()

        # 剪切/复制/粘贴
        if key == Qt.Key_V and event.modifiers() == Qt.ControlModifier:
            text = QApplication.clipboard().text()
            if text:
                self._multi_insert(text)
            return

        if key == Qt.Key_X and event.modifiers() == Qt.ControlModifier:
            # 剪切：先复制当前选中，再删除
            super().keyPressEvent(event)
            return

        if key == Qt.Key_C and event.modifiers() == Qt.ControlModifier:
            super().keyPressEvent(event)
            return

        # 撤销/重做
        if key == Qt.Key_Z and event.modifiers() == Qt.ControlModifier:
            # 清除额外光标后撤销
            self._extra_cursors.clear()
            self.update()
            super().keyPressEvent(event)
            return

        if key == Qt.Key_Y and event.modifiers() == Qt.ControlModifier:
            self._extra_cursors.clear()
            self.update()
            super().keyPressEvent(event)
            return

        # 全选
        if key == Qt.Key_A and event.modifiers() == Qt.ControlModifier:
            self._extra_cursors.clear()
            self.update()
            super().keyPressEvent(event)
            return

        # 其他键正常处理
        self._extra_cursors.clear()
        self.update()
        super().keyPressEvent(event)

    def _multi_insert(self, text: str) -> None:
        """在所有光标位置插入文本（从右到左保持位置稳定）"""
        cursors = self._all_cursors()
        positions = sorted(set(c.position() for c in cursors), reverse=True)

        tc = self.textCursor()
        tc.beginEditBlock()

        for pos in positions:
            c = QTextCursor(self.document())
            c.setPosition(pos)
            c.insertText(text)

        tc.endEditBlock()

        # 推进所有光标位置
        offset = len(text)
        new_pos = [p + offset for p in positions]
        self._set_all_cursor_positions(new_pos)

    def _multi_backspace(self) -> None:
        """在所有光标位置执行退格（从右到左）"""
        cursors = self._all_cursors()
        # 去重并排序（降序）
        positions = sorted(set(c.position() for c in cursors), reverse=True)

        tc = self.textCursor()
        tc.beginEditBlock()

        valid_positions = []
        for pos in positions:
            if pos > 0:
                c = QTextCursor(self.document())
                c.setPosition(pos)
                c.deletePreviousChar()
                valid_positions.append(pos - 1)

        tc.endEditBlock()

        # 更新光标位置
        self._set_all_cursor_positions(valid_positions)

    def _multi_delete(self) -> None:
        """在所有光标位置执行删除（从右到左）"""
        cursors = self._all_cursors()
        positions = sorted(set(c.position() for c in cursors), reverse=True)

        tc = self.textCursor()
        tc.beginEditBlock()

        valid_positions = []
        doc_end = self.document().characterCount() - 1
        for pos in positions:
            if pos < doc_end:
                c = QTextCursor(self.document())
                c.setPosition(pos)
                c.deleteChar()
                valid_positions.append(pos)

        tc.endEditBlock()

        self._set_all_cursor_positions(valid_positions)

    def _set_all_cursor_positions(self, positions: list[int]) -> None:
        """设置所有光标位置（主光标取第一个）"""
        if not positions:
            return
        main_pos = positions[0]
        tc = self.textCursor()
        tc.setPosition(main_pos)
        self.setTextCursor(tc)

        self._extra_cursors = []
        for pos in positions[1:]:
            if pos != main_pos:
                c = QTextCursor(self.document())
                c.setPosition(pos)
                self._extra_cursors.append(c)
        self.update()

    # ── 单词关联扩展 ──────────────────────────────────────

    def _add_next_occurrence(self) -> None:
        """选择当前单词的下一个出现（Ctrl+D）"""
        tc = self.textCursor()
        if tc.hasSelection():
            word = tc.selectedText()
        else:
            tc.select(QTextCursor.WordUnderCursor)
            word = tc.selectedText()

        if not word:
            return

        # 保存当前光标位置
        cursors = self._all_cursors()
        occupied = {c.position() for c in cursors}

        # 从最后一个光标之后开始搜索
        last_pos = max(c.position() for c in cursors)
        doc_text = self.toPlainText()
        next_pos = doc_text.find(word, last_pos)

        # 如果没找到，从头搜索
        if next_pos == -1:
            next_pos = doc_text.find(word, 0)

        if next_pos != -1 and next_pos not in occupied:
            c = QTextCursor(self.document())
            c.setPosition(next_pos)
            c.movePosition(QTextCursor.Right, QTextCursor.KeepAnchor, len(word))
            self._extra_cursors.append(c)
            self._merge_duplicates()
            self.update()

    def _select_next_occurrence(self, word: str) -> None:
        """选择单词的下一个出现位置"""
        doc_text = self.toPlainText()
        cursors = self._all_cursors()
        occupied = {c.position() for c in cursors}

        last_pos = max(c.position() for c in cursors)
        next_pos = doc_text.find(word, last_pos)

        if next_pos == -1 and occupied:
            next_pos = doc_text.find(word, 0)

        if next_pos != -1 and next_pos not in occupied:
            c = QTextCursor(self.document())
            c.setPosition(next_pos)
            c.movePosition(QTextCursor.Right, QTextCursor.KeepAnchor, len(word))
            self._extra_cursors.append(c)
            self._merge_duplicates()
            self.update()

    def _add_cursors_at_line_ends(self) -> None:
        """在选区的每一行末尾添加光标（Ctrl+Shift+L）"""
        tc = self.textCursor()
        if tc.hasSelection():
            start = tc.selectionStart()
            end = tc.selectionEnd()
            block = self.document().findBlock(start)
            while block.isValid() and block.position() <= end:
                line_end = block.position() + block.length() - 1
                if line_end >= 0:
                    c = QTextCursor(self.document())
                    c.setPosition(line_end)
                    self._extra_cursors.append(c)
                block = block.next()
            self._merge_duplicates()
            self.update()

    def _extend_cursor_down(self) -> None:
        """向下扩展光标（Alt+Shift+↓）"""
        cursors = self._all_cursors()
        new_extras = list(cursors)
        for c in cursors:
            block = c.block().next()
            if block.isValid():
                col = c.columnNumber()
                new_pos = block.position() + min(col, block.length() - 1)
                nc = QTextCursor(self.document())
                nc.setPosition(new_pos)
                new_extras.append(nc)
        self._extra_cursors = new_extras[1:]  # 保留主光标 + 新光标
        self._merge_duplicates()
        self.update()

    def _extend_cursor_up(self) -> None:
        """向上扩展光标（Alt+Shift+↑）"""
        cursors = self._all_cursors()
        new_extras = list(cursors)
        for c in cursors:
            block = c.block().previous()
            if block.isValid():
                col = c.columnNumber()
                new_pos = block.position() + min(col, block.length() - 1)
                nc = QTextCursor(self.document())
                nc.setPosition(new_pos)
                new_extras.append(nc)
        self._extra_cursors = new_extras[1:]
        self._merge_duplicates()
        self.update()

    # ── 列编辑（矩形编辑） ────────────────────────────────

    def _start_column_select(self, event) -> None:
        """开始矩形选区"""
        cursor = self.cursorForPosition(event.position().toPoint())
        pos = cursor.position()
        block = cursor.block()
        line = block.blockNumber()
        col = cursor.columnNumber()
        self._col_drag_start = (line, col, pos)
        self._col_selecting = True
        self._column_sel = None

    def _update_column_select(self, event) -> None:
        """更新矩形选区"""
        if not self._col_drag_start:
            return
        start_line, start_col, _ = self._col_drag_start
        cursor = self.cursorForPosition(event.position().toPoint())
        end_line = cursor.block().blockNumber()
        end_col = cursor.columnNumber()

        line1, line2 = min(start_line, end_line), max(start_line, end_line)
        col1, col2 = min(start_col, end_col), max(start_col, end_col)
        self._column_sel = (line1, col1, line2, col2)
        self.update()

    def _handle_column_key(self, event) -> None:
        """处理列选区中的按键"""
        key = event.key()
        text = event.text()

        if key == Qt.Key_Escape:
            self._column_sel = None
            self.update()
            return

        if text and text.isprintable() and not (
            event.modifiers() & (Qt.ControlModifier | Qt.AltModifier)
        ):
            self._column_insert(text)
            return

        if key == Qt.Key_Backspace:
            self._column_backspace()
            return

        if key == Qt.Key_Delete:
            self._column_delete()
            return

        if key == Qt.Key_Tab:
            self._column_insert("\t")
            return

        # Ctrl+C 复制列内容
        if key == Qt.Key_C and event.modifiers() == Qt.ControlModifier:
            self._column_copy()
            return

        # Ctrl+X 剪切列内容
        if key == Qt.Key_X and event.modifiers() == Qt.ControlModifier:
            self._column_copy()
            self._column_delete()
            return

        # Ctrl+V 粘贴到列
        if key == Qt.Key_V and event.modifiers() == Qt.ControlModifier:
            self._column_paste()
            return

        # 光标键清除列选区
        if key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down,
                    Qt.Key_Home, Qt.Key_End, Qt.Key_PageUp, Qt.Key_PageDown):
            self._column_sel = None
            super().keyPressEvent(event)
            return

    def _column_insert(self, text: str) -> None:
        """在列选区所有行插入文本"""
        if self._column_sel is None:
            return
        line1, col1, line2, _ = self._column_sel
        doc = self.document()
        tc = self.textCursor()
        tc.beginEditBlock()

        # 从下到上处理，避免行号变化
        for line in range(line2, line1 - 1, -1):
            block = doc.findBlockByNumber(line)
            if not block.isValid():
                continue
            line_text = block.text()
            insert_col = min(col1, len(line_text))
            pos = block.position() + insert_col
            c = QTextCursor(doc)
            c.setPosition(pos)
            c.insertText(text)

        tc.endEditBlock()

        # 更新列选区
        new_col2 = col2 + len(text)
        self._column_sel = (line1, col1 + len(text), line2, new_col2)
        self.update()

    def _column_backspace(self) -> None:
        """列选区退格删除"""
        if self._column_sel is None:
            return
        line1, col1, line2, col2 = self._column_sel
        if col1 == col2 and col1 == 0:
            return
        if col1 == col2:
            col1 -= 1

        doc = self.document()
        count = col2 - col1
        tc = self.textCursor()
        tc.beginEditBlock()

        for line in range(line2, line1 - 1, -1):
            block = doc.findBlockByNumber(line)
            if not block.isValid():
                continue
            line_len = len(block.text())
            if col1 >= line_len:
                continue
            del_end = min(col2, line_len)
            c = QTextCursor(doc)
            c.setPosition(block.position() + col1)
            c.setPosition(block.position() + del_end, QTextCursor.KeepAnchor)
            c.removeSelectedText()

        tc.endEditBlock()
        self._column_sel = (line1, col1, line2, col1)
        self.update()

    def _column_delete(self) -> None:
        """列选区删除"""
        if self._column_sel is None:
            return
        line1, col1, line2, col2 = self._column_sel
        if col1 == col2:
            col2 = col1 + 1

        doc = self.document()
        tc = self.textCursor()
        tc.beginEditBlock()

        for line in range(line2, line1 - 1, -1):
            block = doc.findBlockByNumber(line)
            if not block.isValid():
                continue
            line_len = len(block.text())
            if col1 >= line_len:
                continue
            del_end = min(col2, line_len)
            c = QTextCursor(doc)
            c.setPosition(block.position() + col1)
            c.setPosition(block.position() + del_end, QTextCursor.KeepAnchor)
            c.removeSelectedText()

        tc.endEditBlock()
        self._column_sel = (line1, col1, line2, col1)
        self.update()

    def _column_copy(self) -> None:
        """复制列选区内容到剪贴板"""
        if self._column_sel is None:
            return
        line1, col1, line2, col2 = self._column_sel
        doc = self.document()
        lines = []
        for line in range(line1, line2 + 1):
            block = doc.findBlockByNumber(line)
            if not block.isValid():
                continue
            line_text = block.text()
            if col1 >= len(line_text):
                lines.append("")
            else:
                end = min(col2, len(line_text))
                lines.append(line_text[col1:end])
        QApplication.clipboard().setText("\n".join(lines))

    def _column_paste(self) -> None:
        """粘贴内容到列选区"""
        text = QApplication.clipboard().text()
        if not text or self._column_sel is None:
            return
        paste_lines = text.split("\n")
        line1, col1, line2, _ = self._column_sel
        doc = self.document()
        tc = self.textCursor()
        tc.beginEditBlock()

        src_line_count = len(paste_lines)
        for i, line in enumerate(range(line2, line1 - 1, -1)):
            src = paste_lines[min(i, src_line_count - 1)]
            block = doc.findBlockByNumber(line)
            if not block.isValid():
                continue
            line_text = block.text()
            insert_col = min(col1, len(line_text))
            c = QTextCursor(doc)
            c.setPosition(block.position() + insert_col)
            c.insertText(src)

        tc.endEditBlock()
        max_new_col = col1 + max((len(l) for l in paste_lines), default=0)
        self._column_sel = (line1, col1, line2, max_new_col)
        self.update()

    # ── 绘制 ─────────────────────────────────────────────

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.Antialiasing, False)

        # 绘制列选区
        if self._column_sel is not None:
            self._paint_column_selection(painter)

        # 绘制额外光标
        if self._extra_cursors and self._cursor_visible:
            self._paint_extra_cursors(painter)

        painter.end()

    def _paint_extra_cursors(self, painter: QPainter) -> None:
        """绘制额外光标指示器"""
        for cursor in self._extra_cursors:
            rect = self.cursorRect(cursor)
            if rect.isValid():
                painter.fillRect(rect, QColor(100, 160, 255, 80))
                painter.setPen(QPen(QColor(100, 160, 255), 2))
                painter.drawLine(rect.topLeft(), rect.bottomLeft())

    def _paint_column_selection(self, painter: QPainter) -> None:
        """绘制矩形选区"""
        if self._column_sel is None:
            return
        line1, col1, line2, col2 = self._column_sel

        sel_color = QColor(100, 140, 220, 60)
        border_color = QColor(100, 160, 255, 120)

        for line in range(line1, line2 + 1):
            block = self.document().findBlockByNumber(line)
            if not block.isValid():
                continue
            line_text = block.text()
            if col1 >= len(line_text):
                continue
            end_col = min(col2, len(line_text))

            # 计算列像素位置
            start_pos = block.position() + col1
            end_pos = block.position() + end_col

            cursor_start = QTextCursor(self.document())
            cursor_start.setPosition(start_pos)
            rect_start = self.cursorRect(cursor_start)

            cursor_end = QTextCursor(self.document())
            cursor_end.setPosition(end_pos)
            rect_end = self.cursorRect(cursor_end)

            # 跨越两行的情况
            if rect_start.top() != rect_end.top():
                # 到行尾
                painter.fillRect(
                    QRect(rect_start.left(), rect_start.top(),
                          self.viewport().width() - rect_start.left(),
                          rect_start.height()),
                    sel_color
                )
            else:
                painter.fillRect(
                    QRect(rect_start.left(), rect_start.top(),
                          rect_end.left() - rect_start.left(),
                          rect_start.height()),
                    sel_color
                )

        # 边框
        if line1 <= line2 and col1 <= col2:
            block1 = self.document().findBlockByNumber(line1)
            block2 = self.document().findBlockByNumber(line2)
            if block1.isValid() and block2.isValid():
                p1 = self.cursorRect(QTextCursor(self.document()))
                p1_start = QTextCursor(self.document())
                p1_start.setPosition(block1.position() + min(col1, len(block1.text())))
                top_rect = self.cursorRect(p1_start)

                p2_start = QTextCursor(self.document())
                p2_start.setPosition(block2.position() + min(col2, len(block2.text())))
                bottom_rect = self.cursorRect(p2_start)

                pen = QPen(border_color, 1, Qt.DashLine)
                painter.setPen(pen)
                painter.drawRect(
                    QRect(top_rect.left(), top_rect.top(),
                          max(0, bottom_rect.right() - top_rect.left()),
                          bottom_rect.bottom() - top_rect.top() + bottom_rect.height())
                )

    def _blink_cursors(self) -> None:
        """光标闪烁"""
        if self._extra_cursors or self._column_sel is not None:
            self._cursor_visible = not self._cursor_visible
            self.update()

    # ── 公共接口 ──────────────────────────────────────────

    def clear_extra_cursors(self) -> None:
        self._extra_cursors.clear()
        self._column_sel = None
        self.update()

    def has_extra_cursors(self) -> bool:
        return bool(self._extra_cursors)

    def has_column_selection(self) -> bool:
        return self._column_sel is not None

    def get_column_selection_text(self) -> str | None:
        """获取列选区文本"""
        if self._column_sel is None:
            return None
        line1, col1, line2, col2 = self._column_sel
        doc = self.document()
        lines = []
        for line in range(line1, line2 + 1):
            block = doc.findBlockByNumber(line)
            if not block.isValid():
                continue
            line_text = block.text()
            if col1 >= len(line_text):
                lines.append("")
            else:
                lines.append(line_text[col1:min(col2, len(line_text))])
        return "\n".join(lines)
