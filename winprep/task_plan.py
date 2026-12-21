"""任务清单 → 逐项任务计划。

把解析后的 Markdown 清单摊平成一串任务。每一项带上：
- 验收标准（`验收：` 子项）：执行前「先检查」就是按它判断是否已经完成；
- 现状提示（`现状：` 子项）：只作参考，检查时要自己核对；
- 「这一步会做」的行：来自清单子项，带性质标签（只读 / 需要管理员 / 需要联网）。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .task_parser import parse_markdown
from .task_repository import read_tasks_file

MAX_ROWS = 5
MAX_ROW_TEXT = 80

_READONLY_PREFIXES = ("核对", "检查", "确认", "查看", "列出", "说明", "不碰", "保留", "现状", "回滚")
_NET_WORDS = ("下载", "联网", "在线", "github", "winget", "npm", "pip", "官网", "releases", "安装包")


class PlanError(Exception):
    """任务清单格式有误，无法生成计划。"""

    def __init__(self, errors):
        self.errors = [str(e) for e in errors] or ["任务清单格式有误"]
        super().__init__("；".join(self.errors))


@dataclass(frozen=True)
class PlanTask:
    key: str  # 「类别序号 + 任务序号」，同一份清单多次运行保持不变
    index: int  # 在已勾选任务里的序号（从 1 开始）
    category: str
    name: str
    sub: tuple  # 清单子项原文
    check_text: str  # 验收标准
    current_hint: str  # 现状提示
    method: str  # 方式说明
    rows: tuple  # ({"text": str, "tag": str}, ...)
    writes: bool  # 这些动作是否会改动系统


@dataclass
class TaskPlan:
    tasks: list
    categories: list  # [{"title", "keys", "total"}]
    counts: dict  # {"categories", "tasks", "excluded", "total"}
    policy: list  # 确认策略
    notes: str


def tag_for(text: str) -> str:
    """给一行子项标上性质。"""
    body = str(text or "").strip()
    if body.startswith(_READONLY_PREFIXES):
        return "只读"
    lowered = body.lower()
    if any(word in lowered for word in _NET_WORDS):
        return "需要联网"
    return "需要管理员"  # 其余动作都会改动系统，按需要管理员处理


def _clean(raw) -> str:
    text = str(raw or "").strip()
    if text.startswith("- "):
        text = text[2:].strip()
    return text


def split_sub(sub) -> dict:
    """按前缀把子项分成 验收 / 现状 / 方式 / 动作。"""
    parts = {"check": [], "hint": [], "method": [], "actions": []}
    for raw in sub or []:
        text = _clean(raw)
        if not text:
            continue
        if text.startswith("验收："):
            parts["check"].append(text[3:].strip())
        elif text.startswith("现状："):
            parts["hint"].append(text[3:].strip())
        elif text.startswith("方式："):
            parts["method"].append(text[3:].strip())
        else:
            parts["actions"].append(text)
    return parts


def _rows_for(name: str, actions: list) -> list:
    rows = []
    for text in actions[:MAX_ROWS]:
        shown = text if len(text) <= MAX_ROW_TEXT else text[: MAX_ROW_TEXT - 1] + "…"
        rows.append({"text": shown, "tag": tag_for(text)})
    if len(actions) > MAX_ROWS:
        rows.append({"text": f"还有 {len(actions) - MAX_ROWS} 项", "tag": "只读"})
    if not rows:
        rows.append({"text": name, "tag": tag_for(name)})
    return rows


def build_plan(parsed: dict) -> TaskPlan:
    tasks: list[PlanTask] = []
    categories: list[dict] = []
    index = 0
    all_categories = parsed.get("categories") or []
    for ci, cat in enumerate(all_categories):
        cat_tasks = cat.get("tasks") or []
        if not cat_tasks:
            continue
        title = str(cat.get("title") or "").strip()
        keys = []
        for ti, task in enumerate(cat_tasks):
            if not task.get("checked"):
                continue
            index += 1
            key = f"c{ci}t{ti}"
            keys.append(key)
            name = str(task.get("name") or "").strip()
            parts = split_sub(task.get("sub"))
            rows = _rows_for(name, parts["actions"])
            tasks.append(
                PlanTask(
                    key=key,
                    index=index,
                    category=title,
                    name=name,
                    sub=tuple(_clean(s) for s in task.get("sub") or [] if _clean(s)),
                    check_text="；".join(parts["check"]) or f"「{name}」是否已经完成",
                    current_hint="；".join(parts["hint"]),
                    method="；".join(parts["method"]),
                    rows=tuple(rows),
                    writes=any(row["tag"] != "只读" for row in rows),
                )
            )
        if keys:
            categories.append({"title": title, "keys": keys, "total": len(keys)})
    total_tasks = sum(len(cat.get("tasks") or []) for cat in all_categories)
    counts = {
        "categories": len(categories),
        "tasks": len(tasks),
        "excluded": total_tasks - len(tasks),
        "total": total_tasks,
    }
    return TaskPlan(
        tasks=tasks,
        categories=categories,
        counts=counts,
        policy=[_clean(p) for p in parsed.get("confirm_policy") or [] if _clean(p)],
        notes=str(parsed.get("notes") or ""),
    )


def load_plan(tasks_path: Path) -> TaskPlan:
    parsed = parse_markdown(read_tasks_file(tasks_path))
    if not parsed.get("ok"):
        raise PlanError(parsed.get("errors") or ["任务清单格式有误"])
    return build_plan(parsed)
