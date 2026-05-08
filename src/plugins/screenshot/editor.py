"""截图编辑器 —— 完整标注工具

支持的标注类型：
- 矩形框 (Rectangle)
- 圆形/椭圆 (Ellipse)
- 箭头 (Arrow)
- 画笔/自由绘制 (Pen)
- 文字 (Text)
- 马赛克 (Mosaic)
- 序号标注 (StepNumber)
- 撤销/重做
"""

import math
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any

from PySide6.QtCore import (
    Qt, QPoint, QPointF, QRect, QRectF, QSize, QLineF,
    Signal, QTimer,
)
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QImage, QPixmap,
    QPainterPath, QFontMetrics, QMouseEvent, QKeyEvent, QWheelEvent,
    QCursor, QPolygon, QAction,
)
from PySide6.QtWidgets import (
    QWidget, QApplication, QToolBar, QPushButton, QColorDialog,
    QSpinBox, QLabel, QHBoxLayout, QVBoxLayout, QSizePolicy,
    QFontComboBox,
)

from src.plugins.screenshot.ocr_engine import OCREngine


# ------------------- 数据模型 -------------------

class ToolType(Enum):
    NONE = auto()
    RECT = auto()
    ELLIPSE = auto()
    ARROW = auto()
    PEN = auto()
    TEXT = auto()
    MOSAIC = auto()
    STEP_NUMBER = auto()
    MOVE = auto()
    OCR_REGION = auto()


@dataclass
class Annotation:
    """一条标注记录"""
    tool: ToolType
    color: QColor = field(default_factory=lambda: QColor(255, 60, 60))
    line_width: int = 2
    points: list[QPoint] = field(default_factory=list)
    text: str = ""
    font_size: int = 16
    completed: bool = False

    def bounding_rect(self) -> QRect:
        if not self.points:
            return QRect()
        if len(self.points) == 1:
            return QRect(self.points[0], QSize(1, 1))
        x_vals = [p.x() for p in self.points]
        y_vals = [p.y() for p in self.points]
        return QRect(
            min(x_vals), min(y_vals),
            max(x_vals) - min(x_vals) + 1,
            max(y_vals) - min(y_vals) + 1,
        )


# ------------------- 工具栏 -------------------

