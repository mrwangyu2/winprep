"""运行记录：把一次运行整理成可存储的记录，并渲染为 Markdown。

记录是纯数据（dict）。result：completed 已完成 / rejected 含驳回（有任务被跳过）/ stopped 已终止。
任务状态见 run_state；failed_count 是最终未通过（未通过后跳过）的任务数，重试后完成的记在 retried_count。
"""

from __future__ import annotations

import json
from datetime import datetime

from .run_state import DONE_STATES, is_final_failure, is_retried_success

RESULT_COMPLETED = "completed"
RESULT_REJECTED = "rejected"
RESULT_STOPPED = "stopped"

RESULT_LABELS = {
    RESULT_COMPLETED: "已完成",
    RESULT_REJECTED: "含驳回",
    RESULT_STOPPED: "已终止",
}

TASK_LABELS = {
    "done_skipped": "已完成 · 跳过",
    "executed": "本次已完成",
    "skipped": "已跳过",
    "failed": "未通过",
    "pending": "未执行",
    "checking": "检查中",
    "ready": "待执行",
    "confirming": "等待确认",
    "executing": "执行中",
    "paused": "已暂停",
}


def format_duration(ms) -> str:
    """250000 → '4 分 10 秒'。"""
    total = max(0, int(ms or 0)) // 1000
    return f"{total // 60} 分 {total % 60} 秒"


def build_record(state, finished: datetime) -> dict:
    """从运行状态生成记录（纯数据，不含 I/O）。"""
    counts = state.counts()
    status = "done" if state.status == "finished" else "stopped"
    result = state.result or (RESULT_STOPPED if status == "stopped" else RESULT_COMPLETED)

    tasks = []
    for key in state.order:
        entry = state.tasks[key]
        tasks.append(
            {
                "key": key,
                "index": entry["index"],
                "category": entry["category"],
                "name": entry["name"],
                "state": entry["state"],
                "detail": entry["detail"],
                "duration_ms": entry["duration_ms"],
                "failed": bool(entry["failed_once"]),
            }
        )

    categories = []
    for cat in state.plan.categories:
        entries = [state.tasks[key] for key in cat["keys"]]
        done = sum(1 for e in entries if e["state"] in DONE_STATES)
        skipped = sum(1 for e in entries if e["state"] == "skipped")
        failed = sum(1 for e in entries if is_final_failure(e))
        retried = sum(1 for e in entries if is_retried_success(e))
        if done == len(entries):
            cat_state = "done"
        elif skipped:
            cat_state = "skipped"
        else:
            cat_state = "pending"
        meta = f"完成 {done} · 跳过 {skipped}"
        if failed:
            meta += f" · 未通过 {failed}"
        if retried:
            meta += f" · 重试后完成 {retried}"
        categories.append(
            {
                "title": cat["title"],
                "count_checked": len(entries),
                "count_total": len(entries),
                "state": cat_state,
                "meta": meta,
                "done": done,
                "skipped": skipped,
                "failed": failed,
                "retried": retried,
            }
        )

    final_failed = counts["failed"]
    retried_count = counts["retried"]
    summary = f"任务清单 {counts['total']} 项 · 完成 {counts['done']} · 跳过 {counts['skipped']}"
    if final_failed:
        summary += f" · 未通过 {final_failed}"
    if retried_count:
        summary += f" · 重试后完成 {retried_count}"
    if status == "stopped":
        summary += " · 已终止"

    started = state.started_dt
    return {
        "id": state.id,
        "started_at": started.strftime("%Y-%m-%d %H:%M:%S"),
        "finished_at": finished.strftime("%Y-%m-%d %H:%M:%S"),
        "duration_ms": max(0, int((finished - started).total_seconds() * 1000)),
        "goal": summary,  # 兼容旧记录的字段名
        "summary": summary,
        "status": status,
        "result": result,
        "failed_count": final_failed,
        "retried_count": retried_count,
        "counts": {**counts, "categories": len(categories), "tasks": counts["total"]},
        "categories": categories,
        "tasks": tasks,
        "events": [dict(event) for event in state.events],
    }


def render_markdown(record: dict) -> str:
    """渲染为可读的 Markdown；末尾附带 ```json 记录数据块供历史列表解析。"""
    result_label = RESULT_LABELS.get(record["result"], record["result"])
    failed = int(record.get("failed_count") or 0)
    if failed:
        result_label += f" · 含未通过 {failed} 项"
    counts = record["counts"]
    lines = [
        f"# pi Agent 运行记录 · {record['started_at']}",
        "",
        f"**{record.get('summary') or record['goal']}**",
        "",
        "## 运行信息",
        "",
        "| 项 | 值 |",
        "|---|---|",
        f"| 记录 ID | {record['id']} |",
        f"| 开始 | {record['started_at']} |",
        f"| 结束 | {record['finished_at']} |",
        f"| 用时 | {format_duration(record['duration_ms'])} |",
        f"| 结果 | {result_label} |",
        f"| 任务 | {counts.get('categories', len(record['categories']))} 类 · {counts.get('tasks', 0)} 项 |",
        "",
        "## 任务结果",
        "",
    ]
    tasks = record.get("tasks") or []
    for cat in record["categories"]:
        lines.append(f"### {cat['title']}（{cat.get('meta', '')}）")
        lines.append("")
        for task in tasks:
            if task.get("category") == cat["title"]:
                label = TASK_LABELS.get(task.get("state"), task.get("state", ""))
                detail = f"（{task['detail']}）" if task.get("detail") else ""
                lines.append(f"- {label}：{task.get('name', '')}{detail}")
        lines.append("")
    lines += ["## 执行时间线", ""]
    for event in record["events"]:
        lines.append(f"- `{event['time']}` **{event['kind'].upper()}** {event['text']}")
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
