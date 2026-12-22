"""工欲 WinPrep · 核心包。"""

__version__ = "0.2.4"

AUTHOR = "wangyuxxx@gmail.com"


def version_label() -> str:
    return f"v{__version__}"


def app_title() -> str:
    """原生窗口标题与页面标题：工欲 WinPrep v0.2.2 · Windows 工作环境配置台 · 作者：…"""
    return f"工欲 WinPrep {version_label()} · Windows 工作环境配置台 · 作者：{AUTHOR}"
