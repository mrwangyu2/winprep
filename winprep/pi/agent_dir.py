"""pi 使用的独立配置目录（data/pi-agent）。

WinPrep 不改动用户自己的 `~/.pi`：每次运行都用 `--agent-dir` 指向这里，
models.json / settings.json 由模型连接配置生成；API Key 只经环境变量传入，不写进任何文件。
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from .prompts import CHECK_SYSTEM, EXECUTE_SYSTEM, VERIFY_SYSTEM

PROVIDER_ID = "winprep"
API_KEY_ENV = "WINPREP_PI_API_KEY"

_PROMPTS = {"check": CHECK_SYSTEM, "execute": EXECUTE_SYSTEM, "verify": VERIFY_SYSTEM}


class PiAgentDir:
    def __init__(self, data_dir: Path):
        # 必须是绝对路径：pi 的工作目录是 work/，相对路径会被解析到错误位置
        self.root = Path(data_dir).resolve() / "pi-agent"

    # ------------------------------------------------------------------ 路径
    def paths(self) -> dict:
        prompts = self.root / "prompts"
        return {
            "dir": self.root,
            "models": self.root / "models.json",
            "settings": self.root / "settings.json",
            "work": self.root / "work",
            "prompts": {name: prompts / f"{name}.md" for name in _PROMPTS},
        }

    # ------------------------------------------------------------------ 写入
    def write(self, base_url: str, api_name: str) -> dict:
        """按模型配置重写 models.json / settings.json / 提示词，返回 paths()。"""
        paths = self.paths()
        paths["dir"].mkdir(parents=True, exist_ok=True)
        paths["work"].mkdir(parents=True, exist_ok=True)
        paths["prompts"]["check"].parent.mkdir(parents=True, exist_ok=True)

        model_id = str(api_name or "").strip()
        models = {
            "$schema": "https://pi.dev/schemas/models.schema.json",
            "providers": {
                PROVIDER_ID: {
                    "name": "WinPrep 模型",
                    "baseUrl": str(base_url or "").strip().rstrip("/"),
                    "api": "openai-completions",
                    "authHeader": True,
                    "apiKey": "$" + API_KEY_ENV,
                    "models": [
                        {
                            "id": model_id,
                            "name": model_id,
                            "reasoning": False,
                            "input": ["text"],
                            "contextWindow": 128000,
                            "maxTokens": 8192,
                            "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0},
                        }
                    ],
                }
            },
        }
        settings = {
            "$schema": "https://pi.dev/schemas/settings.schema.json",
            "defaultProvider": PROVIDER_ID,
            "defaultModel": model_id,
            "defaultThinkingLevel": "off",
            "defaultTools": ["read", "bash", "edit", "write"],
            "defaultProjectTrust": "never",
            "quietStartup": True,
            "enableAnalytics": False,
            "httpIdleTimeoutMs": 120000,
            "retry": {
                "enabled": True,
                "maxRetries": 1,
                "baseDelayMs": 2000,
                "provider": {"timeoutMs": 120000, "maxRetries": 0},
            },
            "compaction": {"enabled": False},
        }
        paths["models"].write_text(json.dumps(models, ensure_ascii=False, indent=2), encoding="utf-8")
        paths["settings"].write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
        for name, text in _PROMPTS.items():
            paths["prompts"][name].write_text(text, encoding="utf-8")
        return paths

    # ------------------------------------------------------------------ 环境
    def env(self, api_key: str, extra_paths=()) -> dict:
        """pi 子进程的环境变量：继承当前环境，附加密钥、离线开关与 PATH 补充。"""
        env = dict(os.environ)
        env[API_KEY_ENV] = str(api_key or "")
        env["PI_OFFLINE"] = "1"  # 不做 pi.dev 的版本检查与模型目录刷新
        env["NO_COLOR"] = "1"
        path_parts = [p for p in env.get("PATH", "").split(os.pathsep) if p]
        for extra in extra_paths:
            if extra and str(extra) not in path_parts:
                path_parts.insert(0, str(extra))
        env["PATH"] = os.pathsep.join(path_parts)
        return env
