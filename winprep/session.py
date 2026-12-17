"""pi Agent 会话状态：状态迁移、事件、类别进度与对外快照（不含线程与 I/O）。"""

from __future__ import annotations

import copy
from datetime import datetime

from .clock import now_hms

TERMINAL_STATUSES = ("done", "stopped", "idle")

_LAMP_BY_STATE = {
    "active": "active",
    "waiting": "active",
    "done": "ok",
    "skipped": "skipped",
    "pending": "pending",
}


class SessionState:
    """一次 pi Agent 运行会话的全部业务状态；所有状态迁移都集中在这里。"""

    def __init__(
        self,
        session_id: str,
        goal: str,
        started_at: str,
        categories: list[dict],
        counts: dict,
        started_dt: datetime | None = None,
        totals: dict | None = None,
    ):
        self.id = session_id
        self.goal = goal
        self.started_at = started_at
        self.started_dt = started_dt or datetime.now()
        self.categories = categories
        self.counts = counts
        #: 清单任务总数与未勾选数（界面显示「N / M 项待执行」）
        self.totals = dict(totals) if totals is not None else {"tasks": int(counts.get("tasks", 0)), "excluded": 0}
        self.status = "running"
        self.paused = False
        self.events: list[dict] = []
        self.confirmation: dict | None = None

    @classmethod
    def idle(cls) -> "SessionState":
        session = cls("", "", "--:--:--", [], {"categories": 0, "tasks": 0})
        session.status = "idle"
        return session

    @classmethod
    def begin(cls, goal: str, categories: list[dict], counts: dict, totals: dict | None = None) -> "SessionState":
        started = datetime.now()
        return cls(
            started.strftime("%Y%m%d%H%M%S%f"),
            goal,
            started.strftime("%H:%M:%S"),
            categories,
            counts,
            started_dt=started,
            totals=totals,
        )

    @property
    def active(self) -> bool:
        return self.status not in TERMINAL_STATUSES

    # ------------------------------------------------------------ 状态迁移
    def add_event(self, kind: str, text: str) -> None:
        self.events.append({"time": now_hms(), "kind": kind, "text": text})

    def set_category(self, title: str, state: str, meta: str) -> None:
        lamp = _LAMP_BY_STATE.get(state, "pending")
        for cat in self.categories:
            if cat["title"] == title:
                cat["state"] = state
                cat["lamp"] = lamp
                cat["meta"] = meta

    def wait_confirm(self, confirmation: dict, title: str) -> None:
        """进入等待确认：挂起确认卡片并标记类别。"""
        self.confirmation = confirmation
        self.status = "waiting_confirm"
        self.set_category(title, "waiting", "执行中 · 等待确认")

    def decide(self) -> None:
        """用户已答复（决策内容由 RunControl 传递）：解除暂停并回到执行中。"""
        self.paused = False
        self.status = "running"

    def resume(self) -> None:
        """工作线程已取走决策：撤下确认卡片。"""
        self.confirmation = None
        self.status = "paused" if self.paused else "running"

    def pause(self) -> None:
        self.paused = True
        self.status = "paused"

    def unpause(self) -> None:
        self.paused = False
        self.status = "waiting_confirm" if self.confirmation else "running"

    def complete(self) -> None:
        """运行结束：工作线程已退出，无论是否停在暂停上都落到终态 done。"""
        self.status = "done"
        self.paused = False

    def stop(self) -> None:
        self.status = "stopped"
        self.confirmation = None

    # ------------------------------------------------------------ 对外快照
    def snapshot(self) -> dict:
        """返回只含公开字段的深拷贝（不含解析结果等内部数据）。"""
        return copy.deepcopy(
            {
                "id": self.id,
                "goal": self.goal,
                "started_at": self.started_at,
                "status": self.status,
                "paused": self.paused,
                "events": self.events,
                "categories": self.categories,
                "confirmation": self.confirmation,
                "counts": self.counts,
                "totals": self.totals,
            }
        )
