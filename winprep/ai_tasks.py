"""AI 任务清单（winprep-agent-tasks.md）的公共接口。

解析实现在 task_parser，文件读写在 task_repository，默认模板见 default_tasks.md。
"""

from __future__ import annotations

from pathlib import Path

from .task_parser import POLICY_TITLE, parse_markdown, selected_categories
from .task_repository import (
    DEFAULT_TASKS_MD,
    TASKS_FILENAME,
    ensure_tasks_file,
    load_default_tasks,
    read_tasks_file,
    write_tasks_file,
)

__all__ = [
    "POLICY_TITLE",
    "TASKS_FILENAME",
    "DEFAULT_TASKS_MD",
    "load_default_tasks",
    "ensure_tasks_file",
    "read_tasks_file",
    "write_tasks_file",
    "parse_markdown",
    "selected_categories",
    "save_and_parse",
]


def save_and_parse(path: Path, content: str) -> dict:
    """校验并保存；解析有错误时拒绝写入。"""
    parsed = parse_markdown(content)
    if parsed["errors"]:
        return {"ok": False, "errors": parsed["errors"], "warnings": parsed["warnings"], "parsed": parsed}
    write_tasks_file(path, content)
    return {"ok": True, "errors": [], "warnings": parsed["warnings"], "parsed": parsed}
