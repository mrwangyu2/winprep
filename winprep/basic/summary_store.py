"""基本配置摘要的持久化（data/state.json）。"""

from __future__ import annotations

import json
from pathlib import Path


class SummaryStore:
    """把最近一次基本配置预检摘要保存到 data/state.json 并读回。"""

    def __init__(self, data_dir: Path):
        self.path = Path(data_dir) / "state.json"

    def save(self, summary: dict) -> None:
        try:
            state = {}
            if self.path.exists():
                state = json.loads(self.path.read_text(encoding="utf-8"))
            state["last_basic_summary_full"] = summary
            self.path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def read(self) -> dict | None:
        try:
            if not self.path.exists():
                return None
            data = json.loads(self.path.read_text(encoding="utf-8"))
            saved = data.get("last_basic_summary_full")
            if isinstance(saved, dict) and saved.get("modules"):
                return saved
        except Exception:
            pass
        return None
