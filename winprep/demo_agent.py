"""演示用 pi Agent 后端：按任务类别生成只读探测、确认卡片与执行结果文案。

类别类型优先取显式映射 CATEGORY_KINDS（标题 → 类型）；只有未登记的标题才退回关键词推断，
这样新增或改名类别时不会因为标题措辞而悄悄改变行为。
每种类型对应一个策略对象（探测 / 确认 / 完成文案），由 DemoAgentBackend 按类型分派。

真实接入 pi Agent 时，实现同名接口（pre_tools / build_confirmation / execute）
并在构造 AgentRunner 时注入即可。
"""

from __future__ import annotations

import re

KIND_CLEANUP = "cleanup"
KIND_APPS = "apps"
KIND_OPTIMIZE = "optimize"
KIND_GENERIC = "generic"

#: 显式的类别类型映射：标题 → 类型。新增类别时在这里登记。
CATEGORY_KINDS = {
    "卸载清理": KIND_CLEANUP,
    "常用应用及配置": KIND_APPS,
    "系统优化": KIND_OPTIMIZE,
}

#: 未登记标题的兜底推断（按顺序匹配关键词）
_KEYWORD_KINDS = (
    (("卸载", "清理"), KIND_CLEANUP),
    (("应用", "安装", "软件"), KIND_APPS),
    (("优化", "系统"), KIND_OPTIMIZE),
)

_COUNT_RE = re.compile(r"(\d+)\s*项")


def kind_of(title: str) -> str:
    """返回类别类型：显式映射优先，其次关键词推断，最后 generic。"""
    kind = CATEGORY_KINDS.get(title)
    if kind:
        return kind
    for keywords, fallback in _KEYWORD_KINDS:
        if any(word in title for word in keywords):
            return fallback
    return KIND_GENERIC


def clean_name(name: str) -> str:
    """去掉任务名里的括号说明，得到简短名称。"""
    return re.sub(r"（[^）]*）|\([^)]*\)", "", name).strip()


def _names(cat: dict) -> list[str]:
    return [t["name"] for t in cat["tasks"]]


class _CleanupStrategy:
    def pre_tools(self, cat: dict) -> list[str]:
        return [
            "读取已安装应用列表（Get-AppxPackage，只读）",
            "扫描启动项、计划任务与卸载残留（只读）",
        ]

    def confirmation(self, cat: dict) -> dict:
        match = _COUNT_RE.search(" ".join(_names(cat)))
        num = match.group(1) if match else None
        return {
            "title": f"卸载 {num} 个预装应用" if num else "卸载预装应用",
            "desc": "将按清单用 Remove-AppxPackage / BCUninstaller 静默卸载预装应用，并清理启动项与卸载残留。",
            "command": "BCUninstaller.exe /batch bloatware-win10.json /silent",
            "impact": f"影响：移除 {num} 个预装应用 · 不涉及个人文件" if num else "影响：移除预装应用 · 不涉及个人文件",
        }

    def done_text(self, cat: dict) -> str:
        return f"{cat['title']} 完成 · 残留 0 项 · 结果已记录"


class _AppsStrategy:
    def pre_tools(self, cat: dict) -> list[str]:
        names = _names(cat)
        head = " / ".join(clean_name(n) for n in names[:2])
        more = f" 等 {len(names)} 项" if len(names) > 2 else ""
        return [f"检查已安装应用：{head}{more}（只读）"]

    def confirmation(self, cat: dict) -> dict:
        names = _names(cat)
        head = " / ".join(clean_name(n) for n in names[:2])
        return {
            "title": "安装并配置常用应用",
            "desc": f"将按本机基线清单安装常用应用并完成配置，共 {len(names)} 项（{head} 等）。",
            "command": "winget install Microsoft.WindowsTerminal Microsoft.PowerShell …",
            "impact": f"影响：安装并配置 {len(names)} 项 · 写入用户配置",
        }

    def done_text(self, cat: dict) -> str:
        return f"{cat['title']} 完成 · {len(cat['tasks'])} 项已就绪"


class _OptimizeStrategy:
    def pre_tools(self, cat: dict) -> list[str]:
        return ["读取当前电源计划与系统设置（只读）"]

    def confirmation(self, cat: dict) -> dict:
        return {
            "title": "应用系统优化设置",
            "desc": "将按清单调整休眠、遥测、Game DVR、长路径与存储感知等设置。",
            "command": "powercfg /h off · 关闭遥测与 Game DVR · 启用长路径与存储感知",
            "impact": f"影响：调整 {len(cat['tasks'])} 项系统设置 · 可恢复",
        }

    def done_text(self, cat: dict) -> str:
        return f"{cat['title']} 完成 · 设置已生效"


class _GenericStrategy:
    def pre_tools(self, cat: dict) -> list[str]:
        return ["读取当前系统相关状态（只读）"]

    def confirmation(self, cat: dict) -> dict:
        names = _names(cat)
        return {
            "title": f"执行「{cat['title']}」",
            "desc": f"将按任务清单执行 {len(names)} 项操作。",
            "command": "；".join(names),
            "impact": f"影响：执行 {len(names)} 项任务",
        }

    def done_text(self, cat: dict) -> str:
        return f"{cat['title']} 完成 · {len(cat['tasks'])} 项已记录"


_STRATEGIES = {
    KIND_CLEANUP: _CleanupStrategy(),
    KIND_APPS: _AppsStrategy(),
    KIND_OPTIMIZE: _OptimizeStrategy(),
    KIND_GENERIC: _GenericStrategy(),
}


class DemoAgentBackend:
    """演示执行器：不真正卸载/安装软件，只记录与展示文案。"""

    def _strategy(self, cat: dict):
        return _STRATEGIES[kind_of(cat["title"])]

    def pre_tools(self, cat: dict) -> list[str]:
        return self._strategy(cat).pre_tools(cat)

    def build_confirmation(self, cat: dict) -> dict:
        return self._strategy(cat).confirmation(cat)

    def execute(self, cat: dict, cf: dict, emit, sleep) -> None:
        """默认演示执行：记录执行命令与完成结果；接入真实 pi Agent 时替换。"""
        emit("tool", cf["command"])
        sleep(0.6)
        emit("ok", self._strategy(cat).done_text(cat))
