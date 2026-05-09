"""功能面板 —— 从悬浮球展开的网格功能菜单"""
from PySide6.QtCore import Qt, QPoint, Signal, QPropertyAnimation, QEasingCurve, QVariantAnimation, QTimer
from PySide6.QtGui import QPainter, QColor, QBrush, QPen, QFont, QMouseEvent, QPainterPath
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QGraphicsOpacityEffect, QApplication, QScrollArea, QFrame,
    QGridLayout, QSizePolicy,
)

from src.core.plugin_base import BasePlugin
from src.config.theme import Theme


class PluginButton(QPushButton):
    """单个插件按钮 —— 圆角卡片风格，带 hover/press 动画"""

    activated = Signal(str)

    def __init__(self, plugin_name: str, display_name: str, icon: str, parent=None):
        super().__init__(parent)
        self._plugin_name = plugin_name
        self._display_name = display_name
        self._icon = icon
        self._accent = Theme.plugin_accent(plugin_name)
        self._hover_t = 0.0    # 0=idle, 1=hovered
        self._press_t = 0.0    # 0=idle, 1=pressed
        self._pressed = False

        self.setFixedSize(100, 100)
        self.setCursor(Qt.PointingHandCursor)

        # hover 动画
        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(200)
        self._hover_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover_value)

        # press 动画
        self._press_anim = QVariantAnimation(self)
        self._press_anim.setDuration(150)
        self._press_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._press_anim.valueChanged.connect(self._on_press_value)

        self.clicked.connect(lambda: self.activated.emit(self._plugin_name))

    def _on_hover_value(self, v: float) -> None:
        self._hover_t = v
        self.update()

    def _on_press_value(self, v: float) -> None:
        self._press_t = v
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)

        r = 12

        # press 时整体缩小
        scale = 1.0 - self._press_t * 0.06
        offset = int((1.0 - scale) * self.width() / 2)
        painter.translate(offset, offset)
        painter.scale(scale, scale)
        w = self.width() - offset * 2
        h = self.height() - offset * 2

        # 卡片背景
        bg_path = QPainterPath()
        bg_path.addRoundedRect(2, 2, w - 4, h - 4, r, r)

        # hover 时背景变亮，上浮效果通过 translate 模拟
        hover_y_offset = int(self._hover_t * 3)
        bg_path.translate(0, -hover_y_offset)
        painter.save()
        painter.translate(0, -hover_y_offset)

        bg_r = int(44 + self._hover_t * 20)
        bg_g = int(47 + self._hover_t * 20)
        bg_b = int(54 + self._hover_t * 20)
        painter.fillPath(bg_path, QColor(bg_r, bg_g, bg_b, 210))

        # 边框
        br_r = int(60 + self._hover_t * (int(self._accent[1:3], 16) - 60))
        br_g = int(63 + self._hover_t * (int(self._accent[3:5], 16) - 63))
        br_b = int(70 + self._hover_t * (int(self._accent[5:7], 16) - 70))
        border_color = QColor(self._accent) if self._hover_t > 0.5 else QColor(br_r, br_g, br_b)
        painter.setPen(QPen(border_color, 1.5))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(3, 3, w - 6, h - 6, r, r)

        # 图标背景圆
        icon_cx = w // 2
        icon_cy = 28
        icon_r = 18
        icon_bg = QColor(self._accent)
        icon_bg.setAlpha(180)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(icon_bg))
        painter.drawEllipse(QPoint(icon_cx, icon_cy), icon_r, icon_r)

        # 图标文字
        painter.setFont(QFont(Theme.FONT_EMOJI, 16))
        painter.setPen(QColor(255, 255, 255, 240))
        painter.drawText(0, icon_cy - 12, w, 24, Qt.AlignCenter, self._icon)

        # 名称
        name_alpha = int(200 + self._hover_t * 55)
        painter.setFont(QFont(Theme.FONT_UI, 9))
        painter.setPen(QColor(name_alpha, name_alpha, name_alpha + 10))
        painter.drawText(4, 54, w - 8, 40, Qt.AlignHCenter | Qt.TextWordWrap, self._display_name)

        painter.restore()
        painter.end()

    def enterEvent(self, event) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(1.0)
        self._hover_anim.start()

    def leaveEvent(self, event) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self._pressed = True
            self._press_anim.stop()
            self._press_anim.setStartValue(self._press_t)
            self._press_anim.setEndValue(1.0)
            self._press_anim.start()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._pressed:
            self._pressed = False
            self._press_anim.stop()
            self._press_anim.setStartValue(self._press_t)
            self._press_anim.setEndValue(0.0)
            self._press_anim.start()
        super().mouseReleaseEvent(event)


