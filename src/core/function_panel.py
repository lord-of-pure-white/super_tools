"""功能面板 —— 从悬浮球展开的网格功能菜单"""
from PySide6.QtCore import Qt, QPoint, Signal, QPropertyAnimation
from PySide6.QtGui import QPainter, QColor, QBrush, QPen, QFont, QMouseEvent, QPainterPath
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QGraphicsOpacityEffect, QApplication, QScrollArea, QFrame,
    QGridLayout, QSizePolicy,
)

from src.core.plugin_base import BasePlugin


class PluginButton(QPushButton):
    """单个插件按钮 —— 圆角卡片风格"""

    activated = Signal(str)

    ICON_COLORS = {
        "screenshot":       "#ff8a65",
        "text_editor":      "#81c784",
        "quick_dirs":       "#ffd54f",
        "batch_launcher":   "#64b5f6",
        "text_generator":   "#ce93d8",
        "file_backup":      "#4db6ac",
        "file_processor":   "#ffb74d",
        "file_encoding":    "#90a4ae",
        "clipboard_manager":"#a1887f",
        "file_dedup":       "#ef5350",
        "screen_recorder":  "#ab47bc",
        "system_monitor":   "#26a69a",
        "disk_analyzer":    "#42a5f5",
    }

    def __init__(self, plugin_name: str, display_name: str, icon: str, parent=None):
        super().__init__(parent)
        self._plugin_name = plugin_name
        self._display_name = display_name
        self._icon = icon
        self._accent = self.ICON_COLORS.get(plugin_name, "#5a9fd4")
        self._hovered = False

        self.setFixedSize(100, 100)
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(lambda: self.activated.emit(self._plugin_name))

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        r = 12  # corner radius

        # 背景卡片
        if self._hovered:
            bg = QPainterPath()
            bg.addRoundedRect(2, 2, self.width() - 4, self.height() - 4, r, r)
            painter.fillPath(bg, QColor(60, 65, 75, 220))
            border_color = QColor(self._accent)
        else:
            bg = QPainterPath()
            bg.addRoundedRect(2, 2, self.width() - 4, self.height() - 4, r, r)
            painter.fillPath(bg, QColor(44, 47, 54, 200))
            border_color = QColor(60, 63, 70)

        # 边框
        painter.setPen(QPen(border_color, 1.5))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(3, 3, self.width() - 6, self.height() - 6, r, r)

        # 图标背景圆
        icon_cx = self.width() // 2
        icon_cy = 28
        icon_r = 18
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(QColor(self._accent).darker(130)))
        painter.drawEllipse(QPoint(icon_cx, icon_cy), icon_r, icon_r)

        # 图标文字
        painter.setFont(QFont("Segoe UI Emoji", 16))
        painter.setPen(QColor(255, 255, 255, 240))
        painter.drawText(0, icon_cy - 12, self.width(), 24, Qt.AlignCenter, self._icon)

        # 名称
        painter.setFont(QFont("Microsoft YaHei", 9))
        painter.setPen(QColor(200, 200, 210))
        painter.drawText(4, 54, self.width() - 8, 40, Qt.AlignHCenter | Qt.TextWordWrap, self._display_name)

        painter.end()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()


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
        self._opacity_effect.setOpacity(0.96)
        self.setGraphicsEffect(self._opacity_effect)

        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 12)
        layout.setSpacing(6)

        # 标题栏
        header = QHBoxLayout()
        title = QLabel("SuperTools")
        title.setStyleSheet("color: #a0d0ff; font-size: 15px; font-weight: bold; letter-spacing: 2px;")
        header.addWidget(title)
        header.addStretch()
        ver = QLabel("v1.0")
        ver.setStyleSheet("color: #555; font-size: 10px;")
        header.addWidget(ver)
        layout.addLayout(header)

        # 分割线
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("color: #3a3a3e;")
        sep.setFixedHeight(1)
        layout.addWidget(sep)

        layout.addSpacing(4)

        # 插件网格
        self._grid_widget = QWidget()
        self._grid = QGridLayout(self._grid_widget)
        self._grid.setSpacing(8)
        self._grid.setContentsMargins(0, 0, 0, 0)

        layout.addWidget(self._grid_widget)
        layout.addStretch()

    def register_plugin(self, plugin: BasePlugin) -> None:
        """注册插件到面板，自动排列到网格"""
        self._plugins.append(plugin)
        idx = len(self._plugins) - 1
        row = idx // self._cols
        col = idx % self._cols

        btn = PluginButton(plugin.name, plugin.display_name, plugin.icon)
        btn.activated.connect(self._on_plugin_clicked)
        self._grid.addWidget(btn, row, col)

        # 根据插件数量动态调整面板大小
        total_rows = (len(self._plugins) + self._cols - 1) // self._cols
        panel_height = 80 + total_rows * 108 + 20
        panel_height = min(panel_height, 700)  # 上限
        self.setFixedSize(460, panel_height)

    def _on_plugin_clicked(self, plugin_name: str) -> None:
        self.hide()
        self.plugin_activated.emit(plugin_name)

    def show_at(self, ball_geometry) -> None:
        """在悬浮球旁边显示面板"""
        screen = QApplication.primaryS