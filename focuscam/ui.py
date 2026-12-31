"""Always-on-top control window with a camera indicator."""

from __future__ import annotations

import queue
import time
import tkinter as tk
from tkinter import ttk
from typing import Any

from focuscam.hotkeys import HotkeyListener
from focuscam.pipeline import SessionController
from focuscam.sessions import SignalWatcher


class FocusCamApp:
    def __init__(self, cfg: dict[str, Any]):
        self.cfg = cfg
        self.events: queue.Queue[dict[str, Any]] = queue.Queue()
        self.controller = SessionController(cfg, status_cb=self.events.put)
        self.watcher = SignalWatcher(cfg["signal_path"])
        self.confirm_until = 0.0
        self.root = tk.Tk()
        self.root.title("FocusCam")
        self.root.attributes("-topmost", True)
        self.root.resizable(False, False)
        self.root.geometry("360x180")

        self.indicator = tk.Canvas(self.root, width=18, height=18, highlightthickness=0)
        self.indicator.grid(row=0, column=0, padx=10, pady=10, sticky="w")
        self.dot = self.indicator.create_oval(2, 2, 16, 16, fill="#666666", outline="")

        self.status = tk.StringVar(value="Camera off. Start a session when you sit down.")
        ttk.Label(self.root, textvariable=self.status, wraplength=310).grid(
            row=0, column=1, padx=8, pady=10, sticky="w"
        )

        buttons = ttk.Frame(self.root)
        buttons.grid(row=1, column=0, columnspan=2, pady=6)
        ttk.Button(buttons, text="Start", command=self.start_manual).pack(side="left", padx=6)
        ttk.Button(buttons, text="Stop", command=self.stop_manual).pack(side="left", padx=6)

        self.notice = tk.StringVar(value="")
        ttk.Label(self.root, textvariable=self.notice, wraplength=330).grid(
            row=2, column=0, columnspan=2, padx=8, pady=2
        )

        hint = (
            f"Hotkeys: {cfg.get('hotkey_toggle')} start/stop, "
            f"{cfg.get('hotkey_focus_start')} start focusing, "
            f"{cfg.get('hotkey_slipped')} slipped"
        )
        ttk.Label(self.root, text=hint, wraplength=330).grid(row=3, column=0, columnspan=2, padx=8, pady=8)

        bindings = {
            str(cfg.get("hotkey_toggle")): self.toggle,
            str(cfg.get("hotkey_focus_start")): self.mark_focus_start,
            str(cfg.get("hotkey_slipped")): self.mark_slipped,
        }
        alias = cfg.get("hotkey_slipped_alias")
        if alias:
            bindings[str(alias)] = self.mark_slipped
        self.hotkeys = HotkeyListener(bindings)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(200, self._tick)
        self.hotkeys.start()

    def start_manual(self) -> None:
        self.controller.start(source="manual")

    def stop_manual(self) -> None:
        self.controller.stop()

    def toggle(self) -> None:
        if self.controller.running:
            self.stop_manual()
        else:
            self.start_manual()

    def mark_focus_start(self) -> None:
        self.controller.mark_focus_start()

    def mark_slipped(self) -> None:
        self.controller.mark_slipped()

    def _set_camera_dot(self, on: bool) -> None:
        self.indicator.itemconfigure(self.dot, fill="#d32f2f" if on else "#666666")

    def _tick(self) -> None:
        event, signal = self.watcher.poll()
        if event == "start" and not self.controller.running:
            session_id = str(signal.get("session_id")) if signal and signal.get("session_id") else None
            planned = signal.get("planned_minutes") if signal else None
            self.controller.start(session_id=session_id, planned_minutes=planned, source="signal")
        elif event == "stop" and self.controller.running:
            self.controller.stop()
        elif event == "restart":
            self.controller.stop()
            session_id = str(signal.get("session_id")) if signal and signal.get("session_id") else None
            planned = signal.get("planned_minutes") if signal else None
            self.controller.start(session_id=session_id, planned_minutes=planned, source="signal")

        disk_warning = None
        while True:
            try:
                status = self.events.get_nowait()
            except queue.Empty:
                break
            camera_on = bool(status.get("camera_on"))
            self._set_camera_dot(camera_on)
            phase = status.get("phase", "")
            message = status.get("message", "")
            state = status.get("state", "present")
            disk_warning = status.get("disk_warning") or disk_warning
            if phase == "focus_start":
                self.notice.set("Focus start marked")
                self.confirm_until = time.monotonic() + 2.0
            elif phase == "slipped":
                self.notice.set("Slip marked")
                self.confirm_until = time.monotonic() + 2.0
            if camera_on:
                self.status.set(f"Camera on · {state}. {message}")
            else:
                self.status.set(message or "Camera off.")

        if self.confirm_until and time.monotonic() >= self.confirm_until:
            if not disk_warning:
                self.notice.set("")
            self.confirm_until = 0.0
        if disk_warning:
            self.notice.set(disk_warning)
        elif self.controller.disk_warning and not self.confirm_until:
            self.notice.set(self.controller.disk_warning)

        if self.controller.camera_on:
            self._set_camera_dot(True)
        elif not self.controller.running:
            self._set_camera_dot(False)

        self.root.after(200, self._tick)

    def on_close(self) -> None:
        self.hotkeys.stop()
        if self.controller.running:
            self.controller.stop()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()
