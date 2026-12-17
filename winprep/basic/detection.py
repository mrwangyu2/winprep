"""已安装应用的只读探测：按顺序尝试注册表卸载项、常见安装目录、PATH 命令。"""

from __future__ import annotations

import os
from pathlib import Path

from ..proc import which
from ..winenv import winreg


def registry_display_names() -> list[str]:
    names: list[str] = []
    if not winreg:
        return names
    uninstall_paths = [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    for hive, path in uninstall_paths:
        try:
            with winreg.OpenKey(hive, path) as key:
                count = winreg.QueryInfoKey(key)[0]
                for i in range(count):
                    try:
                        sub_name = winreg.EnumKey(key, i)
                        with winreg.OpenKey(key, sub_name) as sub:
                            try:
                                display, _ = winreg.QueryValueEx(sub, "DisplayName")
                            except OSError:
                                continue
                            if display:
                                names.append(str(display))
                    except OSError:
                        continue
        except OSError:
            continue
    return names


def from_registry(keywords: list[str], _exe_names: list[str]) -> tuple[bool, str]:
    for display in registry_display_names():
        if any(k in display.lower() for k in keywords):
            return True, f"已安装：{display}"
    return False, ""


def from_program_dirs(keywords: list[str], _exe_names: list[str]) -> tuple[bool, str]:
    dirs: list[Path] = []
    for env_key in ("ProgramFiles", "ProgramFiles(x86)"):
        val = os.environ.get(env_key)
        if val:
            dirs.append(Path(val))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        dirs.append(Path(local) / "Programs")
    for base in dirs:
        try:
            if not base.exists():
                continue
            for child in base.iterdir():
                if child.is_dir() and any(k in child.name.lower() for k in keywords):
                    return True, f"已找到安装目录：{child}"
        except OSError:
            continue
    return False, ""


def from_commands(keywords: list[str], exe_names: list[str]) -> tuple[bool, str]:
    for exe in exe_names:
        found = which(exe)
        if found:
            return True, f"已找到命令：{found}"
    return False, ""


# 探测策略按优先级排列；每项签名为 (keywords, exe_names) -> (是否找到, 说明)。
# 前两个策略只看 keywords（参数名带下划线表示不用），exe_names 只有 from_commands 用得到。
STRATEGIES = (from_registry, from_program_dirs, from_commands)


def find_installed_app(keywords: list[str], exe_names: list[str] = ()) -> tuple[bool, str]:
    low_keywords = [k.lower() for k in keywords]
    for strategy in STRATEGIES:
        ok, detail = strategy(low_keywords, list(exe_names))
        if ok:
            return True, detail
    return False, ""
