"""万能工作台 —— 主入口"""
import sys
from pathlib import Path

SRC_DIR = Path(__file__).parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QMenu, QStyle
from PySide6.QtGui import QIcon, QAction

from src.config.settings import load_config
from src.config.theme import Theme
from src.core.floating_ball import FloatingBall
from src.core.function_panel import FunctionPanel

from src.plugins.screenshot.screenshot_tool import ScreenshotPlugin
from src.plugins.text_editor.editor_window import TextEditorPlugin
from src.plugins.quick_dirs.quick_dirs_tool import QuickDirsPlugin
from src.plugins.batch_launcher.launcher_window import BatchLauncherPlugin
from src.plugins.text_generator.text_generator import TextGeneratorPlugin
from src.plugins.file_backup.file_backup import FileBackupPlugin
from src.plugins.file_processor.file_processor import FileProcessorPlugin
from src.plugins.file_encoding.encoding_tool import FileEncodingPlugin
from src.plugins.clipboard_manager.clipboard_manager import ClipboardPlugin
from src.plugins.file_dedup.file_dedup import FileDedupPlugin
from src.plugins.screen_recorder.screen_recorder import ScreenRecorderPlugin
from src.plugins.system_monitor.system_monitor import SystemMonitorPlugin
from src.plugins.disk_analyzer.disk_analyzer import DiskAnalyzerPlugin


class WorkstationApp:
    def __init__(self):
        self._app = QApplication(sys.argv)
        self._app.setApplicationName("万能工作台")
        self._app.setQuitOnLastWindowClosed(False)
        self._app.setStyleSheet(Theme.get_global_stylesheet())

        self._config = load_config()
        self._plugins = {}
        self._init_plugins()

        self._ball = FloatingBall(self._config.get("floating_ball", {}))
        self._ball.clicked.connect(self._toggle_panel)

        self._panel = FunctionPanel()
        self._panel.plugin_activated.connect(self._activate_plugin)

        for plugin in self._plugins.values():
            self._panel.register_plugin(plugin)

        self._tray = self._setup_tray()
        self._ball.show()

    def _init_plugins(self):
        self._plugins["screenshot"] = ScreenshotPlugin(self._config.get("screenshot", {}))
        self._plugins["text_editor"] = TextEditorPlugin(self._config)
        self._plugins["quick_dirs"] = QuickDirsPlugin(self._config.get("quick_dirs", {}))
        self._plugins["batch_launcher"] = BatchLauncherPlugin(self._config)
        self._plugins["text_generator"] = TextGeneratorPlugin(self._config.get("text_generator", {}))
        self._plugins["file_backup"] = FileBackupPlugin(self._config.get("file_backup", {}))
        self._plugins["file_processor"] = FileProcessorPlugin(self._config.get("file_processor", {}))
        self._plugins["file_encoding"] = FileEncodingPlugin(self._config.get("file_encoding", {}))
        self._plugins["clipboard_manager"] = ClipboardPlugin(self._config.get("clipboard_manager", {}))
        self._plugins["file_dedup"] = FileDedupPlugin(self._config.get("file_dedup", {}))
        self._plugins["screen_recorder"] = ScreenRecorderPlugin(self._config.get("screen_recorder", {}))
        self._plugins["system_monitor"] = SystemMonitorPlugin(self._config.get("system_monitor", {}))
        self._plugins["disk_analyzer"] = DiskAnalyzerPlugin(self._config.get("disk_analyzer", {}))

    def _setup_tray(self):
        tray = QSystemTrayIcon()
        tray.setToolTip("万能工作台")
        icon = self._app.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        tray.setIcon(icon)

        menu = QMenu()
        menu.setStyleSheet("QMenu { background: #2b2b2b; color: #e0e0e0; border: 1px solid #555; border-radius: 6px; } QMenu::item { padding: 6px 24px; } QMenu::item:selected { background: #4a4a4a; }")

        for plugin in self._plugins.values():
            action = QAction(plugin.icon + "  " + plugin.display_name, menu)
            action.triggered.connect(lambda checked, p=plugin: p.activate())
            menu.addAction(action)

        menu.addSeparator()
        quit_action = QAction("X  Exit", menu)
        quit_action.triggered.connect(self._quit)
        menu.addAction(quit_action)

        tray.setContextMenu(menu)
        tray.show()
        return tray

    def _toggle_panel(self):
        if self._panel.isVisible():
            self._panel.hide()
        else:
            self._panel.show_at(self._ball.geometry())

    def _activate_plugin(self, plugin_name):
        plugin = self._plugins.get(plugin_name)
        if plugin:
            plugin.activate()

    def _quit(self):
        for plugin in self._plugins.values():
            try:
                plugin.deactivate()
            except Exception:
                pass
        self._ball.hide()
        self._panel.hide()
        self._tray.hide()
        self._app.quit()

    def run(self):
        sys.exit(self._app.exec())


def main():
    import multiprocessing
    multiprocessing.freeze_support()
    app = WorkstationApp()
    app.run()


if __name__ == "__main__":
    main()
