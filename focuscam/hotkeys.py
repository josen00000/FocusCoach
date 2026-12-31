"""Global hotkeys on Windows, with a no-op fallback elsewhere."""

from __future__ import annotations

import sys
import threading
from typing import Callable


MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008

VK = {chr(code).lower(): code for code in range(0x41, 0x5B)}


def parse_hotkey(spec: str) -> tuple[int, int] | None:
    parts = [part.strip().lower() for part in spec.split("+") if part.strip()]
    if not parts:
        return None
    mods = 0
    key = None
    for part in parts:
        if part in {"ctrl", "control"}:
            mods |= MOD_CONTROL
        elif part == "shift":
            mods |= MOD_SHIFT
        elif part == "alt":
            mods |= MOD_ALT
        elif part in {"win", "windows"}:
            mods |= MOD_WIN
        else:
            key = part
    if key is None or key not in VK:
        return None
    return mods, VK[key]


class HotkeyListener:
    def __init__(self, bindings: dict[str, Callable[[], None]]):
        self.bindings = bindings
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._ids: list[int] = []

    def start(self) -> None:
        if sys.platform != "win32":
            return
        self._thread = threading.Thread(target=self._run, name="focuscam-hotkeys", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        parsed: dict[int, Callable[[], None]] = {}
        next_id = 1
        for spec, callback in self.bindings.items():
            parsed_hotkey = parse_hotkey(spec)
            if parsed_hotkey is None:
                continue
            mods, vk = parsed_hotkey
            if user32.RegisterHotKey(None, next_id, mods, vk):
                parsed[next_id] = callback
                self._ids.append(next_id)
                next_id += 1
        msg = wintypes.MSG()
        while not self._stop.is_set():
            has_msg = user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1)
            if has_msg:
                if msg.message == 0x0312 and msg.wParam in parsed:  # WM_HOTKEY
                    parsed[msg.wParam]()
            else:
                self._stop.wait(0.05)
        for hotkey_id in self._ids:
            user32.UnregisterHotKey(None, hotkey_id)
