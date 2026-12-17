"""任务清单 → 会话计划：读取清单，生成执行用的类别列表与界面用的进度行。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .task_parser import parse_markdown, selected_categories
from .task_repository import read_tasks_file


@dataclass
class TaskPlan:
    #: 仅含已勾选任务的类别（工作线程按此执行）
    selected: list[dict]
    #: 界面进度行（含未勾选类别的计数）
    categories: list[dict]
    counts: dict
    #: 清单任务总数与未勾选数
    totals: dict


def load_plan(tasks_path: Path) -> TaskPlan:
    parsed = parse_markdown(read_tasks_file(tasks_path))
    selected = selected_categories(parsed)

    categories = []
    for cat in parsed.get("categories", []):
        tasks = cat.get("tasks", [])
        if not tasks:
            continue
        checked = [t for t in tasks if t.get("checked")]
        categories.append(
            {
                "title": cat["title"],
                "count_checked": len(checked),
                "count_total": len(tasks),
                "state": "pending",
                "lamp": "pending",
                "meta": "待开始",
                "tasks": [t["name"] for t in checked],
            }
        )

    counts = {
        "categories": len(selected),
        "tasks": sum(len(c["tasks"]) for c in selected),
    }
    total_tasks = sum(len(cat.get("tasks", [])) for cat in parsed.get("categories", []))
    totals = {"tasks": total_tasks, "excluded": total_tasks - counts["tasks"]}
    return TaskPlan(selected=selected, categories=categories, counts=counts, totals=totals)
