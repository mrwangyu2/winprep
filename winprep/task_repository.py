"""AI 任务清单文件的读写（data/winprep-agent-tasks.md 与默认模板）。"""

from __future__ import annotations

from pathlib import Path

TASKS_FILENAME = "winprep-agent-tasks.md"

_DEFAULT_TEMPLATE = Path(__file__).with_name("default_tasks.md")


def load_default_tasks() -> str:
    return _DEFAULT_TEMPLATE.read_text(encoding="utf-8")


DEFAULT_TASKS_MD = load_default_tasks()


def ensure_tasks_file(path: Path) -> Path:
    """若清单文件不存在则写入默认清单。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(DEFAULT_TASKS_MD, encoding="utf-8")
    return path


def read_tasks_file(path: Path) -> str:
    path = ensure_tasks_file(path)
    return path.read_text(encoding="utf-8")


def write_tasks_file(path: Path, content: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not content.endswith("\n"):
        content += "\n"
    path.write_text(content, encoding="utf-8")
