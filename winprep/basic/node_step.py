"""Node.js 的探测与安装。"""

from __future__ import annotations

from ..proc import run_cmd, which
from .constants import NODE_PACKAGE_ID
from .winget_installer import WingetInstaller


class NodeStep:
    def __init__(self, winget: WingetInstaller):
        self.winget = winget

    def probe(self) -> tuple[bool, str]:
        exe = which("node")
        if not exe:
            return False, "未找到 node 命令"
        code, out, err = run_cmd([exe, "-v"], timeout=10)
        if code == 0 and out:
            return True, f"node {out}"
        return False, f"node 执行失败：{err or out}"

    def apply(self) -> tuple[bool, str]:
        if self.probe()[0]:
            return True, "Node.js 已安装"
        ok, msg = self.winget.install(NODE_PACKAGE_ID)
        if ok:
            ok2, detail = self.probe()
            return ok2, f"{msg}；复检：{detail}"
        return ok, msg