class EditorToolbar(QWidget):
    """截图编辑工具栏"""

    tool_changed = Signal(ToolType)
    color_changed = Signal(QColor)
    width_changed = Signal(int)
    font_changed = Signal(QFont)
    undo_requested = Signal()
    redo_requested = Signal()
    ocr_requested = Signal()
    save_requested = Signal()
    copy_requested = Signal()
    pin_requested = Signal()
    cancel_requested = Signal()
    save_dir_requested = Signal()

    TOOLS = [
        (ToolType.RECT, "⬜", "矩形框 — 拖拽绘制矩形标注高亮"),
        (ToolType.ELLIPSE, "⭕", "椭圆 — 拖拽绘制圆形/椭圆标注"),
        (ToolType.ARROW, "➡", "箭头 — 从起点拖到终点绘制箭头"),
        (ToolType.PEN, "✏", "画笔 — 自由手绘线条"),
        (ToolType.TEXT, "T", "文字 — 点击放置文字，输入后点击别处确认"),
        (ToolType.MOSAIC, "🔲", "马赛克 — 拖拽区域打码模糊"),
        (ToolType.STEP_NUMBER, "①", "序号 — 点击放置递增编号圆圈"),
        (ToolType.MOVE, "↕", "移动 — 点击标注并拖动调整位置"),
        (ToolType.OCR_REGION, "🔍", "OCR识别 — 拖拽框选区域进行文字识别"),
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_tool = ToolType.NONE
        self._current_color = QColor(255, 60, 60)
        self._current_width = 3
        self._text_font = QFont("Microsoft YaHei", 16)

        self.setFixedHeight(44)
        self.setStyleSheet("""
            EditorToolbar {
                background: #2a2a2e;
                border-bottom: 1px solid #444;
            }
            QToolTip {
                background: #333338;
                color: #e0e0e0;
                border: 1px solid #5a5a5e;
                border-radius: 4px;
                padding: 5px 9px;
                font-size: 12px;
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(4)

        # 工具按钮
        for tool, icon, tip in self.TOOLS:
            btn = QPushButton(icon)
            btn.setToolTip(tip)
            btn.setFixedSize(34, 34)
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet(self._btn_style())
            btn.clicked.connect(lambda checked, t=tool:
                self._select_tool(t) if checked else self._deselect())
            layout.addWidget(btn)
            self.__dict__[f"_btn_{tool.name}"] = btn

        layout.addSpacing(8)

        # 颜色按钮
        color_btn = QPushButton()
        color_btn.setFixedSize(30, 30)
        color_btn.setCursor(Qt.PointingHandCursor)
        color_btn.setToolTip("颜色 — 标注线条/文字颜色")
        color_btn.setStyleSheet(self._color_btn_style(self._current_color))
        color_btn.clicked.connect(self._pick_color)
        layout.addWidget(color_btn)
        self._color_btn = color_btn

        # 字体选择（常驻，TEXT 模式启用，否则禁用变灰）
        self._font_combo = QFontComboBox()
        self._font_combo.setCurrentFont(self._text_font)
        self._font_combo.setFixedWidth(105)
        self._font_combo.setMaxVisibleItems(12)
        self._font_combo.setToolTip("字体 (TEXT 模式下可用)")
        self._font_combo.setEnabled(False)
        self._font_combo.setStyleSheet("""
            QFontComboBox {
                background: #2e2e32; color: #aaa; border: 1px solid #444;
                border-radius: 4px; padding: 2px 6px; font-size: 12px;
            }
            QFontComboBox:enabled { color: #ddd; border-color: #555; }
            QFontComboBox::drop-down {
                width: 18px; border: none; border-left: 1px solid #444;
            }
            QFontComboBox::down-arrow { width: 8px; height: 8px; }
            QFontComboBox QAbstractItemView {
                background: #2a2a2e; color: #ddd;
                selection-background-color: #4a6fbf;
                border: 1px solid #555; outline: none;
                padding: 2px;
            }
        """)
        self._font_combo.currentFontChanged.connect(self._on_font_changed)
        layout.addWidget(self._font_combo)

        # 字号标签 + 字号 / 线宽 调节
        self._size_label = QLabel("px")
        self._size_label.setFixedWidth(18)
        self._size_label.setStyleSheet("color: #777; font-size: 11px; background: transparent; border: none;")
        layout.addWidget(self._size_label)

        self._width_spin = QSpinBox()
        self._width_spin.setRange(1, 20)
        self._width_spin.setValue(self._current_width)
        self._width_spin.setFixedWidth(56)
        self._width_spin.setToolTip("线条粗细 (1-20px)")
        self._width_spin.setStyleSheet("""
            QSpinBox {
                background: #2e2e32; color: #ddd; border: 1px solid #555;
                border-radius: 4px; padding: 2px 4px; font-size: 13px;
            }
            QSpinBox::up-button, QSpinBox::down-button { width: 16px; }
        """)
        self._width_spin.valueChanged.connect(self._on_width_changed)
        layout.addWidget(self._width_spin)

        layout.addStretch()

        # OCR按钮
        ocr_btn = QPushButton("OCR")
        ocr_btn.setFixedHeight(30)
        ocr_btn.setCursor(Qt.PointingHandCursor)
        ocr_btn.setToolTip("文字识别 — 识别截图中的中文/英文")
        ocr_btn.setStyleSheet(self._action_btn_style("#5a9fd4"))
        ocr_btn.clicked.connect(self.ocr_requested.emit)
        layout.addWidget(ocr_btn)

        # 撤销/重做
        tips = ["撤销 (Ctrl+Z) — 撤销上一步标注", "重做 — 恢复被撤销的标注"]
        for i, (text, signal) in enumerate([("↩", self.undo_requested), ("↪", self.redo_requested)]):
            btn = QPushButton(text)
            btn.setFixedSize(32, 30)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip(tips[i])
            btn.setStyleSheet(self._action_btn_style("#666"))
            btn.clicked.connect(signal.emit)
            layout.addWidget(btn)

        layout.addSpacing(8)

        # 保存文件夹
        folder_btn = QPushButton("📁")
        folder_btn.setFixedSize(32, 30)
        folder_btn.setCursor(Qt.PointingHandCursor)
        folder_btn.setToolTip("设置截图保存文件夹")
        folder_btn.setStyleSheet(self._action_btn_style("#888"))
        folder_btn.clicked.connect(self.save_dir_requested.emit)
        layout.addWidget(folder_btn)

        # 完成/复制/置顶/取消
        action_defs = [
            ("Save", "#4caf50", self.save_requested, "保存到文件 (Ctrl+S)"),
            ("Copy", "#5a9fd4", self.copy_requested, "复制到剪贴板 (Ctrl+C)"),
            ("Pin", "#e8a040", self.pin_requested, "置顶显示 — 截图悬浮在屏幕最前 (Ctrl+P)"),
            ("Cancel", "#e05555", self.cancel_requested, "取消截图 (Esc)"),
        ]
        for text, style_color, signal, tip in action_defs:
            btn = QPushButton(text)
            btn.setFixedHeight(30)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip(tip)
            btn.setStyleSheet(self._action_btn_style(style_color))
            btn.clicked.connect(signal.emit)
            layout.addWidget(btn)

        # 初始化：无工具选中（拖拽模式）
        self._deselect()

    def _select_tool(self, tool: ToolType) -> None:
        self._current_tool = tool
        for t, _, _ in self.TOOLS:
            btn = self.__dict__.get(f"_btn_{t.name}")
            if btn:
                btn.setChecked(t == tool)
        if tool == ToolType.TEXT:
            self._font_combo.setEnabled(True)
            self._width_spin.setRange(8, 72)
            self._width_spin.setValue(self._text_font.pointSize())
            self._width_spin.setToolTip("字号 (8-72pt)")
            self._size_label.setText("pt")
            self._color_btn.setToolTip("文字颜色")
        else:
            self._font_combo.setEnabled(False)
            self._width_spin.setRange(1, 20)
            self._width_spin.setValue(self._current_width)
            self._width_spin.setToolTip("线条粗细 (1-20px)")
            self._size_label.setText("px")
            self._color_btn.setToolTip("颜色")
        self.tool_changed.emit(tool)

    def _deselect(self) -> None:
        self._current_tool = ToolType.NONE
        for t, _, _ in self.TOOLS:
            btn = self.__dict__.get(f"_btn_{t.name}")
            if btn:
                btn.setChecked(False)
        self._font_combo.setEnabled(False)
        self._size_label.setText("px")
        self.tool_changed.emit(ToolType.NONE)

    def _pick_color(self) -> None:
        dlg = QColorDialog(self._current_color, self)
        dlg.setStyleSheet("""
            QColorDialog { background: #2a2a2e; color: #ddd; }
            QPushButton { background: #3a3a3e; color: #ddd; border: 1px solid #555;
                border-radius: 4px; padding: 4px 12px; }
            QPushButton:hover { background: #4a4a4e; }
        """)
        if dlg.exec() == QColorDialog.Accepted:
            color = dlg.currentColor()
            self._current_color = color
            self._color_btn.setStyleSheet(self._color_btn_style(color))
            self.color_changed.emit(color)

    def _on_width_changed(self, w: int) -> None:
        if self._current_tool == ToolType.TEXT:
            self._text_font.setPointSize(w)
            self.font_changed.emit(self._text_font)
        else:
            self._current_width = w
            self.width_changed.emit(w)

    def _on_font_changed(self, font: QFont) -> None:
        self._text_font.setFamily(font.family())
        self.font_changed.emit(self._text_font)

    @property
    def current_tool(self) -> ToolType:
        return self._current_tool

    @property
    def current_color(self) -> QColor:
        return self._current_color

    @property
    def current_width(self) -> int:
        return self._current_width

    def _btn_style(self) -> str:
        return """
            QPushButton {
                background: #3a3a3e; color: #ccc; border: 1px solid #555;
                border-radius: 6px; font-size: 16px;
            }
            QPushButton:hover { background: #4a4a4e; }
            QPushButton:checked { background: #5a7fbf; border-color: #7a9fdf; color: #fff; }
        """

    def _color_btn_style(self, color: QColor) -> str:
        lighter = color.lighter(130).name()
        return f"""
            QPushButton {{
                background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
                    stop:0 {lighter}, stop:1 {color.name()});
                border: 2px solid #666; border-radius: 15px;
            }}
            QPushButton:hover {{ border-color: #aaa; }}
            QPushButton:hover {{ border-color: #fff; }}
        """

    def _action_btn_style(self, accent: str) -> str:
        return f"""
            QPushButton {{
                background: #3a3a3e; color: #ddd; border: 1px solid #555;
                border-radius: 6px; padding: 4px 10px; font-size: 13px;
            }}
            QPushButton:hover {{ background: {accent}; color: #fff; }}
        """


# ------------------- 编辑画布 -------------------

class EditorCanvas(QWidget):
    """截图标注画布"""
    ocr_region_selected = Signal(QRect)

    def __init__(self, pixmap: QPixmap, parent=None):
        super().__init__(parent)
        self._original_pixmap = pixmap
        self._annotations: list[Annotation] = []
        self._undo_stack: list[Annotation] = []
        self._current_annotation: Annotation | None = None
        self._drawing = False
        self._tool: ToolType = ToolType.NONE
        self._color: QColor = QColor(255, 60, 60)
        self._line_width: int = 3
        self._step_counter: int = 1
        self._text_input_active = False
        self._text_edit_pos: QPoint | None = None
        self._text_edit_str: str = ""
        self._mouse_pos = QPoint()
        self._selected_indices: set[int] = set()
        self._moving = False
        self._move_start = QPoint()
        self._box_selecting = False
        self._box_start = QPoint()
        self._ocr_running = False

        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_InputMethodEnabled, True)

    def set_ocr_running(self, running: bool) -> None:
        self._ocr_running = running
        self.update()

    def set_text_font(self, font: QFont) -> None:
        self.__text_font = QFont(font)
        self.update()

    def _text_font(self) -> QFont:
        return getattr(self, '_EditorCanvas__text_font', QFont("Microsoft YaHei", 16))

    # ------------------- 属性设置 -------------------

    def set_tool(self, tool: ToolType) -> None:
        self._tool = tool
        self._selected_indices.clear()
        self._moving = False
        self._box_selecting = False
        if tool == ToolType.NONE:
            self.setCursor(Qt.OpenHandCursor)
        elif tool == ToolType.TEXT:
            self.setCursor(Qt.IBeamCursor)
        elif tool == ToolType.MOVE:
            self.setCursor(Qt.OpenHandCursor)
        else:
            self.setCursor(Qt.CrossCursor)
        self.update()

    def set_color(self, color: QColor) -> None:
        self._color = color

    def set_line_width(self, w: int) -> None:
        self._line_width = w

    def undo(self) -> None:
        if self._annotations:
            self._undo_stack.append(self._annotations.pop())
            self.update()

    def redo(self) -> None:
        if self._undo_stack:
            self._annotations.append(self._undo_stack.pop())
            self.update()

    def get_result_pixmap(self) -> QPixmap:
        """渲染标注到图片上，返回最终图片（annotation coords scaled to output logical size）"""
        result = QPixmap(self._original_pixmap)
        painter = QPainter(result)
        painter.setRenderHint(QPainter.Antialiasing)
        dpr = result.devicePixelRatioF() or 1.0
        logical_w = result.width() / dpr
        logical_h = result.height() / dpr
        sx = logical_w / max(self.width(), 1)
        sy = logical_h / max(self.height(), 1)
        painter.scale(sx, sy)
        for ann in self._annotations:
            self._draw_annotation(painter, ann)
        painter.end()
        return result

    # ------------------- 绘制 -------------------

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)

        # Draw original pixmap scaled to fill widget in a single step
        painter.drawPixmap(self.rect(), self._original_pixmap)

        # Annotations in widget coords — draw directly, no scale transform needed
        if self._current_annotation and not self._current_annotation.completed:
            painter.fillRect(self.rect(), QColor(0, 0, 0, 30))

        for i, ann in enumerate(self._annotations):
            self._draw_annotation(painter, ann)
            if self._tool == ToolType.MOVE and i in self._selected_indices:
                r = ann.bounding_rect().adjusted(-4, -4, 4, 4)
                pen = QPen(QColor(80, 180, 255), 2, Qt.DashLine)
                painter.setPen(pen)
                painter.setBrush(Qt.NoBrush)
                painter.drawRect(r)

        if self._current_annotation and (self._drawing or self._box_selecting):
            self._draw_annotation(painter, self._current_annotation)

        if self._text_input_active and self._text_edit_pos:
            text = self._text_edit_str + "|"
            painter.setFont(self._text_font())
            painter.setPen(QPen(self._color))
            painter.drawText(self._text_edit_pos, text)

        if self._ocr_running:
            # Small corner badge — doesn't block editing
            badge = QRect(self.width() - 160, 8, 152, 30)
            painter.fillRect(badge, QColor(40, 40, 50, 220))
            painter.setPen(QPen(QColor(80, 80, 90)))
            painter.drawRoundedRect(badge, 6, 6)
            painter.setFont(QFont("Microsoft YaHei", 11))
            painter.setPen(QPen(QColor(180, 200, 255)))
            painter.drawText(badge, Qt.AlignCenter, "⏳ OCR 识别中...")

        painter.end()

    def _draw_annotation(self, painter: QPainter, ann: Annotation) -> None:
        """绘制单条标注"""
        if ann.tool == ToolType.RECT:
            self._draw_rect(painter, ann)
        elif ann.tool == ToolType.ELLIPSE:
            self._draw_ellipse(painter, ann)
        elif ann.tool == ToolType.ARROW:
            self._draw_arrow(painter, ann)
        elif ann.tool == ToolType.PEN:
            self._draw_pen(painter, ann)
        elif ann.tool == ToolType.TEXT:
            self._draw_text(painter, ann)
        elif ann.tool == ToolType.MOSAIC:
            self._draw_mosaic(painter, ann)
        elif ann.tool == ToolType.STEP_NUMBER:
            self._draw_step_number(painter, ann)

    def _draw_rect(self, painter: QPainter, ann: Annotation) -> None:
        if len(ann.points) < 2:
            return
        rect = QRect(ann.points[0], ann.points[1]).normalized()
        pen = QPen(ann.color, ann.line_width, Qt.SolidLine, Qt.RoundCap)
        painter.setPen(pen)
        fill = QColor(ann.color)
        fill.setAlpha(35)
        painter.setBrush(QBrush(fill))
        painter.drawRoundedRect(rect, 4, 4)

    def _draw_ellipse(self, painter: QPainter, ann: Annotation) -> None:
        if len(ann.points) < 2:
            return
        rect = QRect(ann.points[0], ann.points[1]).normalized()
        pen = QPen(ann.color, ann.line_width)
        painter.setPen(pen)
        fill = QColor(ann.color)
        fill.setAlpha(35)
        painter.setBrush(QBrush(fill))
        painter.drawEllipse(rect)

    def _draw_arrow(self, painter: QPainter, ann: Annotation) -> None:
        if len(ann.points) < 2:
            return
        p1 = ann.points[0]
        p2 = ann.points[1]
        pen = QPen(ann.color, ann.line_width, Qt.SolidLine, Qt.RoundCap)
        painter.setPen(pen)

        line = QLineF(QPointF(p1), QPointF(p2))
        painter.drawLine(line)

        # 箭头三角形
        angle = math.atan2(-line.dy(), line.dx())
        arrow_len = 12 + ann.line_width * 2
        arrow_angle = math.pi / 7
        points = [
            p2,
            QPoint(
                int(p2.x() - arrow_len * math.cos(angle - arrow_angle)),
                int(p2.y() + arrow_len * math.sin(angle - arrow_angle)),
            ),
            QPoint(
                int(p2.x() - arrow_len * math.cos(angle + arrow_angle)),
                int(p2.y() + arrow_len * math.sin(angle + arrow_angle)),
            ),
        ]
        painter.setBrush(QBrush(ann.color))
        painter.drawPolygon(QPolygon(points))

    def _draw_pen(self, painter: QPainter, ann: Annotation) -> None:
        if len(ann.points) < 2:
            return
        path = QPainterPath()
        path.moveTo(QPointF(ann.points[0]))
        for p in ann.points[1:]:
            path.lineTo(QPointF(p))
        pen = QPen(ann.color, ann.line_width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(path)

    def _draw_text(self, painter: QPainter, ann: Annotation) -> None:
        if not ann.text or len(ann.points) < 1:
            return
        painter.setFont(QFont("Microsoft YaHei", ann.font_size))
        painter.setPen(QPen(ann.color))
        painter.drawText(ann.points[0], ann.text)

    def _draw_mosaic(self, painter: QPainter, ann: Annotation) -> None:
        if len(ann.points) < 2:
            return
        rect = QRect(ann.points[0], ann.points[1]).normalized()
        m_size = max(6, ann.line_width * 2)
        for x in range(rect.left(), rect.right(), m_size):
            for y in range(rect.top(), rect.bottom(), m_size):
                r = QRect(x, y, m_size, m_size).intersected(rect)
                if r.isEmpty():
                    continue
                shade = (x * 7 + y * 13) % 255
                c = QColor(shade, shade, shade, 200)
                painter.fillRect(r, c)

    def _draw_step_number(self, painter: QPainter, ann: Annotation) -> None:
        if len(ann.points) < 1:
            return
        pos = ann.points[0]
        r = ann.line_width * 5
        # 圆形背景
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(ann.color))
        painter.drawEllipse(pos, r, r)
        # 数字
        painter.setPen(QPen(Qt.white))
        font = QFont("Arial", r, QFont.Bold)
        painter.setFont(font)
        painter.drawText(QRect(pos.x() - r, pos.y() - r, r * 2, r * 2),
                         Qt.AlignCenter, str(ann.text))

    # ------------------- 鼠标事件 -------------------

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.LeftButton:
            return

        if self._tool == ToolType.NONE:
            event.ignore()  # let parent CanvasWindow drag the window
            return

        pos = event.position().toPoint()

        if self._tool == ToolType.OCR_REGION:
            self._drawing = True
            self._current_annotation = Annotation(
                tool=ToolType.RECT, color=QColor(80, 180, 255),
                line_width=2, points=[pos],
            )
            self._current_annotation.points.append(pos)
            return

        if self._tool == ToolType.MOVE:
            self._start_move(pos)
            return

        if self._tool == ToolType.TEXT:
            self._start_text(pos)
            return

        if self._tool == ToolType.STEP_NUMBER:
            self._finish_step_number(pos)
            return

        self._drawing = True
        self._current_annotation = Annotation(
            tool=self._tool, color=self._color,
            line_width=self._line_width, points=[pos],
        )
        if self._tool == ToolType.PEN:
            self._current_annotation.points.append(pos)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._tool == ToolType.NONE:
            event.ignore()
            return
        pos = event.position().toPoint()
        self._mouse_pos = pos

        if self._box_selecting and self._current_annotation:
            self._current_annotation.points[-1] = pos
            self.update()
            return

        if self._moving and self._selected_indices:
            delta = pos - self._move_start
            for si in self._selected_indices:
                ann = self._annotations[si]
                ann.points = [p + delta for p in ann.points]
            self._move_start = pos
            self.update()
            return

        if self._drawing and self._current_annotation:
            if self._tool == ToolType.PEN:
                self._current_annotation.points.append(pos)
            elif len(self._current_annotation.points) == 1:
                self._current_annotation.points.append(pos)
            else:
                self._current_annotation.points[1] = pos
            self.update()
            return

        # MOVE mode: update cursor based on hover
        if self._tool == ToolType.MOVE and not self._box_selecting:
            idx = self._hit_test(pos)
            self.setCursor(Qt.ClosedHandCursor if idx >= 0 else Qt.OpenHandCursor)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._tool == ToolType.NONE:
            event.ignore()
            return
        if self._tool == ToolType.OCR_REGION and self._drawing and self._current_annotation:
            self._drawing = False
            rect = QRect(self._current_annotation.points[0],
                         self._current_annotation.points[-1]).normalized()
            self._current_annotation = None
            if rect.width() > 4 and rect.height() > 4:
                self.ocr_region_selected.emit(rect)
            self.set_tool(ToolType.NONE)
            self.update()
            return
        if self._box_selecting:
            self._box_selecting = False
            if self._current_annotation and len(self._current_annotation.points) >= 2:
                sel = QRect(self._current_annotation.points[0],
                            self._current_annotation.points[-1]).normalized()
                self._selected_indices.clear()
                for i, ann in enumerate(self._annotations):
                    if sel.intersects(ann.bounding_rect()):
                        self._selected_indices.add(i)
            self._current_annotation = None
            self.update()
            return

        if self._moving:
            self._moving = False
            self._undo_stack.clear()
            return

        if not self._drawing or not self._current_annotation:
            return
        self._drawing = False
        self._current_annotation.completed = True
        rect = self._current_annotation.bounding_rect()
        if rect.width() > 3 or rect.height() > 3:
            self._annotations.append(self._current_annotation)
            self._undo_stack.clear()
        self._current_annotation = None
        self.update()

    def _start_text(self, pos: QPoint) -> None:
        if self._text_input_active:
            if self._text_edit_str:
                ann = Annotation(
                    tool=ToolType.TEXT, color=self._color,
                    line_width=self._line_width, points=[self._text_edit_pos],
                    text=self._text_edit_str,
                    font_size=self._text_font().pointSize(),
                    completed=True,
                )
                self._annotations.append(ann)
                self._undo_stack.clear()
            self._text_input_active = False
            self._text_edit_str = ""
            self._text_edit_pos = None
            self.update()
            return
        self._text_input_active = True
        self._text_edit_pos = pos
        self._text_edit_str = ""
        self.update()

    def _finish_step_number(self, pos: QPoint) -> None:
        ann = Annotation(
            tool=ToolType.STEP_NUMBER, color=self._color,
            line_width=self._line_width, points=[pos],
            text=str(self._step_counter), completed=True,
        )
        self._step_counter += 1
        self._annotations.append(ann)
        self._undo_stack.clear()
        self.update()

    def _hit_test(self, pos: QPoint) -> int:
        for i in reversed(range(len(self._annotations))):
            r = self._annotations[i].bounding_rect().adjusted(-6, -6, 6, 6)
            if r.contains(pos):
                return i
        return -1

    def _start_move(self, pos: QPoint) -> None:
        idx = self._hit_test(pos)
        if idx >= 0:
            if idx not in self._selected_indices:
                self._selected_indices = {idx}
            self._moving = True
            self._move_start = pos
            self.setCursor(Qt.ClosedHandCursor)
            self.update()
        else:
            # Click on empty area → start box-select, clear previous selection
            self._selected_indices.clear()
            self._box_selecting = True
            self._box_start = pos
            self._current_annotation = Annotation(
                tool=ToolType.RECT, color=QColor(80, 180, 255),
                line_width=1, points=[pos],
            )
            self._current_annotation.points.append(pos)
            self.update()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not self._text_input_active:
            super().keyPressEvent(event)
            return
        key = event.key()
        if key == Qt.Key_Return or key == Qt.Key_Enter:
            self._start_text(QPoint())
        elif key == Qt.Key_Escape:
            self._text_input_active = False
            self._text_edit_str = ""
