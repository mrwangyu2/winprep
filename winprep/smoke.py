"""WINPREP_SMOKE=1 冒烟模式：等待前端就绪后输出结果并自动关闭窗口。"""

from __future__ import annotations

import json
import threading
import time


class SmokeRunner:
    def __init__(self, diagnostics, window, timeout: float = 12.0):
        self.diagnostics = diagnostics
        self.window = window
        self.timeout = timeout

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True, name="winprep-smoke").start()

    def _run(self) -> None:
        deadline = time.time() + self.timeout
        while time.time() < deadline and self.diagnostics.info is None:
            time.sleep(0.2)
        try:
            print(
                "WINPREP_SMOKE_READY:",
                json.dumps(self.diagnostics.info, ensure_ascii=True),
                flush=True,
            )
        except Exception as exc:
            print("WINPREP_SMOKE_READY_ERROR:", exc, flush=True)
        time.sleep(0.2)
        try:
            self.window.destroy()
        except Exception:
            pass
