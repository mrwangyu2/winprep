"""pi Agent 模型连接配置（base_url / api_key / api_name）。

默认值与 Doop 设计「05 AI 任务 · 模型连接」一致：
    Base URL : https://api.ai.sohuno.com
    API Key  : U7ncj4WxO9R7JbHO（界面掩码显示为 U7nc••••••••••HO）
    api-name : deepseek-flash
配置保存在 data/model_config.json，仅保存在本机。
网络连通性探测实现位于 model_client。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .model_client import candidate_urls, probe_chat_completions

CONFIG_FILENAME = "model_config.json"

DEFAULTS = {
    "base_url": "https://api.ai.sohuno.com",
    "api_key": "U7ncj4WxO9R7JbHO",
    "api_name": "deepseek-flash",
}


def mask_key(key: str) -> str:
    """U7ncj4WxO9R7JbHO -> U7nc••••••••••HO"""
    key = str(key or "")
    if not key:
        return ""
    if len(key) <= 6:
        return "•" * len(key)
    return key[:4] + "•" * max(4, len(key) - 6) + key[-2:]


def validate(base_url: str, api_key: str, api_name: str) -> list[str]:
    errors: list[str] = []
    base = str(base_url or "").strip()
    if not base:
        errors.append("Base URL 不能为空")
    elif not re.match(r"^https?://", base, re.I):
        errors.append("Base URL 需以 http:// 或 https:// 开头")
    if not str(api_key or "").strip():
        errors.append("API Key 不能为空")
    if not str(api_name or "").strip():
        errors.append("api-name 不能为空")
    return errors


def test_connection(base_url: str, api_key: str, api_name: str, timeout: float = 10.0) -> dict:
    """校验参数并向 OpenAI 兼容的 Chat Completions 接口发送一次最小请求。"""
    errors = validate(base_url, api_key, api_name)
    if errors:
        return {"ok": False, "message": "；".join(errors), "latency_ms": None, "endpoint": ""}
    return probe_chat_completions(base_url, api_key, api_name, timeout=timeout)


class ModelConfig:
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.path = self.data_dir / CONFIG_FILENAME

    def load(self) -> dict:
        cfg = dict(DEFAULTS)
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    for key in DEFAULTS:
                        val = data.get(key)
                        if isinstance(val, str) and val.strip():
                            cfg[key] = val.strip()
            except Exception:
                pass
        return cfg

    def view(self) -> dict:
        cfg = self.load()
        return {
            "base_url": cfg["base_url"],
            "api_key": cfg["api_key"],
            "api_name": cfg["api_name"],
            "masked_key": mask_key(cfg["api_key"]),
            "defaults": dict(DEFAULTS),
            "defaults_masked_key": mask_key(DEFAULTS["api_key"]),
        }

    def save(self, base_url: str, api_key: str, api_name: str) -> dict:
        errors = validate(base_url, api_key, api_name)
        if errors:
            return {"ok": False, "errors": errors, "config": self.view()}
        vals = {
            "base_url": str(base_url).strip().rstrip("/"),
            "api_key": str(api_key).strip(),
            "api_name": str(api_name).strip(),
        }
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(vals, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"ok": True, "errors": [], "config": self.view()}

    def reset(self) -> dict:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(DEFAULTS, ensure_ascii=False, indent=2), encoding="utf-8")
        return self.view()
