"""运行控制：工作线程、停止标志与确认信号的同步原语（不含业务状态）。"""

from __future__ import annotations

import threading

#: 尚无决策（用户还没点「允许继续 / 驳回」）
PENDING = object()


class RunControl:
    def __init__(self):
        self.lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._stop = False
        self._decision: bool | None = None
        self._confirm_event = threading.Event()

    # ------------------------------------------------------------ 线程
    def spawn(self, target, args=()) -> None:
        self._thread = threading.Thread(target=target, args=args, daemon=True)
        self._thread.start()

    def cancel_current(self) -> None:
        """通知当前线程停止并等待其退出，然后复位。"""
        self._stop = True
        self._decision = None
        self._confirm_event.set()
        thread = self._thread
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=1.5)
        self._stop = False
        self._confirm_event.clear()

    def arm(self) -> None:
        """为新一轮运行复位停止标志与确认信号。"""
        self._stop = False
        self._decision = None
        self._confirm_event.clear()

    @property
    def stop_requested(self) -> bool:
        return self._stop

    # ------------------------------------------------------------ 确认信号
    def submit_decision(self, allow: bool) -> None:
        self._decision = bool(allow)
        self._confirm_event.set()

    def take_decision(self):
        """取走用户决策：返回 True / False；被取消时为 None；尚无决策时为 PENDING。"""
        if not self._confirm_event.wait(0.05):
            return PENDING
        with self.lock:
            decision = self._decision
            self._decision = None
            self._confirm_event.clear()
            return decision
