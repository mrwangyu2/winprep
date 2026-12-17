"""当前用户环境变量读写（HKCU\\Environment）与广播。"""

from __future__ import annotations

import os

IS_WINDOWS = os.name == "nt"

if IS_WINDOWS:
    import winreg
else:  # pragma: no cover - 仅允许在非 Windows 上做解析/单元测试
    winreg = None  # type: ignore


def read_user_env(name: str) -> str | None:
    """读取 HKCU\\Environment 下的用户环境变量。"""
    if not winreg:
        return os.environ.get(name)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, _ = winreg.QueryValueEx(key, name)
            return str(value)
    except OSError:
        return os.environ.get(name)


def write_user_env(name: str, value: str) -> None:
    """写入用户环境变量并广播 WM_SETTINGCHANGE。"""
    if not winreg:
        os.environ[name] = value
        return
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
    try:
        import ctypes

        HWND_BROADCAST = 0xFFFF
        WM_SETTINGCHANGE = 0x001A
        SMTO_ABORTIFHUNG = 0x0002
        res = ctypes.c_ulong()
        ctypes.windll.user32.SendMessageTimeoutW(
            HWND_BROADCAST, WM_SETTINGCHANGE, 0, "Environment", SMTO_ABORTIFHUNG, 2000, ctypes.byref(res)
        )
    except Exception:
        pass
