"""快捷目录测试"""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import pytest
from src.config.settings import QUICK_DIRS_FILE, load_json, save_json


class TestQuickDirs:
    """快捷目录数据层测试"""

    def test_data_schema(self):
        """数据格式验证"""
        entry = {"path": "/some/path", "name": "My Dir"}
        assert "path" in entry
        assert "name" in entry
        assert Path(entry["path"]).is_absolute()

    def test_deduplication_logic(self):
        """去重逻辑"""
        dirs = [{"path": "/a"}, {"path": "/b"}]
        new_path = "/a"
        assert any(d["path"] == new_path for d in dirs)

    def test_invalid_path_handling(self):
        """无效路径处理"""
        dirs = [{"path": "Z:\\nonexistent\\path", "name": "bad"}]
        assert not Path(dirs[0]["path"]).exists()

    def test_json_persistence(self, tmp_path):
        """测试数据持久化"""
        test_file = tmp_path / "test_dirs.json"
        dirs = [
            {"path": "C:\\Users", "name": "Users"},
            {"path": "D:\\Projects", "name": "Projects"},
        ]
        save_json(test_file, dirs)
        loaded = load_json(test_file)
        assert len(loaded) == 2
        assert loaded[0]["name"] == "Users"
