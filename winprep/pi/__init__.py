"""pi Agent 适配层：定位 pi 命令、启动进程、解析 JSON 事件。

应用只通过 `PiRunner` 与 pi 交互；`agent_dir` / `command` / `process` / `events` / `prompts`
分别负责配置目录、命令行、进程、事件映射与提示词。
"""

from .runner import PiRunner

__all__ = ["PiRunner"]
