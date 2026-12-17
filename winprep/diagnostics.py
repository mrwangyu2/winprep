"""前端就绪诊断记录（冒烟测试与排障用）。"""

from __future__ import annotations

import json
from pathlib import Path


class FrontendReadyTracker:
    """记录前端回报的启动诊断信息，并落盘到 data/frontend_ready.json。"""

    def __init__(self, data_dir: Path):
        self.path = Path(data_dir) / "frontend_ready.json"
        self.info: dict | None = None

    def record(self, info=None) -> dict:
        self.info = info if isinstance(info, dict) else {}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps(self.info, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except Exception:
            pass
        return {"ok": True}
