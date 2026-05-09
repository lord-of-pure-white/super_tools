"""统一主题系统 —— 集中管理颜色、字体、全局样式"""


class Theme:
    """深色主题色彩常量"""

    # ── 背景 ──
    BG_PRIMARY = "#1e1e22"
    BG_SECONDARY = "#252529"
    BG_CARD = "#2a2a2e"
    BG_HOVER = "#333438"
    BG_INPUT = "#1a1a1e"
    BG_MENU = "#2b2b2b"

    # ── 文字 ──
    TEXT_PRIMARY = "#e0e0e0"
    TEXT_SECONDARY = "#cccccc"
    TEXT_MUTED = "#aaaaaa"
    TEXT_DIM = "#777777"
    TEXT_HINT = "#555555"

    # ── 强调色 ──
    ACCENT_BLUE = "#5a9fd4"
    ACCENT_BLUE_LIGHT = "#a0d0ff"
    ACCENT_BLUE_DEEP = "#4a6fbf"
    ACCENT_GREEN = "#4caf50"
    ACCENT_GREEN_LIGHT = "#5f5"
    ACCENT_RED = "#e05555"
    ACCENT_RED_DEEP = "#aa4444"
    ACCENT_ORANGE = "#fa0"
    ACCENT_ORANGE_LIGHT = "#ff8a65"

    # ── 边框 ──
    BORDER_LIGHT = "#3a3a3e"
    BORDER_MEDIUM = "#444444"
    BORDER_STRONG = "#555555"

    # ── 浮动球 ──
    BALL_GLOW = (100, 180, 255, 60)
    BALL_GLOW_IDLE = (100, 160, 220, 25)
    BALL_TOP = (80, 160, 240)
    BALL_MID = (50, 120, 200)
    BALL_BOTTOM = (30, 80, 160)
    BALL_BORDER = (60, 140, 220, 180)

    # ── 字体 ──
    FONT_UI = "Microsoft YaHei"
    FONT_CODE = "Consolas"
    FONT_EMOJI = "Segoe UI Emoji"

    # ── 圆角 ──
    RADIUS_SM = 4
    RADIUS_MD = 6
    RADIUS_LG = 8
    RADIUS_XL = 12

    # ── 插件强调色映射 ──
    PLUGIN_COLORS = {
        "screenshot":        "#ff8a65",
        "text_editor":       "#81c784",
        "quick_dirs":        "#ffd54f",
        "batch_launcher":    "#64b5f6",
        "text_generator":    "#ce93d8",
        "file_backup":       "#4db6ac",
        "file_processor":    "#ffb74d",
        "file_encoding":     "#90a4ae",
        "clipboard_manager": "#a1887f",
        "file_dedup":        "#ef5350",
        "screen_recorder":   "#ab47bc",
        "system_monitor":    "#26a69a",
        "disk_analyzer":     "#42a5f5",
    }

    @classmethod
    def plugin_accent(cls, name: str) -> str:
        return cls.PLUGIN_COLORS.get(name, cls.ACCENT_BLUE)

    @classmethod
    def get_global_stylesheet(cls) -> str:
        return f"""
            /* ── 全局默认 ── */
            QWidget {{
                background: {cls.BG_PRIMARY};
                color: {cls.TEXT_PRIMARY};
                font-family: '{cls.FONT_UI}';
                font-size: 13px;
            }}

            /* ── 按钮 ── */
            QPushButton {{
                background: {cls.BG_CARD};
                color: {cls.TEXT_SECONDARY};
                border: 1px solid {cls.BORDER_LIGHT};
                border-radius: {cls.RADIUS_MD}px;
                padding: 6px 14px;
            }}
            QPushButton:hover {{
                background: {cls.BG_HOVER};
                border-color: {cls.BORDER_MEDIUM};
            }}
            QPushButton:pressed {{
                background: {cls.BG_SECONDARY};
            }}
            QPushButton:disabled {{
                background: #333;
                color: #666;
                border-color: #333;
            }}

            /* ── 输入框 ── */
            QLineEdit {{
                background: {cls.BG_INPUT};
                color: {cls.TEXT_PRIMARY};
                border: 1px solid {cls.BORDER_MEDIUM};
                border-radius: {cls.RADIUS_MD}px;
                padding: 6px 10px;
                selection-background-color: {cls.ACCENT_BLUE_DEEP};
            }}
            QLineEdit:focus {{
                border-color: {cls.ACCENT_BLUE};
            }}

            /* ── 文本编辑 ── */
            QTextEdit, QPlainTextEdit {{
                background: {cls.BG_INPUT};
                color: {cls.TEXT_PRIMARY};
                border: 1px solid {cls.BORDER_LIGHT};
                border-radius: {cls.RADIUS_MD}px;
                padding: 6px;
                selection-background-color: {cls.ACCENT_BLUE_DEEP};
            }}
            QTextEdit:focus, QPlainTextEdit:focus {{
                border-color: {cls.ACCENT_BLUE};
            }}

            /* ── 列表 ── */
            QListWidget {{
                background: {cls.BG_PRIMARY};
                color: {cls.TEXT_PRIMARY};
                border: 1px solid {cls.BORDER_LIGHT};
                border-radius: {cls.RADIUS_LG}px;
                padding: 4px;
                outline: none;
            }}
            QListWidget::item {{
                padding: 8px 12px;
                border-radius: {cls.RADIUS_MD}px;
            }}
            QListWidget::item:hover {{
                background: {cls.BG_CARD};
            }}
            QListWidget::item:selected {{
                background: #3a3a5e;
            }}

            /* ── 树形控件 ── */
            QTreeWidget {{
                background: {cls.BG_PRIMARY};
                color: {cls.TEXT_PRIMARY};
                border: 1px solid {cls.BORDER_LIGHT};
                border-radius: {cls.RADIUS_MD}px;
                outline: none;
            }}
            QTreeWidget::item {{
                padding: 3px 6px;
            }}
            QTreeWidget::item:hover {{
                background: {cls.BG_CARD};
            }}
            QTreeWidget::item:selected {{
                background: #3a3a5e;
            }}
            QHeaderView::section {{
                background: {cls.BG_CARD};
                color: {cls.TEXT_DIM};
                border: none;
                border-bottom: 1px solid {cls.BORDER_LIGHT};
                padding: 6px 8px;
                font-weight: bold;
                font-size: 12px;
            }}

            /* ── 下拉框 ── */
            QComboBox {{
                background: {cls.BG_CARD};
                color: {cls.TEXT_PRIMARY};
                border: 1px solid {cls.BORDER_MEDIUM};
                border-radius: {cls.RADIUS_MD}px;
                padding: 6px 10px;
            }}
            QComboBox:hover {{
                border-color: {cls.BORDER_STRONG};
            }}
            QComboBox::drop-down {{
                border: none;
                width: 24px;
            }}
            QComboBox QAbstractItemView {{
                background: {cls.BG_CARD};
                color: {cls.TEXT_PRIMARY};
                border: 1px solid {cls.BORDER_MEDIUM};
                border-radius: {cls.RADIUS_MD}px;
                selection-background-color: {cls.ACCENT_BLUE_DEEP};
                outline: none;
            }}

            /* ── 进度条 ── */
            QProgressBar {{
                background: {cls.BG_INPUT};
                border: none;
                border-radius: {cls.RADIUS_MD}px;
                text-align: center;
                font-size: 11px;
                color: {cls.TEXT_PRIMARY};
            }}
            QProgressBar::chunk {{
                background: {cls.ACCENT_BLUE};
                border-radius: {cls.RADIUS_MD}px;
            }}

            /* ── 滚动条 ── */
            QScrollBar:vertical {{
                background: {cls.BG_PRIMARY};
                width: 8px;
                border-radius: 4px;
            }}
            QScrollBar::handle:vertical {{
                background: {cls.BORDER_STRONG};
                border-radius: 4px;
                min-height: 30px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {cls.TEXT_DIM};
            }}
            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical {{
                height: 0;
            }}
            QScrollBar:horizontal {{
                background: {cls.BG_PRIMARY};
                height: 8px;
                border-radius: 4px;
            }}
            QScrollBar::handle:horizontal {{
                background: {cls.BORDER_STRONG};
                border-radius: 4px;
                min-width: 30px;
            }}
            QScrollBar::handle:horizontal:hover {{
                background: {cls.TEXT_DIM};
            }}
            QScrollBar::add-line:horizontal,
            QScrollBar::sub-line:horizontal {{
                width: 0;
            }}

            /* ── 菜单 ── */
            QMenu {{
                background: {cls.BG_MENU};
                color: {cls.TEXT_PRIMARY};
                border: 1px solid {cls.BORDER_STRONG};
                border-radius: {cls.RADIUS_MD}px;
                padding: 4px;
            }}
            QMenu::item {{
                padding: 6px 24px;
                border-radius: 4px;
            }}
            QMenu::item:selected {{
                background: {cls.ACCENT_BLUE_DEEP};
            }}
            QMenu::separator {{
                height: 1px;
                background: {cls.BORDER_LIGHT};
                margin: 4px 8px;
            }}

            /* ── 选项卡 ── */
            QTabWidget::pane {{
                border: none;
                background: {cls.BG_PRIMARY};
            }}
            QTabBar::tab {{
                background: {cls.BG_CARD};
                color: {cls.TEXT_MUTED};
                border: none;
                padding: 8px 16px;
                margin-right: 2px;
                border-top-left-radius: {cls.RADIUS_MD}px;
                border-top-right-radius: {cls.RADIUS_MD}px;
            }}
            QTabBar::tab:hover {{
                color: {cls.TEXT_PRIMARY};
            }}
            QTabBar::tab:selected {{
                background: {cls.BG_PRIMARY};
                color: {cls.TEXT_PRIMARY};
                border-bottom: 2px solid {cls.ACCENT_BLUE};
            }}

            /* ── 复选框 ── */
            QCheckBox {{
                color: {cls.TEXT_SECONDARY};
                spacing: 8px;
            }}
            QCheckBox::indicator {{
                width: 16px;
                height: 16px;
                border: 1px solid {cls.BORDER_MEDIUM};
                border-radius: 3px;
                background: {cls.BG_INPUT};
            }}
            QCheckBox::indicator:checked {{
                background: {cls.ACCENT_BLUE_DEEP};
                border-color: {cls.ACCENT_BLUE};
            }}

            /* ── 微调框 ── */
            QSpinBox {{
                background: {cls.BG_INPUT};
                color: {cls.TEXT_PRIMARY};
                border: 1px solid {cls.BORDER_MEDIUM};
                border-radius: {cls.RADIUS_MD}px;
                padding: 4px 8px;
            }}
            QSpinBox:focus {{
                border-color: {cls.ACCENT_BLUE};
            }}

            /* ── 标签页控件 ── */
            QTabWidget {{
                background: {cls.BG_PRIMARY};
            }}

            /* ── 分割器 ── */
            QSplitter::handle {{
                background: {cls.BORDER_LIGHT};
            }}
            QSplitter::handle:horizontal {{
                width: 1px;
            }}
            QSplitter::handle:vertical {{
                height: 1px;
            }}

            /* ── 提示 ── */
            QToolTip {{
                background: {cls.BG_MENU};
                color: {cls.TEXT_PRIMARY};
                border: 1px solid {cls.BORDER_STRONG};
                border-radius: {cls.RADIUS_MD}px;
                padding: 4px 8px;
            }}
        """


def plugin_style(accent: str = "") -> str:
    """插件窗口通用背景样式"""
    return (
        f"QWidget {{"
        f"background: {Theme.BG_PRIMARY};"
        f"color: {Theme.TEXT_PRIMARY};"
        f"font-family: '{Theme.FONT_UI}';"
        f"}}"
    )
