"""AI_API_KEY 用户环境变量的探测与写入。"""

from __future__ import annotations

import os

from ..winenv import read_user_env, write_user_env
from .settings import SettingsStore


class AiEnvStep:
    def __init__(self, settings: SettingsStore):
        self.settings = settings

    def probe(self) -> tuple[bool, str]:
        val = read_user_env("AI_API_KEY")
        if val:
            return True, f"AI_API_KEY 已写入用户环境变量（长度 {len(val)}）"
        return False, "未检测到 AI_API_KEY 用户环境变量"

    def apply(self) -> tuple[bool, str]:
        key = os.environ.get("WINPREP_AI_API_KEY", "").strip() or self.settings.get("ai_api_key")
        if not key:
            return (
                False,
                "未提供 API 密钥：请设置环境变量 WINPREP_AI_API_KEY，"
                "或在 data/settings.json 写入 {\"ai_api_key\": \"...\"} 后重试",
            )
        write_user_env("AI_API_KEY", key)
        ok, detail = self.probe()
        return ok, f"已写入 AI_API_KEY 到用户环境变量；{detail}"
