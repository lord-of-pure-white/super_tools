"""悬浮球 —— 屏幕边缘可拖动的圆形按钮"""
from PySide6.QtCore import Qt, QPoint, QSize, QTimer, Signal, Property, QEasingCurve
from PySide6.QtGui import (
    QPainter, QColor, QBrush, QPen, QFont, QRadialGradient,
    QCursor, QAction, QMouseEvent,
)
from PySide6.QtWidgets import (
    QWidget, QMenu, QGraphicsOpacityEffect, QApplication,
)


class FloatingBall(QWidget):
    """屏幕边缘悬浮球

    特性：
    - 半透明圆形，吸附在屏幕右侧边缘
    - 可拖动改变吸附边
    - 点击展开功能面板
    - 右键菜单：设置、退出
    - 支持贴边隐藏（仅露出一小部分）
    """

    clicked = Signal()           # 点击事件 -> 展开功能面板
    double_clicked = Signal()    # 双击事件 -> 默认动作
    position_changed = Signal()  # 位置变化

    def __init__(self, config: dict):
        super().__init__()
        self._config = config
        self._size = config.get("size", 48)
        self._opacity = config.get("opacity", 0.85)
        self._edge_margin = config.get("edge_margin", 10)
        self._dock_to = config.get("dock_to", "right")

        # 窗口属性
        self.setWindowFlags(
            Qt.WindowStaysOnTopHint
            | Qt.FramelessWindowHint
            | Qt.Tool
            | Qt.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(self._size + 12, self._size + 12)  # padding for shadow

        # 状态
        self._dragging = False
        self._drag_start: QPoint | None = None
        self._hovered = False
        self._auto_hide_timer = QTimer(self)
        self._auto_hide_timer.setSingleShot(True)
        self._auto_hide_timer.setInterval(2000)
        self._auto_hide_timer.timeout.connect(self._auto_dock)

        # 动画
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)  # ~60fps
        self._anim_timer.timeout.connect(self._animate_step)
        self._anim_target: QPoint | None = None
        self._anim_start: QPoint | None = None
        self._anim_progress = 0.0
        self._anim_duration = 300  # ms

        # 透明度效果
        self._opacity_effect = QGraphicsOpacityEffect(self)
        self._opacity_effect.setOpacity(self._opacity)
        self.setGraphicsEffect(self._opacity_effect)

        # 右键菜单
        self._setup_context_menu()

        # 初始位置
        self._position_to_edge()

    def _setup_context_menu(self) -> None:
        """右键菜单"""
        self._menu = QMenu(self)
        self._menu.setStyleSheet("""
            QMenu {
                background: #2b2b2b;
                color: #e0e0e0;
                border: 1px solid #555;
                border-radius: 6px;
                padding: 4px;
            }
            QMenu::item {
                padding: 6px 24px;
                border-radius: 4px;
            }
            QMenu::item:selected {
                background: #4a4a4a;
            }
        """)

        settings_action = QAction("⚙  设置", self)
        settings_action.triggered.connect(self._on_settings)
        self._menu.addAction(settings_action)

        self._menu.addSeparator()

        quit_action = QAction("✕  退出", self)
        quit_action.triggered.connect(QApplication.instance().quit)
        self._menu.addAction(quit_action)

    def _on_settings(self) -> None:
        """打开设置（占位）"""
        pass

    def _position_to_edge(self) -> None:
        """将悬浮球定位到屏幕边缘"""
        screen = QApplication.primaryScreen()
        if not screen:
            return
        geo = screen.availableGeometry()

        x = geo.right() - self.width() - self._edge_margin if self._dock_to == "right" else geo.left() + self._edge_margin
        y = geo.center().y() - self.height() // 2
        self.move(x, y)

    def _auto_dock(self) -> None:
        """自动贴边"""
        screen = QApplication.primaryScreen()
        if not screen:
            return
        geo = screen.availableGeometry()
        current = self.geometry()
        cx = current.center().x()

        target_x = geo.right() - self.width() - self._edge_margin if cx > geo.center().x() else geo.left() + self._edge_margin
        self._dock_to = "right" if cx > geo.center().x() else "left"
        self._animate_to(QPoint(target_x, current.y()))

    def _animate_to(self, target: QPoint) -> None:
        """平滑动画移动到目标位置"""
        self._anim_target = target
        self._anim_start = self.pos()
        self._anim_progress = 0.0
        self._anim_timer.start()

    def _animate_step(self) -> None:
        """动画帧"""
        import math
        self._anim_progress += 16.0 / self._anim_duration
        if self._anim_progress >= 1.0:
            self._anim_progress = 1.0
            self._anim_timer.stop()
            self.move(self._anim_target)

        # ease-out 缓动
        t = 1 - (1 - self._anim_progress) ** 3
        x = int(self._anim_start.x() + (self._anim_target.x() - self._anim_start.x()) * t)
        y = int(self._anim_start.y() + (self._anim_target.y() - self._anim_start.y()) * t)
        self.move(x, y)

    # ------------------- 事件处理 -------------------

    def paintEvent(self, event) -> None:
        """绘制悬浮球"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        center = QPoint(self.width() // 2, self.height() // 2)
        radius = self._size // 2

        # 外发光（hover 时更强）
        glow_radius = radius + 6 if self._hovered else radius + 2
        glow = QRadialGradient(center, glow_radius)
        glow_color = QColor(100, 180, 255, 60) if self._hovered else QColor(100, 160, 220, 25)
        glow.setColorAt(0, glow_color)
        glow.setColorAt(1, QColor(0, 0, 0, 0))
        painter.setBrush(QBrush(glow))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(center, glow_radius, glow_radius)

        # 主体圆形
        body_grad = QRadialGradient(
            QPoint(center.x() - radius * 0.3, center.y() - radius * 0.3),
            radius * 1.2
        )
        body_grad.setColorAt(0, QColor(80, 160, 240))
        body_grad.setColorAt(0.7, QColor(50, 120, 200))
        body_grad.setColorAt(1, QColor(30, 80, 160))
        painter.setBrush(QBrush(body_grad))
        painter.setPen(QPen(QColor(60, 140, 220, 180), 2))
        painter.drawEllipse(center, radius, radius)

        # 菜单图标（三横线）
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(QColor(255, 255, 255, 220)))
        bar_w = 16
        bar_h = 2.5
        bar_spacing = 6
        for i in range(3):
            by = center.y() - bar_spacing + i * bar_spacing
            painter.drawRoundedRect(
                int(center.x() - bar_w / 2), int(by - bar_h / 2),
                bar_w, int(bar_h), 1, 1
            )

        painter.end()

    def enterEvent(self, event) -> None:
        """鼠标进入"""
        self._hovered = True
        self._opacity_effect.setOpacity(1.0)
        self._auto_hide_timer.stop()
        self.update()

    def leaveEvent(self, event) -> None:
        """鼠标离开"""
        self._hovered = False
        self._opacity_effect.setOpacity(self._opacity)
        self._auto_hide_timer.start()
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self._dragging = True
            self._drag_start = event.globalPosition().toPoint()
            self._auto_hide_timer.stop()
        elif event.button() == Qt.RightButton:
            self._menu.exec(event.globalPosition().toPoint())

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging and self._drag_start:
            delta = event.globalPosition().toPoint() - self._drag_start
            self.move(self.pos() + delta)
            self._drag_start = event.globalPosition().toPoint()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._dragging:
            self._dragging = False
            total_delta = (event.globalPosition().toPoint() - self._drag_start).manhattanLength() if self._drag_start else 0
            if total_delta < 5:
                self.clicked.emit()
            else:
                self._auto_dock()
            self._auto_hide_timer.start()
            self.position_changed.emit()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        self.double_clicked.emit()
