"""文本生成器 —— 基于模板 + 参数自动生成文本/命令

支持:
- 变量替换 {{name}}
- 循环生成 {{#for i in range(n)}}...{{/for}}
- 模板保存和分类管理
- 内置常用模板（ffmpeg、SQL、Shell等）
"""
import re
import json
from pathlib import Path
from dataclasses import dataclass, field

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QTextCursor, QColor, QTextCharFormat, QSyntaxHighlighter
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QTextEdit, QLineEdit, QListWidget, QListWidgetItem,
    QSplitter, QFrame, QComboBox, QGroupBox, QGridLayout,
    QMessageBox, QInputDialog, QFileDialog, QPlainTextEdit,
)

from src.core.plugin_base import BasePlugin
from src.core.animations import fade_in
from src.config.theme import plugin_style
from src.config.settings import load_json, save_json

TEMPLATES_DIR = Path(__file__).parent.parent.parent.parent / "data" / "templates"
TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_TEMPLATES = {
    "ffmpeg 转码": {
        "category": "命令生成",
        "template": 'ffmpeg -i "{{input}}" -c:v {{codec}} -b:v {{bitrate}} -c:a aac "{{output}}"',
        "params": {"input": "input.mp4", "codec": "libx264", "bitrate": "2M", "output": "output.mp4"},
    },
    "ffmpeg 截取": {
        "category": "命令生成",
        "template": 'ffmpeg -ss {{start}} -i "{{input}}" -t {{duration}} -c copy "{{output}}"',
        "params": {"start": "00:00:00", "input": "input.mp4", "duration": "60", "output": "output.mp4"},
    },
    "SQL SELECT": {
        "category": "SQL生成",
        "template": "SELECT {{columns}}\nFROM {{table}}\nWHERE {{condition}}\nORDER BY {{order_by}};",
        "params": {"columns": "*", "table": "users", "condition": "1=1", "order_by": "id DESC"},
    },
    "SQL INSERT": {
        "category": "SQL生成",
        "template": "INSERT INTO {{table}} ({{columns}})\nVALUES ({{values}});",
        "params": {"table": "users", "columns": "name, email", "values": "'John', 'john@example.com'"},
    },
    "curl 请求": {
        "category": "命令生成",
        "template": 'curl -X {{method}} "{{url}}" \\\n  -H "Content-Type: application/json" \\\n  -d \'{{body}}\'',
        "params": {"method": "POST", "url": "https://api.example.com/data", "body": '{"key":"value"}'},
    },
    "Python 脚本": {
        "category": "代码生成",
        "template": '#!/usr/bin/env python3\n"""{{description}}"""\n\n\ndef main():\n    {{code}}\n\n\nif __name__ == "__main__":\n    main()',
        "params": {"description": "Script description", "code": "pass"},
    },
    "批量重命名": {
        "category": "命令生成",
        "template": 'for f in {{pattern}}; do\n  mv "$f" "${f/{{old}}/{{new}}}"\ndone',
        "params": {"pattern": "*.txt", "old": "old_", "new": "new_"},
    },
}


class VariableHighlighter(QSyntaxHighlighter):
    """模板变量高亮器 —— {{variable}} 高亮为蓝色"""

    def highlightBlock(self, text: str) -> None:
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(100, 200, 255))
        fmt.setFontWeight(QFont.Bold)
        pattern = re.compile(r'\{\{(\w+)\}\}')
        for m in pattern.finditer(text):
            self.setFormat(m.start(), m.end() - m.start(), fmt)


