"""全局配置管理"""
import json
import os
from pathlib import Path
from typing import Any, Union

DATA_DIR = Path(__file__).parent.parent.parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
(DATA_DIR / "projects").mkdir(parents=True, exist_ok=True)

CONFIG_FILE = DATA_DIR / "config.json"
QUICK_DIRS_FILE = DATA_DIR / "quick_dirs.json"
PROJECTS_DIR = DATA_DIR / "projects"

DEFAULT_CONFIG = {
    "floating_ball": {
        "size": 48,
        "opacity": 0.85,
        "edge_margin": 10,
        "dock_to": "right",
        "hotkey_toggle": "ctrl+shift+space",
    },
    "screenshot": {
        "hotkey": "ctrl+shift+x",
        "save_dir": str(Path.home() / "Pictures" / "Screenshots"),
        "default_format": "png",
    },
    "text_editor": {
        "font_size": 14,
        "font_family": "Consolas",
        "auto_save_interval": 30,
        "tab_size": 4,
        "theme": "dark",
    },
    "quick_dirs": {
        "directories": [],
    },
    "batch_launcher": {
        "projects": [],
    },
}


def load_config():
    """加载主配置文件"""
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
            return _deep_merge(DEFAULT_CONFIG, saved)
        except (json.JSONDecodeError, IOError):
            pass
    return dict(DEFAULT_CONFIG)


def save_config(config):
    """保存主配置文件"""
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def load_json(filepath, default=None):
    """通用 JSON 加载"""
    if default is None:
        default = {}
    filepath = Path(filepath)
    if filepath.exists():
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            pass
    return default


def save_json(filepath, data):
    """通用 JSON 保存"""
    filepath = Path(filepath)
    filepath.parent.mkdir(parents=True, exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _deep_merge(base, override):
    """深度合并两个字典"""
    result = dict(base)
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result
