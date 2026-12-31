"""Always-on-top control window with a camera indicator."""

from __future__ import annotations

import queue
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
        self.root = tk.Tk()
        self.root.title("FocusCam")
        self.root.attributes("-topmost", True)
        self.root.resizable(False, False)
        self.root.geometry("320x210")

        self.indicator = tk.Canvas(self.root, width=18, height=18, highlightthickness=0)
        self.indicator.grid(row=0, column=0, padx=10, pady=10, sticky="w")
        self.dot = self.indicator.create_oval(2, 2, 16, 16, fill="#666666", outline="")

        self.status = tk.StringVar(value="Camera off. Start a session when you sit down.")
        ttk.Label(self.root, textvariable=self.status, wraplength=280).grid(
            row=0, column=1, padx=8, pady=10, sticky="w"
        )

        buttons = ttk.Frame(self.root)
        buttons.grid(row=1, column=0, columnspan=2, pady=6)
        ttk.Button(buttons, text="Start", command=self.start_manual).pack(side="left", padx=6)
        ttk.Button(buttons, text="Stop", command=self.stop_manual).pack(side="left", padx=6)

        self.label_frame = ttk.Frame(self.root)
        self.label_frame.grid(row=2, column=0, columnspan=2, pady=4)
        self.label_prompt = tk.StringVar(value="")
        ttk.Label(self.label_frame, textvariable=self.label_prompt).pack()
        answers = ttk.Frame(self.label_frame)
        answers.pack()
        ttk.Button(answers, text="Yes, focused", command=lambda: self.answer(True)).pack(side="left", padx=4)
        ttk.Button(answers, text="No", command=lambda: self.answer(False)).pack(side="left", padx=4)

        hint = (
            f"Hotkeys: {cfg.get('hotkey_toggle')} start/stop, "
            f"{cfg.get('hotkey_focused_yes')} yes, {cfg.get('hotkey_focused_no')} no"
        )
        ttk.Label(self.root, text=hint, wraplength=300).grid(row=3, column=0, columnspan=2, padx=8, pady=8)

        self.hotkeys = HotkeyListener(
            {
                str(cfg.get("hotkey_toggle")): self.toggle,
                str(cfg.get("hotkey_focused_yes")): lambda: self.answer(True),
                str(cfg.get("hotkey_focused_no")): lambda: self.answer(False),
            }
        )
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

    def answer(self, focused: bool) -> None:
        self.controller.answer_label(focused)
        self.label_prompt.set("")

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

        while True:
            try:
                status = self.events.get_nowait()
            except queue.Empty:
                break
            camera_on = bool(status.get("camera_on"))
            self._set_camera_dot(camera_on)
            phase = status.get("phase", "")
            message = status.get("message", "")
            state = status.get("state", "unknown")
            if phase == "label":
                self.label_prompt.set("Focused right now? Y/N")
            if camera_on:
                self.status.set(f"Camera on · {phase} · {state}. {message}")
            else:
                self.status.set(message or "Camera off.")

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
