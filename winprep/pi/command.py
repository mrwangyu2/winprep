"""定位 pi 命令并拼出每次调用的命令行。

npm 安装的 pi 是 `.cmd` 批处理，不能用列表参数直接执行，所以优先解析成
`node <包目录>/dist/bundle/cli.js`；实在找不到脚本时才退回 `cmd.exe /c <shim>`。
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from .. import proc, winenv
from .agent_dir import PROVIDER_ID

PACKAGE = "@earendil-works/pi-coding-agent"
_CLI_REL = Path("dist") / "bundle" / "cli.js"
_SHIM_CLI_RE = re.compile(r"[\"']?%~dp0[\\/]?([^\"'\s]*pi-coding-agent[^\"'\s]*?cli\.js)", re.I)


def _npm_dirs() -> list[Path]:
    """pi 可能所在的目录：%APPDATA%\\npm、%LOCALAPPDATA%\\npm、用户 PATH 里的 npm 目录。"""
    dirs: list[Path] = []
    for name in ("APPDATA", "LOCALAPPDATA"):
        base = os.environ.get(name)
        if base:
            dirs.append(Path(base) / "npm")
    for part in (winenv.read_user_env("Path") or "").split(os.pathsep):
        part = part.strip().strip('"')
        if part and Path(part).name.lower() == "npm":
            dirs.append(Path(part))
    return dirs


def _shim_candidates() -> list[Path]:
    found: list[Path] = []
    for name in ("pi.cmd", "pi.exe", "pi"):
        hit = proc.which(name)
        if hit:
            found.append(Path(hit))
    for directory in _npm_dirs():
        found.append(directory / "pi.cmd")
        found.append(directory / "pi.exe")
    unique: list[Path] = []
    seen: set[str] = set()
    for path in found:
        key = str(path).lower()
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def _cli_from_shim(shim: Path) -> Path | None:
    """从 npm shim 找到真正的入口脚本 dist/bundle/cli.js。"""
    guess = shim.parent / "node_modules" / PACKAGE / _CLI_REL
    if guess.exists():
        return guess
    try:
        text = shim.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    match = _SHIM_CLI_RE.search(text)
    if not match:
        return None
    candidate = Path(shim.parent / match.group(1).replace("\\", os.sep))
    return candidate if candidate.exists() else None


def resolve_pi() -> dict | None:
    """返回 {"argv_prefix": [...], "kind": "node|exe|shim", "path": str, "node": str|None}；找不到返回 None。"""
    node = proc.which("node") or proc.which("node.exe")
    for shim in _shim_candidates():
        if not shim.exists():
            continue
        suffix = shim.suffix.lower()
        if suffix == ".exe":
            return {"argv_prefix": [str(shim)], "kind": "exe", "path": str(shim), "node": node}
        if suffix in (".cmd", ".bat"):
            cli = _cli_from_shim(shim)
            if cli and node:
                return {
                    "argv_prefix": [node, str(cli)],
                    "kind": "node",
                    "path": str(shim),
                    "node": node,
                    "cli": str(cli),
                }
            return {
                "argv_prefix": ["cmd.exe", "/d", "/s", "/c", str(shim)],
                "kind": "shim",
                "path": str(shim),
                "node": node,
            }
    return None


def build_argv(
    resolved: dict,
    *,
    agent_dir: Path,
    prompt_ref: str,
    system_prompt: Path,
    model: str,
    tools=None,
    no_tools: bool = False,
) -> list[str]:
    """一次 pi 调用的完整参数（JSON 模式、无会话、独立配置目录）。

    提示词写成文件后用 `@文件` 传入（prompt_ref，例如 `@../prompts/task-check.md`）：pi 按当前工作目录
    解析 `@path`，这样既不受命令行长度限制，也不需要为批处理 shim 做引号转义。
    """
    argv = list(resolved["argv_prefix"]) + [
        "-p",
        "--mode",
        "json",
        "--agent-dir",
        str(agent_dir),
        "--no-session",
        "--provider",
        PROVIDER_ID,
        "--model",
        str(model),
        "--thinking",
        "off",
        "-ne",
        "--no-mcp",
        "-ns",
        "-np",
        "--no-themes",
        "-nc",
        "-na",
        "--append-system-prompt",
        str(system_prompt),
    ]
    if no_tools:
        argv.append("-nt")
    else:
        argv += ["--tools", ",".join(tools or [])]
    argv += ["--", prompt_ref]
    return argv


def find_git_bash() -> str | None:
    """Git Bash 的路径（pi 的 bash 工具需要它）；找不到返回 None。"""
    hit = proc.which("bash")
    if hit and "\\git\\" in str(hit).lower():
        return hit
    for guess in (
        r"C:\Program Files\Git\bin\bash.exe",
        r"C:\Program Files\Git\usr\bin\bash.exe",
        r"C:\Program Files (x86)\Git\bin\bash.exe",
    ):
        if Path(guess).exists():
            return guess
    return None
