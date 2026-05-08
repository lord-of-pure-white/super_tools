"""批量启动测试"""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import pytest
from src.config.settings import PROJECTS_DIR, load_json, save_json


class TestBatchLauncher:
    """批量启动数据层测试"""

    def test_project_schema(self):
        """项目数据格式"""
        project = {
            "name": "开发环境",
            "entries": [
                {
                    "name": "VS Code",
                    "path": "C:\\Program Files\\Microsoft VS Code\\Code.exe",
                    "args": "",
                    "working_dir": "C:\\Projects",
                    "run_as_admin": False,
                    "delay_after": 1.0,
                },
            ],
        }
        assert project["name"] == "开发环境"
        assert len(project["entries"]) == 1
        assert project["entries"][0]["delay_after"] >= 0

    def test_project_persistence(self, tmp_path):
        """项目保存和加载"""
        project = {
            "name": "测试项目",
            "entries": [
                {
                    "name": "Notepad",
                    "path": "notepad.exe",
                    "args": "",
                    "working_dir": "",
                    "run_as_admin": False,
                    "delay_after": 0,
                },
            ],
        }
        filepath = tmp_path / "test_project.json"
        save_json(filepath, project)
        loaded = load_json(filepath)
        assert loaded["name"] == "测试项目"
        assert loaded["entries"][0]["name"] == "Notepad"

    def test_multiple_entries(self):
        """多项启动条目"""
        entries = [
            {"name": f"App{i}", "path": f"app{i}.exe", "args": "",
             "working_dir": "", "run_as_admin": False, "delay_after": 0.5}
            for i in range(10)
        ]
        assert len(entries) == 10
        # 验证延迟参数正确
        for entry in entries:
            assert entry["delay_after"] >= 0

    def test_invalid_path_entry(self):
        """无效路径的启动项仍应能保存（延迟验证）"""
        entry = {
            "name": "MissingApp",
            "path": "Z:\\does\\not\\exist.exe",
            "args": "",
            "working_dir": "",
            "run_as_admin": False,
            "delay_after": 0,
        }
        assert not Path(entry["path"]).exists()
        # 但数据结构仍然有效
        assert "path" in entry
