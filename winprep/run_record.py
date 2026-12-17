"""运行记录：把一次 pi Agent 会话整理成可存储的记录，并渲染为 Markdown。

记录是纯数据（dict），字段：
    id / started_at / finished_at / duration_ms / goal / status / result /
    counts / categories[] / events[]
result：completed 已完成 / rejected 含驳回 / stopped 已终止。
"""

from __future__ import annotations

import json
from datetime import datetime

RESULT_COMPLETED = "completed"
RESULT_REJECTED = "rejected"
RESULT_STOPPED = "stopped"

RESULT_LABELS = {
    RESULT_COMPLETED: "已完成",
    RESULT_REJECTED: "含驳回",
    RESULT_STOPPED: "已终止",
}

# 会话里的类别状态 → 记录里的三态；其余（pending / active / waiting）都算未完成
_CATEGORY_STATES = {"done": "done", "skipped": "skipped"}


def format_duration(ms) -> str:
    """250000 → '4 分 10 秒'。"""
    total = max(0, int(ms or 0)) // 1000
    return f"{total // 60} 分 {total % 60} 秒"


def build_record(session, finished: datetime) -> dict:
    """从会话状态生成运行记录（纯数据，不含 I/O）。"""
    status = "done" if session.status == "done" else "stopped"
    categories = [
        {
            "title": cat["title"],
            "count_checked": cat.get("count_checked", 0),
            "count_total": cat.get("count_total", 0),
            "state": _CATEGORY_STATES.get(cat.get("state"), "pending"),
            "meta": cat.get("meta", ""),
        }
        for cat in session.categories
    ]
    if status == "stopped":
        result = RESULT_STOPPED
    elif any(c["state"] == "skipped" for c in categories):
        result = RESULT_REJECTED
    else:
        result = RESULT_COMPLETED

    started = session.started_dt
    return {
        "id": session.id,
        "started_at": started.strftime("%Y-%m-%d %H:%M:%S"),
        "finished_at": finished.strftime("%Y-%m-%d %H:%M:%S"),
        "duration_ms": max(0, int((finished - started).total_seconds() * 1000)),
        "goal": session.goal,
        "status": status,
        "result": result,
        "counts": dict(session.counts),
        "categories": categories,
        "events": [dict(ev) for ev in session.events],
    }


def render_markdown(record: dict) -> str:
    """渲染为可读的 Markdown；末尾附带 ```json 记录数据块供历史列表解析。"""
    lines = [
        f"# pi Agent 运行记录 · {record['started_at']}",
        "",
        f"**任务目标**：{record['goal']}",
        "",
        "## 运行信息",
        "",
        "| 项 | 值 |",
        "|---|---|",
        f"| 记录 ID | {record['id']} |",
        f"| 开始 | {record['started_at']} |",
        f"| 结束 | {record['finished_at']} |",
        f"| 用时 | {format_duration(record['duration_ms'])} |",
        f"| 结果 | {RESULT_LABELS.get(record['result'], record['result'])} |",
        f"| 任务 | {record['counts']['categories']} 类 · {record['counts']['tasks']} 项 |",
        "",
        "## 执行时间线",
        "",
    ]
    for ev in record["events"]:
        lines.append(f"- `{ev['time']}` **{ev['kind'].upper()}** {ev['text']}")
    lines += ["", "## 任务状态", ""]
    for cat in record["categories"]:
        lines.append(f"- {cat['title']}：{cat['meta']}（{cat['count_checked']} 项）")
    lines += [
        "",
        "## 记录数据",
        "",
        "```json",
        json.dumps(record, ensure_ascii=False, indent=2),
        "```",
        "",
    ]
    return "\n".join(lines)
