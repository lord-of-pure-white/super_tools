"""全局热键管理 —— 基于 keyboard 库"""
import threading
from typing import Callable

import keyboard


class HotkeyManager:
    """全局热键注册与管理"""

    def __init__(self):
        self._hotkeys: dict[str, list[Callable]] = {}
        self._lock = threading.Lock()
        self._running = True
        self._thread = threading.Thread(target=self._listen_loop, daemon=True)
        self._thread.start()

    def register(self, key_combo: str, callback: Callable) -> None:
        """注册热键回调"""
        with self._lock:
            if key_combo not in self._hotkeys:
                self._hotkeys[key_combo] = []
                try:
                    keyboard.add_hotkey(key_combo, lambda: self._dispatch(key_combo))
                except Exception:
                    pass
            self._hotkeys[key_combo].append(callback)

    def unregister(self, key_combo: str, callback: Callable | None = None) -> None:
        """注销热键"""
        with self._lock:
            if key_combo not in self._hotkeys:
                return
            if callback is None:
                del self._hotkeys[key_combo]
                try:
                    keyboard.remove_hotkey(key_combo)
                except Exception:
                    pass
            else:
                self._hotkeys[key_combo].remove(callback)
                if not self._hotkeys[key_combo]:
                    del self._hotkeys[key_combo]
                    try:
                        keyboard.remove_hotkey(key_combo)
                    except Exception:
                        pass

    def _dispatch(self, key_combo: str) -> None:
        """分发热键事件"""
        with self._lock:
            callbacks = list(self._hotkeys.get(key_combo, []))
        for cb in callbacks:
            try:
                cb()
            except Exception:
                pass

    def _listen_loop(self) -> None:
        """后台线程持续监听"""
        while self._running:
            try:
                keyboard.wait()
            except Exception:
                break

    def stop(self) -> None:
        """停止热键监听"""
        self._running = False
        keyboard.unhook_all()
