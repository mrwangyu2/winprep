"""翻墙连通性验证（访问 google generate_204）。"""

from __future__ import annotations

import time
import urllib.request

from .constants import CONNECTIVITY_URL


class ConnectivityChecker:
    def __init__(self, url: str = CONNECTIVITY_URL, timeout: float = 4.0):
        self.url = url
        self.timeout = timeout

    def probe(self) -> tuple[bool, str]:
        try:
            req = urllib.request.Request(
                self.url, method="GET", headers={"User-Agent": "WinPrep/1.0"}
            )
            t0 = time.time()
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                ms = int((time.time() - t0) * 1000)
                if resp.status == 204:
                    return True, f"HTTP 204 · {ms} ms"
                return False, f"HTTP {resp.status} · {ms} ms"
        except Exception as exc:
            return False, f"无法访问 google.com/generate_204：{exc}"

    def apply(self) -> tuple[bool, str]:
        ok, detail = self.probe()
        if ok:
            return True, f"翻墙连通性正常：{detail}"
        return (
            False,
            f"翻墙连通性检测未通过（{detail}）：请先登录 BoostNet / Ninja Desktop 并开启代理后重试",
        )
