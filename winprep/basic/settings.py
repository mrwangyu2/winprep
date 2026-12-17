"""data/settings.json 的统一读取。"""

from __future__ import annotations

import json
from pathlib import Path


class SettingsStore:
    """读取可选的用户配置（`software_packages_dir`、`ai_api_key`）。"""

    def __init__(self, data_dir: Path):
        self.path = Path(data_dir) / "settings.json"

    def _load(self) -> dict:
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def get(self, key: str) -> str:
        return str(self._load().get(key) or "").strip()
