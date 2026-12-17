"""基本配置的静态元数据与常量。"""

from __future__ import annotations

import os
from pathlib import Path

MODULES = [
    {
        "id": "network",
        "title": "网络环境",
        "desc": "翻墙：BoostNet 客户端 · Ninja Desktop · 连通性验证",
    },
    {
        "id": "ai",
        "title": "AI 与开发环境",
        "desc": "Node.js · Python · CLI 工具 · hosts 绑定 · API 密钥",
    },
]

SOFTWARE_SOURCE_URL = "https://www.i1616.cn/tools/software_packets/%e7%bf%bb%e5%a2%99/"

CONNECTIVITY_URL = "https://www.google.com/generate_204"

NODE_PACKAGE_ID = "OpenJS.NodeJS.LTS"

PYTHON_MIN_VERSION = (3, 12)
PYTHON_PACKAGE_ID = "Python.Python.3.12"

CLI_TOOLS = [
    ("git", ["--version"]),
    ("gh", ["--version"]),
    ("pnpm", ["--version"]),
    ("uv", ["--version"]),
]

CLI_WINGET_PACKAGES = (("git", "Git.Git"), ("gh", "GitHub.cli"))

HOSTS_PATH = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "drivers" / "etc" / "hosts"

#: AI 服务域名 → 内网地址（公网 DNS 没有记录，必须写 hosts 才能解析）：(IP, 域名)
HOSTS_ENTRIES = (
    ("10.32.73.66", "ai.sohuno.com"),
    ("10.32.73.46", "api.ai.sohuno.com"),
)
