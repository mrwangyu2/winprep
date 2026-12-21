"""启动信息聚合：机器信息、基础配置向导、翻墙准备项、模型配置、任务路径。

启动时不做慢探测：向导与准备项先返回「尚未检测」的占位状态，进入对应页面时再探测。
"""

from __future__ import annotations

from . import __version__, app_title, version_label
from .machine import machine_info


def collect_boot_info(api) -> dict:
    return {
        "version": __version__,
        "version_label": version_label(),
        "title": app_title(),
        "machine": machine_info(),
        "setup": api.wizard.state(refresh=False),
        "model": api.model_config.view(),
        "net": api.net.state(refresh=False),
        "tasks_path": str(api.tasks_path.resolve()),
        "run": api.run_summary(),
    }
