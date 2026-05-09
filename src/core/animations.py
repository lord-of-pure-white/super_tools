"""动画工具 —— QPropertyAnimation 封装，提供淡入、滑动等微动效"""
from PySide6.QtCore import QPropertyAnimation, QEasingCurve, QPoint, QSize
from PySide6.QtWidgets import QWidget, QGraphicsOpacityEffect


def _ensure_opacity_effect(widget: QWidget) -> QGraphicsOpacityEffect:
    effect = widget.graphicsEffect()
    if not isinstance(effect, QGraphicsOpacityEffect):
        effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(effect)
        effect.setOpacity(1.0)
    return effect


def fade_in(widget: QWidget, duration: int = 250, target: float = 1.0) -> QPropertyAnimation:
    """淡入动画 —— 从透明到目标不透明度"""
    effect = _ensure_opacity_effect(widget)
    effect.setOpacity(0.0)
    widget.show()

    anim = QPropertyAnimation(effect, b"opacity")
    anim.setDuration(duration)
    anim.setStartValue(0.0)
    anim.setEndValue(target)
    anim.setEasingCurve(QEasingCurve.OutCubic)
    anim.start()
    return anim


def fade_out(widget: QWidget, duration: int = 200) -> QPropertyAnimation:
    """淡出动画 —— 从当前不透明度到完全透明"""
    effect = _ensure_opacity_effect(widget)

    anim = QPropertyAnimation(effect, b"opacity")
    anim.setDuration(duration)
    anim.setStartValue(float(effect.opacity()))
    anim.setEndValue(0.0)
    anim.setEasingCurve(QEasingCurve.InCubic)
    anim.finished.connect(widget.hide)
    anim.start()
    return anim


def slide_down(widget: QWidget, duration: int = 300, offset: int = 30) -> QPropertyAnimation:
    """从上方滑入 —— 配合 fade_in 使用效果更佳"""
    target_pos = widget.pos()
    start_pos = target_pos - QPoint(0, offset)
    widget.move(start_pos)

    anim = QPropertyAnimation(widget, b"pos")
    anim.setDuration(duration)
    anim.setStartValue(start_pos)
    anim.setEndValue(target_pos)
    anim.setEasingCurve(QEasingCurve.OutCubic)
    anim.start()
    return anim


def pop_in(widget: QWidget, duration: int = 280) -> QPropertyAnimation:
    """弹出动画 —— 组合缩放感（通过调整尺寸从 0.8 到 1.0）"""
    target_size = widget.size()
    start_size = QSize(int(target_size.width() * 0.8), int(target_size.height() * 0.8))
    widget.resize(start_size)

    # 居中调整
    delta = target_size - start_size
    target_pos = widget.pos()
    widget.move(target_pos.x() + delta.width() // 2, target_pos.y() + delta.height() // 2)

    anim_size = QPropertyAnimation(widget, b"size")
    anim_size.setDuration(duration)
    anim_size.setStartValue(start_size)
    anim_size.setEndValue(target_size)
    anim_size.setEasingCurve(QEasingCurve.OutBack)

    anim_pos = QPropertyAnimation(widget, b"pos")
    anim_pos.setDuration(duration)
    anim_pos.setStartValue(widget.pos())
    anim_pos.setEndValue(target_pos)
    anim_pos.setEasingCurve(QEasingCurve.OutBack)

    # 同时执行尺寸和位置动画
    anim_size.start()
    anim_pos.start()
    return anim_size


def smooth_show(widget: QWidget, duration: int = 280) -> None:
    """以淡入 + 轻微上滑的方式显示窗口"""
    fade_in(widget, duration)
    slide_down(widget, duration, offset=20)


class WidgetAnimation:
    """控件动画辅助类 —— 管理一个控件的入场动画"""

    def __init__(self, widget: QWidget):
        self._widget = widget
        self._anim: QPropertyAnimation | None = None

    def fade_in(self, duration: int = 250) -> QPropertyAnimation:
        self._anim = fade_in(self._widget, duration)
        return self._anim

    def fade_out(self, duration: int = 200) -> QPropertyAnimation:
        self._anim = fade_out(self._widget, duration)
        return self._anim

    def smooth_show(self, duration: int = 280) -> None:
        smooth_show(self._widget, duration)
