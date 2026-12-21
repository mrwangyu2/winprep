"""pi 子进程：启动、逐行读 stdout、排空 stderr、超时看门狗与终止。

stdout 是严格的 JSONL：只按 LF 切分；stderr 持续读入环形缓冲，避免管道写满卡住 pi。
"""

from __future__ import annotations

import collections
import os
import subprocess
import threading
import time

IS_WINDOWS = os.name == "nt"
CREATE_NO_WINDOW = 0x08000000
_STDERR_KEEP = 200


class PiProcess:
    """一次 pi 调用。`on_line(line)` 在读线程里被逐行调用；`kill(reason)` 可从任意线程调用。"""

    def __init__(
        self,
        argv,
        *,
        cwd,
        env,
        hard_timeout: float = 180.0,
        idle_timeout: float = 90.0,
        on_line=None,
        on_stderr=None,
    ):
        self.argv = list(argv)
        self.cwd = str(cwd)
        self.env = dict(env or {})
        self.hard_timeout = float(hard_timeout or 0)
        self.idle_timeout = float(idle_timeout or 0)
        self.on_line = on_line
        self.on_stderr = on_stderr
        self.killed_reason: str | None = None
        self._stderr: collections.deque = collections.deque(maxlen=_STDERR_KEEP)
        self._proc: subprocess.Popen | None = None
        self._done = threading.Event()
        self._threads: list[threading.Thread] = []
        self._started_at = 0.0
        self._last_line = 0.0
        self._kill_lock = threading.Lock()

    # ------------------------------------------------------------------ 启动
    def start(self) -> None:
        flags = CREATE_NO_WINDOW if IS_WINDOWS else 0
        self._proc = subprocess.Popen(
            self.argv,
            cwd=self.cwd,
            env=self.env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=flags,
            close_fds=True,
        )
        self._started_at = self._last_line = time.monotonic()
        self._threads = [
            threading.Thread(target=self._read_stdout, name="pi-stdout", daemon=True),
            threading.Thread(target=self._read_stderr, name="pi-stderr", daemon=True),
            threading.Thread(target=self._watch, name="pi-watchdog", daemon=True),
        ]
        for thread in self._threads:
            thread.start()

    # ------------------------------------------------------------------ 读取
    def _read_stdout(self) -> None:
        stream = self._proc.stdout
        for raw in iter(stream.readline, b""):
            self._last_line = time.monotonic()
            line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            if self.on_line:
                try:
                    self.on_line(line)
                except Exception:  # 回调出错不能拖垮读线程
                    pass

    def _read_stderr(self) -> None:
        stream = self._proc.stderr
        for raw in iter(stream.readline, b""):
            line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            self._stderr.append(line)
            if self.on_stderr:
                try:
                    self.on_stderr(line)
                except Exception:
                    pass

    def _watch(self) -> None:
        while not self._done.is_set():
            if self._proc.poll() is not None:
                return
            now = time.monotonic()
            if self.hard_timeout and now - self._started_at > self.hard_timeout:
                self.kill("timeout")
                return
            if self.idle_timeout and now - self._last_line > self.idle_timeout:
                self.kill("idle")
                return
            self._done.wait(0.5)

    # ------------------------------------------------------------------ 终止
    def kill(self, reason: str = "user") -> None:
        with self._kill_lock:
            if self.killed_reason is None:
                self.killed_reason = reason
        proc = self._proc
        if proc is None or proc.poll() is not None:
            return
        if IS_WINDOWS:
            # pi 会派生 powershell / bash 子进程，先连同整棵进程树一起结束
            try:
                subprocess.run(
                    ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                    capture_output=True,
                    timeout=10,
                    creationflags=CREATE_NO_WINDOW,
                )
            except Exception:
                pass
        try:
            proc.terminate()
        except Exception:
            pass
        try:
            proc.wait(timeout=2)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    def wait(self, timeout: float | None = None) -> int:
        proc = self._proc
        if proc is None:
            return -1
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.kill("timeout")
            code = proc.wait()
        self._done.set()
        for thread in self._threads:
            thread.join(timeout=1.5)
        for stream in (proc.stdout, proc.stderr):
            try:
                if stream:
                    stream.close()
            except Exception:
                pass
        return code

    # ------------------------------------------------------------------ 结果
    @property
    def stderr_tail(self) -> list[str]:
        return list(self._stderr)
