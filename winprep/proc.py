"""外部命令执行与可执行文件查找。"""

from __future__ import annotations

import os
import shutil
import subprocess

IS_WINDOWS = os.name == "nt"


def run_cmd(cmd, timeout: float = 60.0) -> tuple[int, str, str]:
    """运行命令，返回 (returncode, stdout, stderr)；找不到命令时返回 127。"""
    if isinstance(cmd, str):
        args = cmd
        shell = True
    else:
        args = list(cmd)
        shell = False
    creationflags = 0x08000000 if IS_WINDOWS else 0  # CREATE_NO_WINDOW
    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            shell=shell,
            creationflags=creationflags,
        )
        return proc.returncode, (proc.stdout or "").strip(), (proc.stderr or "").strip()
    except FileNotFoundError:
        return 127, "", "command not found"
    except subprocess.TimeoutExpired:
        return 124, "", "command timed out"
    except Exception as exc:  # pragma: no cover
        return 1, "", str(exc)


def which(name: str) -> str | None:
    return shutil.which(name)
