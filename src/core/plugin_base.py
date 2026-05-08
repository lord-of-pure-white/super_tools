"""插件基类 —— 所有功能工具的抽象接口"""
from abc import ABC, abstractmethod
from PySide6.QtWidgets import QWidget
from PySide6.QtGui import QIcon


class BasePlugin(ABC):
    """所有功能插件的基类

    每个插件实现以下接口：
    - name: 插件唯一标识
    - display_name: 面板上显示的名称
    - icon: 面板上显示的图标 (emoji字符)
    - activate(): 激活/启动插件
    - get_widget(): 返回插件的主窗口部件（可选复用）
    """

    name: str = ""
    display_name: str = ""
    icon: str = ""  # emoji or icon path

    def __init__(self, config: dict):
        self.config = config
        self._widget: QWidget | None = None

    @abstractmethod
    def activate(self) -> None:
        """激活插件 —— 打开或显示插件窗口"""
        ...

    def deactivate(self) -> None:
        """停用插件 —— 默认隐藏窗口"""
        if self._widget:
            self._widget.hide()

    def get_widget(self) -> QWidget | None:
        """返回插件主窗口，可复用以避免多次创建"""
        return self._widget

    def toggle(self) -> None:
        """切换插件显示/隐藏"""
        w = self.get_widget()
        if w is None:
            self.activate()
        elif w.isVisible():
            self.deactivate()
        else:
            w.show()
            w.raise_()
