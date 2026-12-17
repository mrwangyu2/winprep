"""AI 任务清单 Markdown 的解析与校验（纯函数，不涉及文件读写）。

行分类（classify_line）与状态推进（parse_markdown）分离：
先由 classify_line 把每一行归类，再由 parse_markdown 按当前类别/任务状态生成模型与校验信息。
"""

from __future__ import annotations

import re

POLICY_TITLE = "确认策略"

_TASK_RE = re.compile(r"^(\s*)[-*]\s+\[([ xX])\]\s*(.*)$")
_SUB_RE = re.compile(r"^(\s+)[-*]\s+(.+)$")
_BULLET_RE = re.compile(r"^(\s*)[-*]\s+(.+)$")
_LIKE_TASK_RE = re.compile(r"^\s*[-*]\s*\[")


def classify_line(line: str) -> tuple[str, dict]:
    """把一行归类为 (类型, 载荷)。

    类型：blank / title / h2 / quote / task / bad_checkbox / sub / bullet / text
    """
    stripped = line.strip()
    if not stripped:
        return "blank", {}
    if stripped.startswith("# ") and not line.startswith(" "):
        return "title", {"text": stripped[2:].strip()}
    if stripped.startswith("## "):
        return "h2", {"text": stripped[3:].strip()}
    if stripped.startswith(">"):
        return "quote", {"text": stripped[1:].strip()}
    m = _TASK_RE.match(line)
    if m:
        return "task", {"checked": m.group(2).lower() == "x", "name": m.group(3).strip()}
    if _LIKE_TASK_RE.match(line):
        return "bad_checkbox", {}
    m_sub = _SUB_RE.match(line)
    if m_sub:
        return "sub", {"text": m_sub.group(2).strip()}
    m_bullet = _BULLET_RE.match(line)
    if m_bullet:
        return "bullet", {"text": m_bullet.group(2).strip()}
    return "text", {"text": stripped}


def _empty_result() -> dict:
    return {
        "ok": False,
        "errors": [],
        "warnings": [],
        "title": "AI 任务清单",
        "notes": "",
        "confirm_policy": [],
        "categories": [],
        "stats": {"categories": 0, "selected": 0, "excluded": 0, "total": 0},
    }


def _compute_stats(categories: list[dict]) -> dict:
    selected = sum(1 for c in categories for t in c["tasks"] if t["checked"])
    excluded = sum(1 for c in categories for t in c["tasks"] if not t["checked"])
    return {
        "categories": len(categories),
        "selected": selected,
        "excluded": excluded,
        "total": selected + excluded,
    }


def _structural_errors(content: str, categories: list[dict]) -> list[str]:
    if not content.strip():
        return ["清单内容为空，请至少保留一个 ## 类别"]
    if not categories:
        return ["至少需要一个 ## 类别（例如 ## 卸载清理）"]
    return []


def parse_markdown(content: str) -> dict:
    """解析 Markdown 任务清单，返回结构化结果；不抛异常。"""
    result = _empty_result()
    errors: list[str] = result["errors"]
    warnings: list[str] = result["warnings"]
    notes: list[str] = []
    policy: list[str] = []
    categories: list[dict] = []

    title = ""
    current: dict | None = None  # 当前类别
    in_policy = False  # 是否处于「确认策略」小节
    last_task: dict | None = None

    lines = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    for idx, raw in enumerate(lines, start=1):
        kind, data = classify_line(raw.rstrip())

        if kind == "blank":
            continue

        if kind == "title":
            if not title:
                title = data["text"] or "AI 任务清单"

        elif kind == "h2":
            name = data["text"]
            current = None
            last_task = None
            in_policy = False
            if not name:
                errors.append(f"第 {idx} 行：## 后面需要类别名称")
            elif name == POLICY_TITLE:
                in_policy = True
            else:
                current = {"title": name, "tasks": []}
                categories.append(current)

        elif kind == "quote":
            if data["text"]:
                notes.append(data["text"])

        elif kind == "task":
            if not data["name"]:
                errors.append(f"第 {idx} 行：复选框后面需要任务名称")
            elif in_policy:
                errors.append(f"第 {idx} 行：确认策略下应写普通条目，而不是复选框任务")
            elif current is None:
                errors.append(f"第 {idx} 行：任务必须写在 ## 类别 之下")
            else:
                last_task = {"checked": data["checked"], "name": data["name"], "sub": []}
                current["tasks"].append(last_task)

        elif kind == "bad_checkbox":
            errors.append(f"第 {idx} 行：复选框格式应为 - [x] 或 - [ ]")

        elif kind == "sub" and current is not None:
            if last_task is not None:
                last_task["sub"].append(data["text"])
            else:
                warnings.append(f"第 {idx} 行：子项前没有对应任务，已忽略")

        elif kind == "bullet":
            if in_policy:
                policy.append(data["text"])
            elif current is None:
                warnings.append(f"第 {idx} 行：列表项不在任何类别下，已忽略")
            else:
                warnings.append(f"第 {idx} 行：类别下的普通列表项建议写成缩进的子项（  - 说明）")

        else:  # text
            warnings.append(f"第 {idx} 行：未识别的行，已忽略")

    errors.extend(_structural_errors(content, categories))

    result.update(
        {
            "ok": not errors,
            "title": title or "AI 任务清单",
            "notes": "\n".join(notes),
            "confirm_policy": policy,
            "categories": categories,
            "stats": _compute_stats(categories),
        }
    )
    return result


def selected_categories(parsed: dict) -> list[dict]:
    """返回包含至少一个已勾选任务的类别（保持顺序）。"""
    out = []
    for cat in parsed.get("categories", []):
        tasks = [t for t in cat.get("tasks", []) if t.get("checked")]
        if tasks:
            out.append({"title": cat["title"], "tasks": tasks})
    return out
