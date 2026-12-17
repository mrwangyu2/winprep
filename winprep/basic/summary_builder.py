"""基本配置摘要的构建（纯函数，不涉及文件读写）。"""

from __future__ import annotations

from ..clock import now_hms


def _step_out(step: dict, ok: bool, detail: str) -> dict:
    return {
        "id": step["id"],
        "no": step["no"],
        "name": step["name"],
        "desc": step["desc"],
        "probe": step["probe"],
        "ok": ok,
        "detail": detail,
    }


def _group_modules(modules_meta: list[dict], steps: list[dict], results: dict[str, tuple[bool, str]]) -> list[dict]:
    modules = []
    for mod in modules_meta:
        steps_out = []
        for step in steps:
            if step["module"] != mod["id"]:
                continue
            ok, detail = results[step["id"]]
            steps_out.append(_step_out(step, ok, detail))
        ready = sum(1 for s in steps_out if s["ok"])
        modules.append(
            {
                "id": mod["id"],
                "title": mod["title"],
                "desc": mod["desc"],
                "steps": steps_out,
                "ready": ready,
                "total": len(steps_out),
            }
        )
    return modules


def _last_run_lines(modules: list[dict], checked_at: str) -> list[dict]:
    lines = []
    for m in modules:
        if m["ready"] == m["total"] and m["total"] > 0:
            text = f"{m['title']}检查完成：全部 {m['total']} 项已就绪"
        else:
            text = f"{m['title']}检查完成：{m['ready']} / {m['total']} 已就绪，待处理 {m['total'] - m['ready']} 项"
        lines.append({"time": checked_at, "text": text})
    return lines


def build_probe_summary(modules_meta: list[dict], steps: list[dict], safe_probe) -> dict:
    """逐个运行只读探针，汇总为可序列化的摘要。"""
    results = {step["id"]: safe_probe(step) for step in steps}
    modules = _group_modules(modules_meta, steps, results)
    ready_total = sum(m["ready"] for m in modules)
    total = sum(m["total"] for m in modules)
    checked_at = now_hms()
    return {
        "modules": modules,
        "stats": {"ready": ready_total, "total": total},
        "checked_at": checked_at,
        "last_run": _last_run_lines(modules, checked_at),
    }


def build_provisional_summary(modules_meta: list[dict], steps: list[dict]) -> dict:
    """首次启动时的占位状态：不执行任何探测，等待前端异步预检刷新。"""
    results = {step["id"]: (False, "尚未检查") for step in steps}
    modules = _group_modules(modules_meta, steps, results)
    return {
        "modules": modules,
        "stats": {"ready": 0, "total": sum(m["total"] for m in modules)},
        "checked_at": "--:--:--",
        "last_run": [],
    }
