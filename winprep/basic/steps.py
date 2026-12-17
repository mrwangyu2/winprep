"""步骤清单：把各探测/安装能力绑定为 BasicConfig 可调度的步骤字典。"""

from __future__ import annotations

from typing import NamedTuple

from .ai_env_step import AiEnvStep
from .cli_tools_step import CliToolsStep
from .client_installer import ClientInstaller
from .connectivity import ConnectivityChecker
from .detection import find_installed_app
from .hosts_step import HostsStep
from .node_step import NodeStep
from .python_step import PythonStep
from .settings import SettingsStore
from .winget_installer import WingetInstaller


class DevEnv(NamedTuple):
    """AI 与开发环境的五个步骤对象。"""

    node: NodeStep
    python: PythonStep
    cli: CliToolsStep
    ai_env: AiEnvStep
    hosts: HostsStep


def build_dev_env(winget: WingetInstaller, settings: SettingsStore) -> DevEnv:
    return DevEnv(
        node=NodeStep(winget),
        python=PythonStep(winget),
        cli=CliToolsStep(winget),
        ai_env=AiEnvStep(settings),
        hosts=HostsStep(),
    )


def _probe_boostnet() -> tuple[bool, str]:
    ok, detail = find_installed_app(["boostnet"], ["boostnet", "boostnet.exe"])
    return ok, detail if ok else "未检测到 BoostNet 客户端"


def _probe_ninja() -> tuple[bool, str]:
    ok, detail = find_installed_app(["ninja desktop"], ["ninja-desktop", "ninjadesktop"])
    return ok, detail if ok else "未检测到 Ninja Desktop"


def build_steps(
    client_installer: ClientInstaller,
    connectivity: ConnectivityChecker,
    dev_env: DevEnv,
) -> list[dict]:
    def apply_boostnet() -> tuple[bool, str]:
        return client_installer.install(
            "BoostNet 客户端", ["*boostnet*.exe", "*boostnet*.msi"], _probe_boostnet
        )

    def apply_ninja() -> tuple[bool, str]:
        return client_installer.install(
            "Ninja Desktop",
            ["*ninja*desktop*.exe", "*ninja*desktop*.msi", "*ninja*.exe", "*ninja*.msi"],
            _probe_ninja,
        )

    return [
        {
            "id": "net.boostnet",
            "module": "network",
            "no": "01",
            "name": "安装 BoostNet 客户端",
            "desc": "从 i1616 软件包合集下载安装 BoostNet 客户端（登录由你自行完成）",
            "probe": 'Test-Path "$env:ProgramFiles\\BoostNet"',
            "probe_fn": _probe_boostnet,
            "apply_fn": apply_boostnet,
        },
        {
            "id": "net.ninja",
            "module": "network",
            "no": "02",
            "name": "安装 Ninja Desktop",
            "desc": "从 i1616 软件包合集下载安装 Ninja Desktop（登录由你自行完成）",
            "probe": 'Test-Path "$env:ProgramFiles\\Ninja Desktop"',
            "probe_fn": _probe_ninja,
            "apply_fn": apply_ninja,
        },
        {
            "id": "net.conn",
            "module": "network",
            "no": "03",
            "name": "验证翻墙连通性",
            "desc": "在你登录并开启代理后，检测海外站点连通性",
            "probe": "iwr https://www.google.com/generate_204",
            "probe_fn": connectivity.probe,
            "apply_fn": connectivity.apply,
        },
        {
            "id": "ai.node",
            "module": "ai",
            "no": "01",
            "name": "安装 Node.js LTS",
            "desc": "通过 winget 安装并写入用户 PATH",
            "probe": "node -v",
            "probe_fn": dev_env.node.probe,
            "apply_fn": dev_env.node.apply,
        },
        {
            "id": "ai.python",
            "module": "ai",
            "no": "02",
            "name": "安装 Python 3.12",
            "desc": "配置 PATH 与 pip 镜像源",
            "probe": "python --version",
            "probe_fn": dev_env.python.probe,
            "apply_fn": dev_env.python.apply,
        },
        {
            "id": "ai.cli",
            "module": "ai",
            "no": "03",
            "name": "安装 CLI 工具",
            "desc": "git · gh · pnpm · uv",
            "probe": "gh --version",
            "probe_fn": dev_env.cli.probe,
            "apply_fn": dev_env.cli.apply,
        },
        {
            "id": "ai.env",
            "module": "ai",
            "no": "04",
            "name": "写入 AI 环境变量",
            "desc": "API 密钥写入用户环境变量",
            "probe": '[Environment]::GetEnvironmentVariable("AI_API_KEY","User")',
            "probe_fn": dev_env.ai_env.probe,
            "apply_fn": dev_env.ai_env.apply,
        },
        {
            "id": "ai.hosts",
            "module": "ai",
            "no": "05",
            "name": "绑定 AI 服务域名 hosts",
            "desc": "ai.sohuno.com · api.ai.sohuno.com 指向内网地址",
            "probe": "Get-Content C:\\Windows\\System32\\drivers\\etc\\hosts",
            "probe_fn": dev_env.hosts.probe,
            "apply_fn": dev_env.hosts.apply,
        },
    ]
