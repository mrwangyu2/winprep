"""一次运行的状态（纯数据 + 迁移），不碰线程与 IO。

运行级状态：checking → ready → confirming → executing → checking（下一项）… → finished，
另有 paused / stopped / failed（当前任务未通过，等重试或跳过）。
任务级状态：pending / checking / ready / confirming / executing / paused /
done_skipped（已完成 · 跳过）/ executed（本次已完成）/ skipped（已跳过）/ failed（未通过）。
"""

from __future__ import annotations

from datetime import datetime

DONE_STATES = ("done_skipped", "executed")
TERMINAL_STATES = ("done_skipped", "executed", "skipped")


def is_final_failure(entry: dict) -> bool:
    """最终未通过：未通过过，而且最后没有完成（被跳过或停在未通过）。"""
    return bool(entry["failed_once"]) and entry["state"] not in DONE_STATES


def is_retried_success(entry: dict) -> bool:
    """未通过后重试成功（最后的状态是已完成）。"""
    return bool(entry["failed_once"]) and entry["state"] in DONE_STATES


def _clock() -> str:
    return datetime.now().strftime("%H:%M:%S")


class RunState:
    def __init__(self, run_id: str, plan, started_dt: datetime | None = None, rerun: bool = False):
        self.id = run_id
        self.plan = plan
        self.started_dt = started_dt or datetime.now()
        self.rerun = bool(rerun)  # 开始这一轮之前已经有过一轮
        self.finished_dt: datetime | None = None
        self.status = "checking"
        self.result: str | None = None
        self.cursor = 0
        self.order = [task.key for task in plan.tasks]
        self.by_key = {task.key: task for task in plan.tasks}
        self.tasks = {
            task.key: {
                "key": task.key,
                "index": task.index,
                "category": task.category,
                "name": task.name,
                "state": "pending",
                "detail": "",
                "failed_once": False,
                "started_at": None,
                "finished_at": None,
                "duration_ms": 0,
            }
            for task in plan.tasks
        }
        self.current_key: str | None = None
        self.current: dict | None = None
        self.events: list[dict] = []
        self.rev = 0
        self._done_run = 0  # 当前任务之前连续「已完成 · 跳过」的项数

    @classmethod
    def begin(cls, plan, rerun: bool = False) -> "RunState":
        return cls(datetime.now().strftime("%Y%m%d%H%M%S%f"), plan, rerun=rerun)

    # ------------------------------------------------------------------ 时间线
    def add_line(self, kind: str, text: str) -> None:
        line = {"time": _clock(), "kind": kind, "text": str(text)}
        if self.current is not None:
            self.current["log"].append(dict(line))
        self.events.append({**line, "task": self.current_key})
        self.rev += 1

    # ------------------------------------------------------------------ 任务迁移
    def begin_task(self, key: str) -> None:
        task = self.by_key[key]
        entry = self.tasks[key]
        entry["state"] = "checking"
        entry["started_at"] = datetime.now()
        self.current_key = key
        self.current = {
            "key": key,
            "index": task.index,
            "category": task.category,
            "name": task.name,
            "state": "checking",
            "check": {
                "text": task.check_text,
                "verdict": "unknown",
                "detail": "正在检查…",
                "parsed": False,
                "state": "running",
            },
            "plan": [dict(row) for row in task.rows],
            "confirm": None,
            "log": [],
            "failure": None,
            "skipped_before": self._done_run,
            "started_at": datetime.now(),
        }
        self.add_line("plan", f"读取任务：{task.name}")
        if self._done_run:
            self.add_line("info", f"已跳过 · 先检查了前 {self._done_run} 项，都已完成，没有重复执行")

    def set_task(self, key: str, state: str, detail: str = "") -> None:
        entry = self.tasks[key]
        entry["state"] = state
        if detail:
            entry["detail"] = detail
        if self.current is not None and self.current_key == key:
            self.current["state"] = state

    def mark_terminal(self, key: str, state: str, detail: str = "") -> None:
        """任务落到终态（已完成 · 跳过 / 本次已完成 / 已跳过），游标移到下一项。"""
        self.set_task(key, state, detail)
        entry = self.tasks[key]
        entry["finished_at"] = datetime.now()
        if entry["started_at"]:
            entry["duration_ms"] = max(
                0, int((entry["finished_at"] - entry["started_at"]).total_seconds() * 1000)
            )
        # 连续「已完成 · 跳过」的项数：遇到不是跳过的任务就清零
        self._done_run = self._done_run + 1 if state == "done_skipped" else 0
        self.cursor += 1
        self.current = None
        self.current_key = None

    # ------------------------------------------------------------------ 统计
    def counts(self) -> dict:
        counts = {"total": len(self.order), "done": 0, "skipped": 0, "failed": 0, "retried": 0, "pending": 0, "executed": 0}
        for key in self.order:
            entry = self.tasks[key]
            state = entry["state"]
            if state in DONE_STATES:
                counts["done"] += 1
            if state == "executed":
                counts["executed"] += 1
            elif state == "skipped":
                counts["skipped"] += 1
            elif state == "pending":
                counts["pending"] += 1
            # failed 只数最终没有完成的；未通过后重试成功的记在 retried
            if is_final_failure(entry):
                counts["failed"] += 1
            elif is_retried_success(entry):
                counts["retried"] += 1
        return counts

    # ------------------------------------------------------------------ 快照
    def _status_text(self, elapsed: str) -> str:
        return {
            "checking": f"正在检查 · {elapsed}",
            "ready": "检查完成 · 等待你点「执行这一步」",
            "confirming": f"等待确认 · {elapsed}",
            "executing": f"正在执行 · {elapsed}",
            "failed": f"未通过 · {elapsed}",
            "paused": "已暂停",
        }.get(self.status, "")

    def snapshot(self) -> dict:
        now = datetime.now()
        end = self.finished_dt or now
        elapsed_ms = max(0, int((end - self.started_dt).total_seconds() * 1000))
        counts = self.counts()

        categories = []
        for cat in self.plan.categories:
            states = [self.tasks[key]["state"] for key in cat["keys"]]
            done = sum(1 for state in states if state in DONE_STATES)
            if all(state in TERMINAL_STATES for state in states) and done == len(states):
                cat_state = "done"
            elif any(state != "pending" for state in states):
                cat_state = "active"
            else:
                cat_state = "pending"
            categories.append({"title": cat["title"], "total": cat["total"], "done": done, "state": cat_state})

        current = None
        if self.current is not None:
            source = self.current
            seconds = max(0, int((now - source["started_at"]).total_seconds()))
            elapsed = f"{seconds // 60:02d}:{seconds % 60:02d}"
            current = {
                "key": source["key"],
                "index": source["index"],
                "category": source["category"],
                "name": source["name"],
                "state": source["state"],
                "check": dict(source["check"]),
                "plan": [dict(row) for row in source["plan"]],
                "confirm": dict(source["confirm"]) if source["confirm"] else None,
                "log": [dict(line) for line in source["log"]],
                "log_total": len(source["log"]),
                "failure": source["failure"],
                "skipped_before": source["skipped_before"],
                "elapsed": elapsed,
                "status_text": self._status_text(elapsed),
            }

        return {
            "id": self.id,
            "status": self.status,
            "paused": self.status == "paused",
            "rerun": self.rerun,
            "started_at": self.started_dt.strftime("%Y-%m-%d %H:%M:%S"),
            "elapsed_ms": elapsed_ms,
            "rev": self.rev,
            "counts": counts,
            "categories": categories,
            "tasks": [
                {
                    "key": key,
                    "index": self.tasks[key]["index"],
                    "category": self.tasks[key]["category"],
                    "name": self.tasks[key]["name"],
                    "state": self.tasks[key]["state"],
                }
                for key in self.order
            ],
            "current": current,
            "result": {"result": self.result, "failed": counts["failed"], "retried": counts["retried"]}
            if self.result
            else None,
        }