class TextGeneratorWidget(QWidget):
    """文本生成器主界面"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._templates: dict = {}
        self._load_templates()
        self._setup_ui()
        self._populate_template_list()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        splitter = QSplitter(Qt.Horizontal)

        # ---- 左侧: 模板列表 ----
        left = QFrame()
        left.setMinimumWidth(220)
        left.setStyleSheet("background: #252529; border-right: 1px solid #3a3a3e;")
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(8, 8, 8, 8)

        tpl_title = QLabel("📋 模板列表")
        tpl_title.setStyleSheet("color: #a0d0ff; font-size: 13px; font-weight: bold;")
        left_layout.addWidget(tpl_title)

        # 分类筛选
        self._category_combo = QComboBox()
        self._category_combo.addItem("全部")
        self._category_combo.setStyleSheet("""
            QComboBox { background: #2a2a2e; color: #ddd; border: 1px solid #555; border-radius: 4px; padding: 4px 8px; }
            QComboBox::drop-down { border: none; }
        """)
        self._category_combo.currentTextChanged.connect(self._filter_templates)
        left_layout.addWidget(self._category_combo)

        self._template_list = QListWidget()
        self._template_list.setStyleSheet("""
            QListWidget { background: transparent; color: #ccc; border: none; font-size: 12px; }
            QListWidget::item { padding: 6px 8px; border-bottom: 1px solid #333; }
            QListWidget::item:selected { background: #4a6fbf; color: #fff; }
            QListWidget::item:hover { background: #333; }
        """)
        self._template_list.itemClicked.connect(self._on_template_selected)
        left_layout.addWidget(self._template_list)

        # 按钮
        for text, slot in [
            ("＋ 新建模板", self._new_template),
            ("💾 保存模板", self._save_current_template),
            ("🗑 删除模板", self._delete_template),
            ("📥 导出", self._export_template),
            ("📤 导入", self._import_template),
        ]:
            btn = QPushButton(text)
            btn.setStyleSheet("""
                QPushButton { background: #3a3a3e; color: #ccc; border: none; border-radius: 4px; padding: 5px 10px; font-size: 11px; }
                QPushButton:hover { background: #4a6fbf; color: #fff; }
            """)
            btn.clicked.connect(slot)
            left_layout.addWidget(btn)

        splitter.addWidget(left)

        # ---- 右侧: 编辑区 ----
        right = QFrame()
        right.setStyleSheet("background: #1e1e22;")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(12, 12, 12, 12)

        # 模板名称
        name_layout = QHBoxLayout()
        name_layout.addWidget(QLabel("模板名:"))
        self._name_edit = QLineEdit("未命名")
        self._name_edit.setStyleSheet("background:#2a2a2e; color:#ddd; border:1px solid #555; border-radius:4px; padding:4px 8px;")
        name_layout.addWidget(self._name_edit)

        name_layout.addWidget(QLabel("分类:"))
        self._category_edit = QLineEdit("通用")
        self._category_edit.setStyleSheet("background:#2a2a2e; color:#ddd; border:1px solid #555; border-radius:4px; padding:4px 8px;")
        self._category_edit.setMaximumWidth(100)
        name_layout.addWidget(self._category_edit)
        right_layout.addLayout(name_layout)

        # 模板编辑
        right_layout.addWidget(QLabel("模板内容 ({{变量名}} 表示变量):"))
        self._template_edit = QPlainTextEdit()
        self._template_edit.setStyleSheet("""
            QPlainTextEdit { background: #1a1a1e; color: #ddd; border: 1px solid #555; border-radius: 6px; padding: 8px;
                font-family: 'Consolas', 'Microsoft YaHei'; font-size: 13px; }
        """)
        self._highlighter = VariableHighlighter(self._template_edit.document())
        self._template_edit.textChanged.connect(self._on_template_changed)
        right_layout.addWidget(self._template_edit)

        # 参数面板
        right_layout.addWidget(QLabel("参数值:"))
        self._params_widget = QWidget()
        self._params_layout = QGridLayout(self._params_widget)
        self._params_layout.setContentsMargins(0, 0, 0, 0)
        self._params_layout.setSpacing(4)
        right_layout.addWidget(self._params_widget)

        # 生成按钮和输出
        gen_layout = QHBoxLayout()
        self._generate_btn = QPushButton("⚡ 生成")
        self._generate_btn.setStyleSheet("""
            QPushButton { background: #4caf50; color: #fff; border: none; border-radius: 6px; padding: 8px 24px; font-size: 14px; font-weight: bold; }
            QPushButton:hover { background: #5cbf60; }
        """)
        self._generate_btn.clicked.connect(self._generate)
        gen_layout.addWidget(self._generate_btn)

        gen_layout.addStretch()

        copy_btn = QPushButton("📋 复制结果")
        copy_btn.setStyleSheet("""
            QPushButton { background: #3a3a3e; color: #ccc; border: none; border-radius: 4px; padding: 8px 16px; }
            QPushButton:hover { background: #4a6fbf; color: #fff; }
        """)
        copy_btn.clicked.connect(self._copy_result)
        gen_layout.addWidget(copy_btn)
        right_layout.addLayout(gen_layout)

        right_layout.addWidget(QLabel("生成结果:"))
        self._result_edit = QPlainTextEdit()
        self._result_edit.setReadOnly(True)
        self._result_edit.setStyleSheet("""
            QPlainTextEdit { background: #111; color: #8f8; border: 1px solid #555; border-radius: 6px; padding: 8px;
                font-family: 'Consolas', 'Microsoft YaHei'; font-size: 13px; }
        """)
        right_layout.addWidget(self._result_edit)

        splitter.addWidget(right)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter)

    # ---- 模板管理 ----

    def _load_templates(self) -> None:
        fp = TEMPLATES_DIR / "templates.json"
        if fp.exists():
            self._templates = load_json(fp, default={})
        else:
            self._templates = dict(DEFAULT_TEMPLATES)
            self._save_templates()

    def _save_templates(self) -> None:
        save_json(TEMPLATES_DIR / "templates.json", self._templates)

    def _populate_template_list(self) -> None:
        self._template_list.clear()
        categories = set()
        filter_cat = self._category_combo.currentText()
        for name, info in self._templates.items():
            cat = info.get("category", "通用")
            categories.add(cat)
            if filter_cat != "全部" and cat != filter_cat:
                continue
            item = QListWidgetItem(f"📄 {name}")
            item.setToolTip(f"分类: {cat}")
            item.setData(Qt.UserRole, name)
            self._template_list.addItem(item)
        self._category_combo.blockSignals(True)
        cur = self._category_combo.currentText()
        self._category_combo.clear()
        self._category_combo.addItem("全部")
        for c in sorted(categories):
            self._category_combo.addItem(c)
        self._category_combo.setCurrentText(cur)
        self._category_combo.blockSignals(False)

    def _filter_templates(self) -> None:
        self._populate_template_list()

    def _on_template_selected(self, item: QListWidgetItem) -> None:
        name = item.data(Qt.UserRole)
        info = self._templates.get(name, {})
        self._name_edit.setText(name)
        self._category_edit.setText(info.get("category", "通用"))
        self._template_edit.blockSignals(True)
        self._template_edit.setPlainText(info.get("template", ""))
        self._template_edit.blockSignals(False)
        self._rebuild_params(info.get("params", {}))

    def _on_template_changed(self) -> None:
        """模板变化时尝试提取变量"""
        text = self._template_edit.toPlainText()
        vars_found = set(re.findall(r'\{\{(\w+)\}\}', text))
        # 保留已有参数值
        old_params = {}
        for i in range(self._params_layout.count()):
            w = self._params_layout.itemAt(i)
            if w and w.widget():
                # Get old values
                pass
        if vars_found:
            current_info = self._get_current_info()
            old_params = current_info.get("params", {})
            new_params = {}
            for v in sorted(vars_found):
                new_params[v] = old_params.get(v, "[" + v + "]")
            self._rebuild_params(new_params)

    def _rebuild_params(self, params: dict) -> None:
        """重建参数输入面板"""
        for i in reversed(range(self._params_layout.count())):
            w = self._params_layout.itemAt(i).widget()
            if w:
                w.deleteLater()
        row = 0
        col = 0
        for key, val in sorted(params.items()):
            label = QLabel(key + ":")
            label.setStyleSheet("color: #aaa; font-size: 11px;")
            edit = QLineEdit(str(val))
            edit.setStyleSheet("background:#2a2a2e; color:#ddd; border:1px solid #555; border-radius:4px; padding:2px 6px; font-size:12px;")
            edit.setObjectName("param_" + key)
            self._params_layout.addWidget(label, row, col)
            self._params_layout.addWidget(edit, row, col + 1)
            col += 2
            if col >= 4:
                col = 0
                row += 1

    def _get_current_info(self) -> dict:
        """获取当前模板信息"""
        params = {}
        for i in range(self._params_layout.count()):
            w = self._params_layout.itemAt(i).widget()
            if w and w.objectName().startswith("param_"):
                key = w.objectName()[6:]
                params[key] = w.text()
        return {
            "category": self._category_edit.text(),
            "template": self._template_edit.toPlainText(),
            "params": params,
        }

    def _new_template(self) -> None:
        self._name_edit.setText("新模板")
        self._category_edit.setText("通用")
        self._template_edit.setPlainText("")
        self._rebuild_params({})

    def _save_current_template(self) -> None:
        name = self._name_edit.text().strip()
        if not name:
            return
        self._templates[name] = self._get_current_info()
        self._save_templates()
        self._populate_template_list()
        self._result_edit.setPlainText("[模板已保存]")

    def _delete_template(self) -> None:
        name = self._name_edit.text().strip()
        if name in self._templates:
            r = QMessageBox.question(self, "确认", f"删除模板 \"{name}\"?")
            if r == QMessageBox.Yes:
                del self._templates[name]
                self._save_templates()
                self._populate_template_list()
                self._new_template()

    def _export_template(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "导出模板", "templates.json", "JSON (*.json)")
        if path:
            save_json(Path(path), self._templates)

    def _import_template(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "导入模板", "", "JSON (*.json)")
        if path:
            imported = load_json(Path(path), default={})
            self._templates.update(imported)
            self._save_templates()
            self._populate_template_list()

    def _generate(self) -> None:
        template = self._template_edit.toPlainText()
        params = {}
        for i in range(self._params_layout.count()):
            w = self._params_layout.itemAt(i).widget()
            if w and w.objectName().startswith("param_"):
                key = w.objectName()[6:]
                params[key] = w.text()

        def replacer(m):
            key = m.group(1)
            return params.get(key, m.group(0))
        result = re.sub(r'\{\{(\w+)\}\}', replacer, template)
        self._result_edit.setPlainText(result)

    def _copy_result(self) -> None:
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(self._result_edit.toPlainText())


class TextGeneratorPlugin(BasePlugin):
    name = "text_generator"
    display_name = "文本生成器"
    icon = "⚙"

    def __init__(self, config: dict):
        super().__init__(config)
        self._window = None

    def activate(self) -> None:
        if self._window is None:
            self._window = TextGeneratorWidget()
            self._window.setWindowTitle("文本生成器 - 万能工作台")
            self._window.resize(900, 650)
            self._window.setStyleSheet(plugin_style())
            self._widget = self._window
        self._window.show()
        self._window.raise_()
        self._window.activateWindow()
        fade_in(self._window, 200)
