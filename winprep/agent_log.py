"""pi Agent 运行日志写入：会话结束（完成 / 终止）时把运行记录存进执行历史。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from .history import HistoryStore
from .run_record import build_record


class RunLogWriter:
    def __init__(self, data_dir: Path):
        self.history = HistoryStore(data_dir)

    def write(self, session) -> None:
        """把会话写成一条运行记录；任何失败都不影响执行流程。"""
        try:
            self.history.save(build_record(session, datetime.now()))
        except Exception:
            pass
