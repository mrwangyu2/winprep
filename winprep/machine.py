"""本机基础信息（主机名、系统、架构、管理员权限）。"""

from __future__ import annotations

import os
import platform
import sys

IS_WINDOWS = os.name == "nt"


def machine_info() -> dict:
    hostname = platform.node() or "PC"
    admin = False
    if IS_WINDOWS:
        try:
            import ctypes

            admin = bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            admin = False
    os_label = f"{platform.system()} · {platform.release()}"
    if IS_WINDOWS and hasattr(sys, "getwindowsversion"):
        ver = sys.getwindowsversion()
        win_name = "Windows 11" if ver.build >= 22000 else "Windows 10"
        os_label = f"{win_name} · {ver.major}.{ver.minor}.{ver.build}"
    arch = platform.machine() or "x64"
    arch_label = "x64" if arch.upper() in ("AMD64", "X86_64") else arch
    return {
        "hostname": hostname,
        "os": os_label,
        "arch": arch_label,
        "admin": admin,
        "admin_label": "管理员已授权" if admin else "标准用户",
    }
