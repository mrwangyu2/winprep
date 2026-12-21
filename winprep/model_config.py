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
import time
from pathlib import Path

from .model_client import candidate_urls, probe_chat_completions

CONFIG_FILENAME = "model_config.json"

DEFAULTS = {
    "base_url": "https://api.ai.sohuno.com",
    "api_key": "U7ncj4WxO9R7JbHO",
    "api_name": "deepseek-flash",
}

_TEST_FIELDS = {"endpoint": "", "tested_ok": False, "tested_at": ""}
_COMPLETIONS_SUFFIX = "/chat/completions"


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

    def _read(self) -> dict:
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return {}
        return data if isinstance(data, dict) else {}

    def _write(self, data: dict) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def load(self) -> dict:
        cfg = dict(DEFAULTS)
        data = self._read()
        for key in DEFAULTS:
            val = data.get(key)
            if isinstance(val, str) and val.strip():
                cfg[key] = val.strip()
        return cfg

    def test_status(self) -> dict:
        """最近一次连通性测试：测通的端点、是否通过、测试时间。"""
        data = self._read()
        return {
            "endpoint": str(data.get("endpoint") or ""),
            "tested_ok": bool(data.get("tested_ok")),
            "tested_at": str(data.get("tested_at") or ""),
        }

    def pi_base_url(self) -> str:
        """pi 的 models.json 里用的 baseUrl：测通的端点去掉 /chat/completions；没测过取首选候选。"""
        endpoint = self.test_status()["endpoint"] or candidate_urls(self.load()["base_url"])[0]
        if endpoint.endswith(_COMPLETIONS_SUFFIX):
            return endpoint[: -len(_COMPLETIONS_SUFFIX)]
        return endpoint.rstrip("/")

    def view(self) -> dict:
        cfg = self.load()
        status = self.test_status()
        return {
            "base_url": cfg["base_url"],
            "api_key": cfg["api_key"],
            "api_name": cfg["api_name"],
            "masked_key": mask_key(cfg["api_key"]),
            "defaults": dict(DEFAULTS),
            "defaults_masked_key": mask_key(DEFAULTS["api_key"]),
            "endpoint": status["endpoint"],
            "tested_ok": status["tested_ok"],
            "tested_at": status["tested_at"],
            "pi_base_url": self.pi_base_url(),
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
        current = self.load()
        data = self._read()
        data.update(vals)
        if any(vals[key] != current[key] for key in DEFAULTS):
            data.update(_TEST_FIELDS)  # 连接参数变了，之前的测试结果作废
        self._write(data)
        return {"ok": True, "errors": [], "config": self.view()}

    def reset(self) -> dict:
        data = self._read()
        data.update(DEFAULTS)
        data.update(_TEST_FIELDS)
        self._write(data)
        return self.view()

    def mark_tested(self, endpoint: str) -> dict:
        """记下测通的端点（之后 pi 就用它）。"""
        data = self._read()
        endpoint = str(endpoint or "").strip()
        data.update(
            {
                "endpoint": endpoint,
                "tested_ok": bool(endpoint),
                "tested_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
        )
        self._write(data)
        return self.view()
