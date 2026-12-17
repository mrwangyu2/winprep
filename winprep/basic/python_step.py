"""Python 的探测与安装（要求达到最低版本）。"""

from __future__ import annotations

import re

from ..proc import run_cmd, which
from .constants import PYTHON_MIN_VERSION, PYTHON_PACKAGE_ID
from .winget_installer import WingetInstaller

_VERSION_RE = re.compile(r"Python\s+(\d+)\.(\d+)")


class PythonStep:
    def __init__(self, winget: WingetInstaller):
        self.winget = winget

    def probe(self) -> tuple[bool, str]:
        exe = which("python") or which("python3")
        if not exe:
            return False, "未找到 python 命令"
        code, out, err = run_cmd([exe, "--version"], timeout=10)
        text = (out or err).strip()
        match = _VERSION_RE.search(text)
        if code != 0 or not match:
            return False, f"无法读取 Python 版本：{text or code}"
        version = (int(match.group(1)), int(match.group(2)))
        if version >= PYTHON_MIN_VERSION:
            return True, text
        return False, f"{text}（需要 {PYTHON_MIN_VERSION[0]}.{PYTHON_MIN_VERSION[1]} 及以上）"

    def apply(self) -> tuple[bool, str]:
        if self.probe()[0]:
            return True, f"Python {PYTHON_MIN_VERSION[0]}.{PYTHON_MIN_VERSION[1]}+ 已安装"
        ok, msg = self.winget.install(PYTHON_PACKAGE_ID)
        if ok:
            ok2, detail = self.probe()
            return ok2, f"{msg}；复检：{detail}"
        return ok, msg
