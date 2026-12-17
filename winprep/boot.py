"""启动信息聚合：机器信息、基本配置摘要、模型配置、任务路径与默认目标。"""

from __future__ import annotations

from pathlib import Path

from .agent import DEFAULT_GOAL
from .machine import machine_info


def collect_boot_info(basic, model_config, tasks_path: Path) -> dict:
    return {
        "machine": machine_info(),
        "basic": basic.initial_summary(),
        "model": model_config.view(),
        "tasks_path": str(Path(tasks_path).resolve()),
        "default_goal": DEFAULT_GOAL,
    }
