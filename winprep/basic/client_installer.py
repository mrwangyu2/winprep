"""客户端安装器：运行本地安装包（BoostNet / Ninja Desktop 等）并复检是否装成。"""

from __future__ import annotations

from ..proc import run_cmd
from .constants import SOFTWARE_SOURCE_URL
from .packages import SoftwarePackages


class ClientInstaller:
    def __init__(self, packages: SoftwarePackages):
        self.packages = packages

    def missing_message(self, display_name: str) -> str:
        pkg_dir = self.packages.dir()
        return (
            f"未找到 {display_name} 安装包：请从 i1616 软件包合集（翻墙）下载安装包并放到 {pkg_dir} 后重试。"
            f"来源：{SOFTWARE_SOURCE_URL}"
        )

    def install(self, display_name: str, patterns: list[str], probe_fn) -> tuple[bool, str]:
        ok, detail = probe_fn()
        if ok:
            return True, detail or f"{display_name} 已安装"
        installer = self.packages.find_installer(patterns)
        if installer is None:
            return False, self.missing_message(display_name)
        if installer.suffix.lower() == ".msi":
            code, out, err = run_cmd(
                ["msiexec", "/i", str(installer), "/qn", "/norestart"], timeout=900
            )
        else:
            code, out, err = run_cmd([str(installer), "/S"], timeout=900)
        ok2, detail2 = probe_fn()
        if ok2:
            return True, f"已运行安装包 {installer.name}；复检：{detail2}"
        lines = [ln for ln in (err or out or "").splitlines() if ln.strip()]
        tail = lines[-1] if lines else f"退出码 {code}"
        return (
            False,
            f"安装包 {installer.name} 已运行，但预检仍未检测到 {display_name}（{tail}）。"
            "请手动完成安装，登录与订阅配置由你自行完成后重试。",
        )
