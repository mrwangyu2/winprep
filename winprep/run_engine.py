"""任务执行引擎：按幂等原则让 pi Agent 一项一项地执行任务清单。

每一项任务：先只读检查 → 已完成则标为「已完成 · 跳过」并自动进入下一项；
未完成则停下来等用户点「执行这一步」→ 计划会改动系统时再确认一次 → 执行。
工作线程负责全部 pi 调用；对外的方法只投递命令（执行 / 确认 / 跳过 / 重试 / 继续）
与标志（暂停 / 停止 / 连续执行），并立即返回当前快照。
"""

from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path

from .ai_tasks import TASKS_FILENAME
from .history import HistoryStore
from .run_record import build_record
from .run_state import RunState
from .task_plan import PlanError, load_plan

_IDLE_COUNTS = {"total": 0, "done": 0, "skipped": 0, "failed": 0, "retried": 0, "pending": 0, "executed": 0}


class RunEngine:
    def __init__(self, data_dir, *, pi, history: HistoryStore, plan_loader=load_plan, tasks_path=None):
        self.data_dir = Path(data_dir)
        self.tasks_path = Path(tasks_path) if tasks_path else self.data_dir / TASKS_FILENAME
        self.pi = pi
        self.history = history
        self._plan_loader = plan_loader
        self._lock = threading.RLock()
        self._cond = threading.Condition(self._lock)
        self._state: RunState | None = None
        self._thread: threading.Thread | None = None
        self._pending: tuple | None = None
        self._stop = False
        self._generation = 0
        self._verdict: dict | None = None
        self._parsed = True
        self._approved: list = []
        self.continuous = False  # 「连续执行」开关：不跨重启保留，每次启动默认关闭

    # ================================================================== 对外
    def snapshot(self) -> dict:
        with self._lock:
            if self._state is None:
                return {
                    "id": "",
                    "status": "idle",
                    "paused": False,
                    "rerun": False,
                    "continuous": self.continuous,
                    "started_at": "",
                    "elapsed_ms": 0,
                    "rev": 0,
                    "counts": dict(_IDLE_COUNTS),
                    "categories": [],
                    "tasks": [],
                    "current": None,
                    "result": None,
                }
            snap = self._state.snapshot()
            snap["continuous"] = self.continuous
            return snap

    def summary(self) -> dict:
        with self._lock:
            if self._state is None:
                return {"status": "idle", "counts": dict(_IDLE_COUNTS)}
            return {"status": self._state.status, "counts": self._state.counts()}

    def start(self) -> dict:
        """开始（或重新开始）一轮执行：先取消上一轮，再从第 1 项检查起。"""
        with self._lock:
            old = self._thread
            if old is not None and old.is_alive():
                self._stop = True
                self._pending = None
                self._cond.notify_all()
        self.pi.cancel("user")
        if old is not None and old.is_alive():
            old.join(timeout=15)

        try:
            plan = self._plan_loader(self.tasks_path)
        except PlanError as exc:
            return self._reply(False, f"任务清单格式有误，请先在「任务配置」里修正：{exc}")
        if not plan.tasks:
            return self._reply(False, "任务清单里没有勾选的任务")

        with self._lock:
            self._generation += 1
            self._state = RunState.begin(plan, rerun=self._state is not None)
            self._stop = False
            self._pending = None
            self._verdict = None
            self._state.add_line(
                "plan", f"读取任务清单：{plan.counts['categories']} 个类别 · {plan.counts['tasks']} 项任务"
            )
            self._thread = threading.Thread(
                target=self._worker, args=(self._generation,), daemon=True, name="run-engine"
            )
            self._thread.start()
        return self._reply(True, "")

    def execute(self) -> dict:
        return self._command("execute", ("ready",))

    def confirm(self, allow) -> dict:
        return self._command("confirm", ("confirming",), bool(allow))

    def skip(self) -> dict:
        return self._command("skip", ("ready", "confirming", "failed", "paused"))

    def retry(self) -> dict:
        return self._command("retry", ("failed",))

    def resume(self) -> dict:
        return self._command("resume", ("paused",))

    def pause(self) -> dict:
        with self._lock:
            state = self._state
            if state is None or state.status not in ("checking", "confirming", "executing"):
                return self._reply(False, "当前没有正在执行的任务")
            state.status = "paused"
            if state.current is not None:
                state.current["state"] = "paused"
            state.add_line("info", "已暂停")
            self._pending = None
            self._cond.notify_all()
        self.pi.cancel("user")
        return self._reply(True, "已暂停")

    def stop(self) -> dict:
        with self._lock:
            state = self._state
            if state is None or state.status in ("finished", "stopped"):
                return self._reply(False, "没有进行中的运行")
            self._stop = True
            self._pending = None
            self._cond.notify_all()
        self.pi.cancel("user")
        return self._reply(True, "")

    def set_continuous(self, continuous) -> dict:
        """「连续执行」开关：开启后当前项完成后自动进入下一项，需要确认时自动允许；有任务未通过时仍会停下。"""
        with self._lock:
            self.continuous = bool(continuous)
            self._cond.notify_all()
        return self._reply(True, "")

    # ================================================================== 内部
    def _reply(self, ok: bool, message: str) -> dict:
        return {"ok": ok, "message": message, "state": self.snapshot()}

    def _command(self, name: str, allowed, *args) -> dict:
        with self._lock:
            state = self._state
            if state is None or state.status not in allowed:
                return self._reply(False, "当前状态不能执行此操作")
            self._pending = (name, *args)
            self._cond.notify_all()
            return self._reply(True, "")

    def _alive(self, gen: int) -> bool:
        return self._generation == gen and not self._stop

    def _line(self, state: RunState, gen: int, kind: str, text: str) -> None:
        with self._lock:
            if self._generation == gen:
                state.add_line(kind, text)

    def _auto_command(self, state: RunState, name: str):
        """连续执行开启、且没有暂停时，返回要自动投递的命令；否则返回 None。"""
        return (name,) if self.continuous and state.status != "paused" else None

    def _auto_confirm(self, state: RunState, summary: str) -> bool:
        """连续执行开启时的自动确认：不弹确认条，只记一行时间线。"""
        state.current["confirm"] = None
        state.add_line("ok", f"已确认（连续执行）：{summary}")
        return True

    def _wait(self, gen: int, auto_command=None):
        """阻塞到有用户命令（或自动命令）为止；运行被停止或被新一轮取代时返回 None。

        用户投递的命令优先；没有用户命令时，auto_command() 在持锁状态下被调用，
        返回非 None 就当作命令（连续执行开启时用来自动继续）。
        """
        with self._lock:
            while True:
                if not self._alive(gen):
                    return None
                command, self._pending = self._pending, None
                if command is not None:
                    return command
                if auto_command is not None:
                    automatic = auto_command()
                    if automatic is not None:
                        return automatic
                self._cond.wait(0.2)

    def _skip(self, state: RunState, key: str, reason: str) -> None:
        state.add_line("info", f"已跳过：{state.by_key[key].name}（{reason}）")
        state.mark_terminal(key, "skipped", reason)

    # ------------------------------------------------------------------ 工作线程
    def _worker(self, gen: int) -> None:
        state = self._state
        try:
            self._loop(state, gen)
        except Exception as exc:  # 工作线程不能吞异常
            with self._lock:
                state.add_line("info", f"运行出错：{exc}")
            self._finish(state, stopped=True)

    def _loop(self, state: RunState, gen: int) -> None:
        while True:
            with self._lock:
                if not self._alive(gen):
                    return self._finish(state, stopped=True)
                if state.cursor >= len(state.order):
                    return self._finish(state)
                key = state.order[state.cursor]
                state.begin_task(key)

            outcome = self._check(state, gen, key)
            if outcome == "stopped":
                return self._finish(state, stopped=True)
            if outcome in ("done", "next"):
                continue

            # 未完成：等用户点「执行这一步」或「跳过这一步」；连续执行开启时自动继续
            while True:
                command = self._wait(gen, auto_command=lambda: self._auto_command(state, "execute"))
                if command is None:
                    return self._finish(state, stopped=True)
                if command[0] == "skip":
                    with self._lock:
                        self._skip(state, key, "用户跳过")
                    break
                if command[0] != "execute":
                    continue

                decision = self._confirm(state, gen, key)
                if decision is None:
                    return self._finish(state, stopped=True)
                if decision is False:
                    break

                while True:  # 执行 / 重试
                    result = self._execute(state, gen, key)
                    if result in ("ok", "next"):
                        break
                    if result == "stopped":
                        return self._finish(state, stopped=True)
                    command = self._wait(gen)  # 未通过：等「重试这一步」或「跳过这一步」
                    if command is None:
                        return self._finish(state, stopped=True)
                    if command[0] == "skip":
                        with self._lock:
                            self._skip(state, key, "未通过后跳过")
                        break
                    if command[0] != "retry":
                        continue
                break

    # ------------------------------------------------------------------ 检查
    def _check(self, state: RunState, gen: int, key: str) -> str:
        """返回 done / next（已跳过）/ ready（未完成，等用户）/ stopped。"""
        task = state.by_key[key]
        while True:
            with self._lock:
                if not self._alive(gen):
                    return "stopped"
                state.status = "checking"
                state.set_task(key, "checking")
                state.current["check"] = {
                    "text": task.check_text,
                    "verdict": "unknown",
                    "detail": "正在检查…",
                    "parsed": False,
                    "state": "running",
                }
            res = self.pi.check(task, state.plan.policy, on_line=lambda kind, text: self._line(state, gen, kind, text))
            with self._lock:
                if not self._alive(gen):
                    return "stopped"
                if state.status == "paused":  # 检查途中被暂停
                    command = self._wait(gen)
                    if command is None:
                        return "stopped"
                    if command[0] == "skip":
                        self._skip(state, key, "暂停后跳过")
                        return "next"
                    if command[0] == "resume":
                        state.status = "checking"
                        state.add_line("info", "继续检查")
                    continue

                verdict = res["verdict"]
                if res["ok"] and verdict["verdict"] == "done":
                    summary = verdict.get("summary") or ""
                    state.add_line("ok", f"已完成 · 跳过：{task.name}" + (f"（{summary}）" if summary else ""))
                    state.mark_terminal(key, "done_skipped", summary)
                    return "done"

                state.current["check"] = {
                    "text": verdict.get("check_text") or task.check_text,
                    "verdict": "not_done",
                    "detail": verdict.get("summary") or "未完成",
                    "parsed": bool(res.get("parsed")),
                    "state": "ok" if res.get("parsed") else "fault",
                }
                state.current["plan"] = [dict(row) for row in (verdict.get("plan") or task.rows)]
                self._verdict = verdict
                self._parsed = bool(res.get("parsed"))
                state.set_task(key, "ready")
                state.status = "ready"
                return "ready"

    # ------------------------------------------------------------------ 确认
    def _confirm(self, state: RunState, gen: int, key: str):
        """返回 True（允许）/ False（驳回或跳过，任务记为已跳过）/ None（运行被停止）。"""
        verdict = self._verdict or {}
        summary = verdict.get("confirm_summary") or state.by_key[key].name
        self._approved = [dict(row) for row in state.current["plan"]]
        if not (verdict.get("writes") or not self._parsed):
            return True  # 计划不改系统，或结果无法解析时不需要单独确认

        asked = False
        while True:
            with self._lock:
                if not self._alive(gen):
                    return None
                if state.status == "paused":
                    pass  # 暂停中：等继续 / 跳过，不要改回 confirming
                elif self.continuous:
                    return self._auto_confirm(state, summary)
                else:
                    state.current["confirm"] = {"summary": summary}
                    state.set_task(key, "confirming")
                    state.status = "confirming"
                    if not asked:
                        state.add_line("ask", f"等待确认：{summary}")
                        asked = True
            command = self._wait(gen, auto_command=lambda: self._auto_command(state, "auto_confirm"))
            if command is None:
                return None
            if command[0] == "auto_confirm":
                with self._lock:
                    if state.status == "paused":
                        continue
                    return self._auto_confirm(state, summary)
            if command[0] == "confirm":
                with self._lock:
                    state.current["confirm"] = None
                    if command[1]:
                        state.add_line("ok", f"已确认：{summary}")
                        return True
                    state.add_line("info", f"已驳回：跳过「{state.by_key[key].name}」")
                    state.mark_terminal(key, "skipped", "已驳回")
                    return False
            if command[0] == "skip":
                with self._lock:
                    self._skip(state, key, "用户跳过")
                return False
            if command[0] == "resume":
                with self._lock:
                    state.status = "confirming"

    # ------------------------------------------------------------------ 执行
    def _execute(self, state: RunState, gen: int, key: str) -> str:
        """返回 ok / failed / next（暂停后跳过）/ stopped。"""
        task = state.by_key[key]
        while True:
            with self._lock:
                if not self._alive(gen):
                    return "stopped"
                state.set_task(key, "executing")
                state.status = "executing"
                state.add_line("plan", f"开始执行：{task.name}")
            res = self.pi.execute(
                task, self._approved, state.plan.policy, on_line=lambda kind, text: self._line(state, gen, kind, text)
            )
            with self._lock:
                if not self._alive(gen):
                    return "stopped"
                if state.status == "paused":  # 执行途中被暂停
                    command = self._wait(gen)
                    if command is None:
                        return "stopped"
                    if command[0] == "skip":
                        self._skip(state, key, "暂停后跳过")
                        return "next"
                    if command[0] == "resume":
                        state.status = "executing"
                        state.add_line("info", "继续执行（从这一项重新开始）")
                    continue

                result = res.get("result") or {}
                if res.get("ok"):
                    summary = result.get("summary") or ""
                    state.add_line("ok", "已完成并复检" + (f"：{summary}" if summary else ""))
                    state.mark_terminal(key, "executed", summary)
                    return "ok"

                reason = result.get("reason") or res.get("error") or "执行失败"
                state.current["failure"] = reason
                state.tasks[key]["failed_once"] = True
                state.add_line("info", f"未通过：{reason}")
                state.set_task(key, "failed", reason)
                state.status = "failed"
                return "failed"

    # ------------------------------------------------------------------ 收尾
    def _finish(self, state: RunState, stopped: bool = False) -> None:
        with self._lock:
            if state.finished_dt is not None:
                return
            state.finished_dt = datetime.now()
            if stopped or self._stop:
                state.status = "stopped"
                state.result = "stopped"
                state.add_line("info", "运行已停止")
            else:
                counts = state.counts()
                skipped = sum(1 for key in state.order if state.tasks[key]["state"] == "skipped")
                state.result = "rejected" if skipped else "completed"
                state.status = "finished"
                if counts["total"] and counts["executed"] == 0 and counts["done"] == counts["total"]:
                    state.add_line("ok", f"全部 {counts['total']} 项任务都已完成（本次全部跳过）")
                else:
                    state.add_line("ok", f"全部 {counts['total']} 项任务处理完毕，记录已保存")
            state.current = None
            state.current_key = None
            record = build_record(state, state.finished_dt)
        self.history.save(record)
