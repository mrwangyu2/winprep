"""本地安装包目录：定位、初始化说明文件、按文件名查找安装包。"""

from __future__ import annotations

import fnmatch
from pathlib import Path

from .constants import SOFTWARE_SOURCE_URL
from .settings import SettingsStore

README_TEXT = (
    "把从 i1616 软件包合集（翻墙）下载的安装包放在本目录，再回到工欲点击「执行」。\n"
    f"来源目录：{SOFTWARE_SOURCE_URL}\n\n"
    "支持 .exe / .msi；文件名包含 boostnet 的会用于「安装 BoostNet 客户端」，\n"
    "文件名包含 ninja 的会用于「安装 Ninja Desktop」。\n"
    "例如：BoostNet_Setup.exe、NinjaDesktop_Setup.exe\n"
)


class SoftwarePackages:
    """管理存放安装包的目录（可用 settings.json 的 software_packages_dir 覆盖）。"""

    def __init__(self, data_dir: Path, settings: SettingsStore):
        self.data_dir = Path(data_dir)
        self.settings = settings

    def dir(self) -> Path:
        override = self.settings.get("software_packages_dir")
        if override:
            return Path(override)
        return self.data_dir / "software_packages"

    def ensure_dir(self) -> Path:
        pkg_dir = self.dir()
        try:
            pkg_dir.mkdir(parents=True, exist_ok=True)
            readme = pkg_dir / "README.txt"
            if not readme.exists():
                readme.write_text(README_TEXT, encoding="utf-8")
        except Exception:
            pass
        return pkg_dir

    def find_installer(self, patterns: list[str]) -> Path | None:
        pkg_dir = self.ensure_dir()
        files = [
            p
            for p in sorted(pkg_dir.rglob("*"))
            if p.is_file() and p.suffix.lower() in (".exe", ".msi")
        ]
        for pattern in patterns:
            for file in files:
                if fnmatch.fnmatch(file.name.lower(), pattern):
                    return file
        return None
