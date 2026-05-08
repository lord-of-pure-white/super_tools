"""配置管理测试"""
import sys
import json
from pathlib import Path

# 确保 src 在路径中
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import pytest
from src.config.settings import (
    load_config, save_config, load_json, save_json,
    DEFAULT_CONFIG, DATA_DIR, CONFIG_FILE,
)


class TestConfig:
    """配置管理测试"""

    def test_default_config_structure(self):
        """默认配置应包含所有必要字段"""
        assert "floating_ball" in DEFAULT_CONFIG
        assert "screenshot" in DEFAULT_CONFIG
        assert "text_editor" in DEFAULT_CONFIG
        assert "quick_dirs" in DEFAULT_CONFIG
        assert "batch_launcher" in DEFAULT_CONFIG

    def test_floating_ball_config(self):
        """悬浮球配置的默认值"""
        fb = DEFAULT_CONFIG["floating_ball"]
        assert fb["size"] == 48
        assert fb["opacity"] == 0.85
        assert fb["dock_to"] in ("left", "right")

    def test_deep_merge(self):
        """深度合并应正确覆盖嵌套字典"""
        base = {"a": {"b": 1, "c": 2}, "d": 3}
        override = {"a": {"b": 10}}
        from src.config.settings import _deep_merge
        result = _deep_merge(base, override)
        assert result["a"]["b"] == 10
        assert result["a"]["c"] == 2  # 未覆盖的保留
        assert result["d"] == 3

    def test_json_roundtrip(self, tmp_path):
        """JSON 保存和加载应保持一致"""
        data = {"name": "test", "items": [1, 2, 3], "nested": {"key": "value"}}
        filepath = tmp_path / "test.json"
        save_json(filepath, data)
        loaded = load_json(filepath)
        assert loaded == data

    def test_load_json_default(self, tmp_path):
        """加载不存在的文件应返回默认值"""
        result = load_json(tmp_path / "nonexistent.json", default=[])
        assert result == []

    def test_load_json_corrupted(self, tmp_path):
        """加载损坏的 JSON 应返回默认值"""
        filepath = tmp_path / "corrupted.json"
        filepath.write_text("{invalid json")
        result = load_json(filepath, default={"ok": True})
        assert result == {"ok": True}
