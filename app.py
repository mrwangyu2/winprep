"""工欲 WinPrep · 入口（pywebview + Python）。

前端通过本地 HTTP 服务（127.0.0.1 随机端口）加载，并通过 /api/* 调用 Python 后端，
不依赖 pywebview 的 JS API 注入时序，避免「pywebview 未就绪」的启动竞态。

运行：
    python app.py
打包（单文件 exe，参考 Pulse 的做法）：
    build.cmd
可选环境变量：
    WINPREP_DEBUG=1   打开 pywebview 调试
    WINPREP_SMOKE=1   冒烟模式：窗口创建后等待前端就绪并自动关闭
"""

from __future__ import annotations

import functools
import os
import secrets
import sys
import threading
import traceback
from pathlib import Path
from typing import NamedTuple

import webview

from winprep.api import Api, rpc_handlers
from winprep.diagnostics import FrontendReadyTracker
from winprep.http_api import ApiRouter, WinPrepHandler, WinPrepServer
from winprep.smoke import SmokeRunner
from winprep.window_control import WindowController

APP_TITLE = "工欲 WinPrep · Windows 工作环境配置台 · 作者：wangyuxxx@gmail.com"


class LocalServer(NamedTuple):
    """create_server 的返回值：服务句柄与它持有的控制器。"""

    api: Api
    httpd: WinPrepServer
    url: str
    window_controller: WindowController
    diagnostics: FrontendReadyTracker


def create_server(base_dir: Path, web_dir: Path | None = None, api: Api | None = None) -> LocalServer:
    """组装并启动本地静态文件 + JSON API 服务。"""
    base_dir = Path(base_dir)
    web_dir = Path(web_dir) if web_dir is not None else base_dir / "web"
    if api is None:
        api = Api(base_dir)

    window_controller = WindowController()
    diagnostics = FrontendReadyTracker(base_dir / "data")
    handlers = rpc_handlers(api)
    handlers["window_control"] = window_controller.control
    handlers["frontend_ready"] = diagnostics.record

    token = secrets.token_urlsafe(16)
    handler = functools.partial(WinPrepHandler, directory=str(web_dir))
    httpd = WinPrepServer(("127.0.0.1", 0), handler, router=ApiRouter(handlers), token=token)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True, name="winprep-http").start()
    return LocalServer(
        api=api,
        httpd=httpd,
        url=f"http://127.0.0.1:{port}/index.html?token={token}",
        window_controller=window_controller,
        diagnostics=diagnostics,
    )


def _log_error(base_dir: Path, text: str) -> None:
    try:
        log_dir = base_dir / "data"
        log_dir.mkdir(parents=True, exist_ok=True)
        with (log_dir / "winprep-error.log").open("a", encoding="utf-8") as fh:
            fh.write(text + "\n")
    except Exception:
        pass


def resource_dir() -> Path:
    """只读资源目录（web/ 与默认任务清单）：打包成 exe 后是 PyInstaller 的解包目录。"""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent


def data_root() -> Path:
    """可写的数据根目录（其下的 data/ 存清单、配置与日志）：打包后是 exe 所在目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def main() -> None:
    base_dir = data_root()
    server = create_server(base_dir, web_dir=resource_dir() / "web")

    window = webview.create_window(
        APP_TITLE,
        url=server.url,
        width=1280,
        height=800,
        min_size=(1180, 760),
        frameless=True,
        easy_drag=False,
        background_color="#101514",
        text_select=False,
        resizable=True,
        confirm_close=False,
    )
    server.window_controller.window = window

    if os.environ.get("WINPREP_SMOKE") == "1":
        SmokeRunner(server.diagnostics, window).start()

    debug = os.environ.get("WINPREP_DEBUG") == "1"
    webview.settings["ALLOW_DOWNLOADS"] = True  # 允许「导出 Markdown」另存文件
    try:
        webview.start(debug=debug)
    except Exception:
        _log_error(base_dir, traceback.format_exc())
        raise
    finally:
        try:
            server.api.engine.stop()  # 窗口关闭时结束进行中的运行（会杀掉 pi 进程并留痕）
        except Exception:
            pass
        try:
            server.httpd.shutdown()
            server.httpd.server_close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