class FunctionPanel(QWidget):
    """功能面板

    从悬浮球位置弹出，以网格布局展示所有插件。
    点击外部或失去焦点自动关闭。
    """

    plugin_activated = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._plugins: list[BasePlugin] = []

        self.setWindowFlags(
            Qt.WindowStaysOnTopHint
            | Qt.FramelessWindowHint
            | Qt.Tool
            | Qt.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)

        self._cols = 4
        self.setFixedSize(460, 400)

        self._opacity_effect = QGraphicsOpacityEffect(self)
        self._opacity_effect.setOpacity(0.0)
        self.setGraphicsEffect(self._opacity_effect)

        self._build_ui()

        # 入场动画定时器
        self._show_anim = QPropertyAnimation(self._opacity_effect, b"opacity")
        self._show_anim.setDuration(220)
        self._show_anim.setStartValue(0.0)
        self._show_anim.setEndValue(0.97)
        self._show_anim.setEasingCurve(QEasingCurve.OutCubic)

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 12)
        layout.setSpacing(6)

        # 标题栏
        header = QHBoxLayout()
        title = QLabel("SuperTools")
        title.setStyleSheet(f"color: {Theme.ACCENT_BLUE_LIGHT}; font-size: 15px; font-weight: bold; letter-spacing: 2px; background: transparent;")
        header.addWidget(title)
        header.addStretch()
        ver = QLabel("v1.0")
        ver.setStyleSheet(f"color: {Theme.TEXT_HINT}; font-size: 10px; background: transparent;")
        header.addWidget(ver)
        layout.addLayout(header)

        # 分割线
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet(f"color: {Theme.BORDER_LIGHT}; background: transparent;")
        sep.setFixedHeight(1)
        layout.addWidget(sep)

        layout.addSpacing(4)

        # 插件网格
        self._grid_widget = QWidget()
        self._grid_widget.setStyleSheet("background: transparent;")
        self._grid = QGridLayout(self._grid_widget)
        self._grid.setSpacing(8)
        self._grid.setContentsMargins(0, 0, 0, 0)

        layout.addWidget(self._grid_widget)
        layout.addStretch()

    def register_plugin(self, plugin: BasePlugin) -> None:
        self._plugins.append(plugin)
        idx = len(self._plugins) - 1
        row = idx // self._cols
        col = idx % self._cols

        btn = PluginButton(plugin.name, plugin.display_name, plugin.icon)
        btn.activated.connect(self._on_plugin_clicked)
        self._grid.addWidget(btn, row, col)

        total_rows = (len(self._plugins) + self._cols - 1) // self._cols
        panel_height = 80 + total_rows * 108 + 20
        panel_height = min(panel_height, 700)
        self.setFixedSize(460, panel_height)

    def _on_plugin_clicked(self, plugin_name: str) -> None:
        self.hide()
        self.plugin_activated.emit(plugin_name)

    def show_at(self, ball_geometry) -> None:
        screen = QApplication.primaryScreen()
        if not screen:
            return
        geo = screen.availableGeometry()

        ball_center = ball_geometry.center()
        panel_w = self.width()
        panel_h = self.height()

        # 判断屏幕左右
        if ball_center.x() > geo.center().x():
            x = ball_geometry.left() - panel_w - 8
        else:
            x = ball_geometry.right() + 8

        y = ball_center.y() - panel_h // 2
        y = max(geo.top(), min(y, geo.bottom() - panel_h))

        self.move(int(x), int(y))

        # 淡入动画
        self._opacity_effect.setOpacity(0.0)
        self.show()
        self._show_anim.stop()
        self._show_anim.start()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w, h = self.width(), self.height()
        r = 16

        # 面板背景
        bg = QPainterPath()
        bg.addRoundedRect(0, 0, w, h, r, r)
        painter.fillPath(bg, QColor(30, 31, 36, 240))

        # 边框
        painter.setPen(QPen(QColor(58, 60, 68, 160), 1))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(1, 1, w - 2, h - 2, r, r)

        painter.end()
