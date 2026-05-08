"""批量启动插件 —— 一键启动多个程序"""
from PySide6.QtWidgets import QMainWindow

from src.core.plugin_base import BasePlugin
from src.plugins.batch_launcher.project_manager import ProjectManager


class LauncherWindow(QMainWindow):
    """批量启动主窗口"""

    def __init__(self, config: dict):
        super().__init__()
        self._config = config

        self.setWindowTitle("批量启动 - 万能工作台")
        self.setMinimumSize(750, 500)
        self.resize(900, 600)

        self.setStyleSheet("""
            QMainWindow { background: #1e1e22; }
        """)

        self._manager = ProjectManager()
        self.setCentralWidget(self._manager)


class BatchLauncherPlugin(BasePlugin):
    """批量启动插件"""

    name = "batch_launcher"
    display_name = "批量启动"
    icon = "🚀"

    def __init__(self, config: dict):
        super().__init__(config)
        self._window: LauncherWindow | None = None

    def activate(self) -> None:
        if self._window is None:
            self._window = LauncherWindow(self.config.get("batch_launcher", {}))
            self._widget = self._window
        self._window.show()
        self._window.raise_()
        self._window.activateWindow()
