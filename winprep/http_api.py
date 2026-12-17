"""本地 HTTP 服务：静态文件处理器 + JSON RPC 端点。

传输层只做 HTTP 相关的事：token 鉴权、请求体解析、把 /api/<name> 分发给已注册的处理器。
业务方法由 app.py 在组装时注册（Api 的公开方法 + 窗口控制 + 前端诊断）。
"""

from __future__ import annotations

import http.server
import json
import urllib.parse


class ApiRouter:
    """按名称分发已注册的处理器；未注册的名称抛出 LookupError。"""

    def __init__(self, handlers: dict):
        self._handlers = dict(handlers)

    @property
    def methods(self) -> set[str]:
        return set(self._handlers)

    def dispatch(self, name: str, params: list):
        handler = self._handlers.get(name)
        if handler is None:
            raise LookupError(name)
        return handler(*params)


def send_json(request, payload: dict, status: int = 200) -> None:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request.send_response(status)
    request.send_header("Content-Type", "application/json; charset=utf-8")
    request.send_header("Content-Length", str(len(data)))
    request.send_header("Cache-Control", "no-store")
    request.end_headers()
    try:
        request.wfile.write(data)
    except Exception:
        pass


class JsonRpcEndpoint:
    """处理 POST /api/<name>：鉴权 → 读取参数 → 分发 → 回写 JSON 信封。"""

    def __init__(self, router: ApiRouter, token: str):
        self._router = router
        self._token = token

    def handle(self, request, path: str) -> None:
        if not path.startswith("/api/"):
            request.send_error(404)
            return
        if not self._authorized(request):
            return
        name = path[len("/api/"):]
        if name == "ping":
            send_json(request, {"ok": True, "result": "pong"})
            return
        if name not in self._router.methods:
            send_json(request, {"ok": False, "error": f"unknown method: {name}"}, 404)
            return
        params = self._read_params(request)
        if params is None:
            return
        try:
            result = self._router.dispatch(name, params)
        except Exception as exc:  # pragma: no cover - 防御
            send_json(request, {"ok": False, "error": str(exc)}, 500)
            return
        send_json(request, {"ok": True, "result": result})

    def _authorized(self, request) -> bool:
        if request.headers.get("X-WinPrep-Token", "") != self._token:
            send_json(request, {"ok": False, "error": "forbidden"}, 403)
            return False
        return True

    def _read_params(self, request) -> list | None:
        length = int(request.headers.get("Content-Length") or 0)
        raw = request.rfile.read(length) if length > 0 else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8") or "{}")
            params = payload.get("params") or []
            if not isinstance(params, list):
                raise ValueError("params must be a list")
            return params
        except Exception as exc:
            send_json(request, {"ok": False, "error": f"bad request: {exc}"}, 400)
            return None


class WinPrepHandler(http.server.SimpleHTTPRequestHandler):
    """静态文件服务；POST 交给 JSON RPC 端点。"""

    def log_message(self, format, *args):  # noqa: A002
        pass

    def do_POST(self):  # noqa: N802
        self.server.rpc.handle(self, urllib.parse.urlsplit(self.path).path)


class WinPrepServer(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, addr, handler, *, router: ApiRouter, token: str):
        super().__init__(addr, handler)
        self.rpc = JsonRpcEndpoint(router, token)
