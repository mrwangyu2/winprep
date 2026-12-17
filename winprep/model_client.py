"""OpenAI 兼容 Chat Completions 接口的最小连通性探测。

仅负责 HTTP 请求与响应解释；参数校验与配置存储在 model_config。
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request


def candidate_urls(base_url: str) -> list[str]:
    base = str(base_url or "").strip().rstrip("/")
    if base.endswith("/chat/completions"):
        return [base]
    if base.endswith("/v1"):
        return [base + "/chat/completions"]
    return [base + "/v1/chat/completions", base + "/chat/completions"]


def _extract_error_snippet(exc: urllib.error.HTTPError) -> str:
    """从 HTTP 错误响应体中尽量提取可读的错误说明。"""
    snippet = ""
    try:
        raw = exc.read(2048).decode("utf-8", errors="replace")
        try:
            data = json.loads(raw)
            err = data.get("error") if isinstance(data, dict) else None
            if isinstance(err, dict):
                snippet = str(err.get("message") or "")
            elif err:
                snippet = str(err)
            elif isinstance(data, dict) and data.get("message"):
                snippet = str(data["message"])
        except Exception:
            snippet = raw.strip()[:160]
    except Exception:
        pass
    return snippet


def _error_from_2xx_body(body: str) -> str:
    """2xx 响应里若带 error 字段且没有 choices，返回错误说明；否则返回空串。"""
    try:
        data = json.loads(body)
    except Exception:
        return ""
    if isinstance(data, dict) and data.get("error") and not data.get("choices"):
        err = data["error"]
        detail = err.get("message") if isinstance(err, dict) else str(err)
        return str(detail or "")
    return ""


def probe_chat_completions(
    base_url: str, api_key: str, api_name: str, timeout: float = 10.0
) -> dict:
    """向候选端点发送最小 Chat Completions 请求，返回 {ok, message, latency_ms, endpoint}。"""
    model = str(api_name).strip()
    payload = json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": "ping"}],
            "max_tokens": 1,
            "stream": False,
        }
    ).encode("utf-8")

    last_error = "连接失败"
    last_endpoint = ""
    for url in candidate_urls(base_url):
        last_endpoint = url
        req = urllib.request.Request(
            url,
            data=payload,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + str(api_key).strip(),
                "User-Agent": "WinPrep/1.0",
            },
        )
        started = time.time()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read(4096).decode("utf-8", errors="replace")
                ms = int((time.time() - started) * 1000)
                status = getattr(resp, "status", 200)
                if 200 <= status < 300:
                    detail = _error_from_2xx_body(body)
                    if detail:
                        return {
                            "ok": False,
                            "message": f"接口返回错误：{detail}",
                            "latency_ms": ms,
                            "endpoint": url,
                        }
                    return {
                        "ok": True,
                        "message": f"连接测试通过 · 模型 {model} · 延迟 {ms} ms",
                        "latency_ms": ms,
                        "endpoint": url,
                    }
                last_error = f"HTTP {status}"
        except urllib.error.HTTPError as exc:
            ms = int((time.time() - started) * 1000)
            snippet = _extract_error_snippet(exc)
            if exc.code == 404:
                last_error = f"HTTP 404（{url}）"
                continue  # 尝试另一个候选路径
            return {
                "ok": False,
                "message": f"接口返回 HTTP {exc.code}：{snippet or exc.reason}",
                "latency_ms": ms,
                "endpoint": url,
            }
        except Exception as exc:
            last_error = str(exc)
            break
    return {
        "ok": False,
        "message": f"无法连接模型接口：{last_error}",
        "latency_ms": None,
        "endpoint": last_endpoint,
    }
