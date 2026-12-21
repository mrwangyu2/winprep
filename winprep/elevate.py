"""管理员权限：检测当前是否提权，以及以管理员身份重启 WinPrep。

写 hosts、卸载应用、改服务都需要管理员权限。WinPrep 不替用户提权，只在界面上给一个
「以管理员身份重启」按钮；重启后是新进程、新令牌，前端需要整页重载。
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from pathlib import Path


def is_admin() -> bool:
    if os.name != "nt":
        return hasattr(os, "geteuid") and os.geteuid() == 0
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _join(argv) -> str:
    return " ".join(subprocess.list2cmdline([str(arg)]) for arg in argv)


def relaunch_as_admin() -> tuple[bool, str]:
    """以管理员身份重新启动。发起成功返回 (True, "")；已提权或失败返回 (False, 原因)。"""
    if is_admin():
        return False, "已经是管理员身份"
    if os.name != "nt":
        return False, "仅支持 Windows"
    try:
        if getattr(sys, "frozen", False):
            exe = sys.executable
            args = _join(sys.argv[1:])
        else:
            exe = sys.executable
            pythonw = Path(sys.executable).with_name("pythonw.exe")
            if pythonw.exists():
                exe = str(pythonw)  # 不弹控制台窗口
            script = Path(sys.argv[0]).resolve() if sys.argv and sys.argv[0] else None
            if script is None or not script.is_file():
                script = Path(__file__).resolve().parents[1] / "app.py"
            args = subprocess.list2cmdline([str(script)])
            if len(sys.argv) > 1:
                args += " " + _join(sys.argv[1:])
        code = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, args, None, 1)
    except Exception as exc:
        return False, f"无法以管理员身份重启：{exc}"
    if code > 32:
        return True, ""
    if code == 5:
        return False, "已取消提权"
    return False, f"提权失败（错误码 {code}）"
