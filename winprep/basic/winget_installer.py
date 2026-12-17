"""通过 winget 静默安装指定包。"""

from __future__ import annotations

from ..proc import run_cmd, which


class WingetInstaller:
    def install(self, package_id: str) -> tuple[bool, str]:
        exe = which("winget")
        if not exe:
            return False, "未找到 winget，无法自动安装"
        code, out, err = run_cmd(
            [
                exe,
                "install",
                "-e",
                "--id",
                package_id,
                "--silent",
                "--accept-package-agreements",
                "--accept-source-agreements",
            ],
            timeout=900,
        )
        if code == 0:
            return True, f"winget 安装 {package_id} 完成"
        lines = [ln for ln in (err or out or "").splitlines() if ln.strip()]
        tail = lines[-1] if lines else f"退出码 {code}"
        return False, f"winget 安装 {package_id} 失败：{tail}"
