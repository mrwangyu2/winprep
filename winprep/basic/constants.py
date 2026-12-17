"""基本配置的静态元数据与常量。"""

MODULES = [
    {
        "id": "network",
        "title": "网络环境",
        "desc": "翻墙：BoostNet 客户端 · Ninja Desktop · 连通性验证",
    },
    {
        "id": "ai",
        "title": "AI 与开发环境",
        "desc": "Node.js · Python · CLI 工具 · API 密钥",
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
