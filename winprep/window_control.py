"""桌面窗口控制（最小化 / 最大化 / 关闭）。"""

from __future__ import annotations


class WindowController:
    def __init__(self, window=None):
        self.window = window

    def control(self, action) -> dict:
        win = self.window
        if win is None:
            return {"ok": False}
        try:
            if action == "minimize":
                win.minimize()
            elif action == "maximize":
                win.maximize()
            elif action == "close":
                win.destroy()
            return {"ok": True}
        except Exception as exc:  # pragma: no cover - 依赖真实窗口
            return {"ok": False, "error": str(exc)}
