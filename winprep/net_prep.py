"""翻墙准备项（AI 执行页顶部状态条里的一项）。

只负责：检查客户端是否已安装 → 需要时运行 data/software_packages 里的安装包 → 验证海外站点连通性。
登录、订阅与开启代理由用户自己完成。
"""

from __future__ import annotations

import copy
import threading
import time
from pathlib import Path

from .basic.client_installer import ClientInstaller
from .basic.connectivity import ConnectivityChecker
from .basic.detection import find_installed_app
from .basic.packages import SoftwarePackages
from .basic.settings import SettingsStore
from .elevate import is_admin

ROWS = [
    {"text": "检查 BoostNet 或 Ninja Desktop 是否已经安装", "tag": "只读"},
    {"text": "没有安装时，运行 data\\software_packages 里的安装包", "tag": "需要联网"},
    {"text": "验证海外站点能不能访问", "tag": "自动复检"},
]

_BOOSTNET_PATTERNS = ["*boostnet*.exe", "*boostnet*.msi"]
_NINJA_PATTERNS = ["*ninja*desktop*.exe", "*ninja*desktop*.msi", "*ninja*.exe", "*ninja*.msi"]


def probe_boostnet() -> tuple[bool, str]:
    ok, detail = find_installed_app(["boostnet"], ["boostnet", "boostnet.exe"])
    return ok, detail if ok else "未检测到 BoostNet 客户端"


def probe_ninja() -> tuple[bool, str]:
    ok, detail = find_installed_app(["ninja desktop"], ["ninja-desktop", "ninjadesktop"])
    return ok, detail if ok else "未检测到 Ninja Desktop"


class NetPrep:
    def __init__(self, data_dir, *, packages=None, installer=None, connectivity=None, admin=None):
        self.data_dir = Path(data_dir)
        self.packages = packages or SoftwarePackages(self.data_dir, SettingsStore(self.data_dir))
        self.installer = installer or ClientInstaller(self.packages)
        self.connectivity = connectivity or ConnectivityChecker()
        self._admin = admin or is_admin
        self._lock = threading.RLock()
        self._busy: dict | None = None
        self._result: dict | None = None
        self._cache: dict | None = None

    # ------------------------------------------------------------------ 状态
    def _probe(self) -> dict:
        boost_ok, boost_detail = probe_boostnet()
        ninja_ok, ninja_detail = probe_ninja()
        conn_ok, conn_detail = self.connectivity.probe()
        return {
            "boostnet": {"ok": boost_ok, "detail": boost_detail},
            "ninja": {"ok": ninja_ok, "detail": ninja_detail},
            "conn": {"ok": conn_ok, "detail": conn_detail},
        }

    def _build(self, clients: dict) -> dict:
        ok = clients["conn"]["ok"]
        return {
            "checked": True,
            "ok": ok,
            "label": "海外站点可以访问" if ok else "海外站点连不上 · 装软件时要用",
            "detail": clients["conn"]["detail"],
            "clients": clients,
            "rows": copy.deepcopy(ROWS),
            "result": copy.deepcopy(self._result),
            "busy": copy.deepcopy(self._busy),
            "admin": bool(self._admin()),
        }

    def state(self, refresh: bool = True) -> dict:
        with self._lock:
            if not refresh:
                if self._cache is not None:
                    return copy.deepcopy(self._cache)
                return {
                    "checked": False,
                    "ok": False,
                    "label": "正在检测网络…",
                    "detail": "",
                    "clients": {},
                    "rows": copy.deepcopy(ROWS),
                    "result": copy.deepcopy(self._result),
                    "busy": copy.deepcopy(self._busy),
                    "admin": bool(self._admin()),
                }
        clients = self._probe()  # 探测不持锁：连通性检查最长 4 秒
        with self._lock:
            self._cache = self._build(clients)
            return copy.deepcopy(self._cache)

    # ------------------------------------------------------------------ 执行
    def run(self) -> dict:
        with self._lock:
            if self._busy:
                return {"ok": False, "started": False, "message": "上一步还在执行，请稍候", "state": copy.deepcopy(self._cache)}
            self._busy = {"started_at": time.strftime("%H:%M:%S"), "log": []}
            self._result = None
        threading.Thread(target=self._worker, daemon=True, name="net-prep").start()
        return {"ok": True, "started": True, "state": self.state(refresh=False)}

    def _log(self, text: str) -> None:
        with self._lock:
            if self._busy is not None:
                self._busy["log"].append(str(text))

    def _worker(self) -> None:
        try:
            result = self._apply()
        except Exception as exc:  # 后台线程不能把异常吞掉
            result = {"ok": False, "message": f"执行出错：{exc}"}
        with self._lock:
            result["at"] = time.strftime("%H:%M:%S")
            self._result = result
            self._busy = None
            self._cache = None

    def _apply(self) -> dict:
        self._log("检查 BoostNet / Ninja Desktop 是否已经安装")
        boost_ok, boost_detail = probe_boostnet()
        ninja_ok, ninja_detail = probe_ninja()
        if boost_ok or ninja_ok:
            installed = "；".join(d for ok, d in ((boost_ok, boost_detail), (ninja_ok, ninja_detail)) if ok)
            self._log("已安装：" + installed)
        else:
            ok, message = self.installer.install("BoostNet 客户端", _BOOSTNET_PATTERNS, probe_boostnet)
            self._log(message)
            if not ok:
                ok, message = self.installer.install("Ninja Desktop", _NINJA_PATTERNS, probe_ninja)
                self._log(message)
            if not ok:
                return {"ok": False, "message": message}
        self._log("验证海外站点能不能访问")
        ok, detail = self.connectivity.probe()
        if ok:
            return {"ok": True, "message": f"海外站点可以访问（{detail}）"}
        return {
            "ok": False,
            "message": f"客户端已就绪，但海外站点还连不上（{detail}）· 请先登录并开启代理，再点「执行这一步」重新验证",
        }
