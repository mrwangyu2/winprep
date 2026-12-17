"""CLI 工具集（git / gh / pnpm / uv）的探测与安装。"""

from __future__ import annotations

from ..proc import run_cmd, which
from .constants import CLI_TOOLS, CLI_WINGET_PACKAGES
from .winget_installer import WingetInstaller


class CliToolsStep:
    def __init__(self, winget: WingetInstaller):
        self.winget = winget

    def probe(self) -> tuple[bool, str]:
        found, missing = [], []
        for tool, args in CLI_TOOLS:
            exe = which(tool)
            if not exe:
                missing.append(tool)
                continue
            code, out, err = run_cmd([exe] + args, timeout=10)
            (found if code == 0 else missing).append(tool)
        if not missing:
            return True, "已安装：" + "、".join(found)
        detail = "缺少：" + "、".join(missing)
        if found:
            detail += "；已有：" + "、".join(found)
        return False, detail

    def apply(self) -> tuple[bool, str]:
        logs = []
        for tool, package_id in CLI_WINGET_PACKAGES:
            if which(tool):
                logs.append(f"{tool} 已存在")
                continue
            ok, msg = self.winget.install(package_id)
            logs.append(f"{tool}：{msg}")

        if which("pnpm"):
            logs.append("pnpm 已存在")
        elif which("npm"):
            code, out, err = run_cmd([which("npm"), "install", "-g", "pnpm"], timeout=300)
            logs.append("pnpm：" + ("已安装" if code == 0 else f"安装失败：{err or out}"))
        else:
            logs.append("pnpm：未找到 npm，跳过")

        if which("uv"):
            logs.append("uv 已存在")
        elif which("pip"):
            code, out, err = run_cmd([which("pip"), "install", "uv"], timeout=300)
            logs.append("uv：" + ("已安装" if code == 0 else f"安装失败：{err or out}"))
        else:
            logs.append("uv：未找到 pip，跳过")

        ok, detail = self.probe()
        return ok, "；".join(logs) + f"；复检：{detail}"
