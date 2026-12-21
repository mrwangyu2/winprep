"""pi 的 JSON 事件 → 时间线行；检查 / 执行结果的解析；写命令识别。

时间线行的 kind 与界面一致：plan / tool / ask / ok / info。
"""

from __future__ import annotations

import json
import re

MAX_LINE = 160
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# 一个带引号的字符串（PowerShell 单引号里用 '' 转义，双引号里用 "" 转义）
_QUOTED = r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\""
_ANY_QUOTED = re.compile(_QUOTED, re.S)
# 明确是数据的引号：Select-String -Pattern / Get-ChildItem -Path / reg /f 这类参数的取值
_DATA_ARG_RE = re.compile(
    r"(?ix)((?:^|[|;&\n(]\s*|\s)"
    r"(?:-(?:pattern|path|literalpath|filter|include|exclude|name|property|value)\b|/f\b|/d\b)\s+)"
    r"(?:" + _QUOTED + r")"
)
# echo / Write-Output / Write-Host 的整段参数都是数据（引号里可以有 ; 等分隔符）
_ECHO_CMD_RE = re.compile(
    r"(?ix)(?:^|[|;&\n(]\s*)(?:echo|write-output|write-host|write-verbose|write-debug|printf)\b"
    r"(?:[^|;&\n'\"]|" + _QUOTED + r")*"
)
TAGS = ("只读", "需要管理员", "需要联网", "自动复检")

_PHASE_START = {
    "check": "pi Agent 开始只读检查",
    "execute": "pi Agent 开始执行",
    "verify": "pi Agent 开始验证",
}

# 只读检查阶段不允许出现的写操作。命中即中止检查进程。
_MUTATING_TOOLS = {"write", "edit", "multiedit", "apply_patch"}
_MUTATING_CMD = re.compile(
    r"""(?ix)
    \b(remove|uninstall|disable|enable|register|unregister|rename|move|copy|update|install)-[a-z]
  | \b(set-content|set-item|set-itemproperty|set-service|set-executionpolicy|set-acl|set-scheduledtask
      | set-environmentvariable|new-item|new-itemproperty|new-service|new-scheduledtask|new-localuser
      | add-content|add-appxpackage|add-appxprovisionedpackage|add-windowscapability|add-localgroupmember
      | clear-content|reset-[a-z]|out-file|export-csv|export-clixml
      | start-process|start-service|start-bitstransfer|stop-process|stop-service
      | invoke-webrequest|invoke-restmethod|expand-archive|compress-archive)\b
  | \b(msiexec|diskpart|bcdedit|fsutil|takeown|icacls|shutdown|taskkill|robocopy|xcopy|mklink)\b
  | \b(del|erase|rd|rmdir|rm|mv|move|copy|ren)\s+\S
  | \breg(\.exe)?\s+(add|delete|import|copy|restore)\b
  | \bsc(\.exe)?\s+(config|stop|start|delete|create)\b
  | \bnet(\.exe)?\s+(stop|start)\b
  | \bschtasks(\.exe)?\s+/(create|change|delete|run|end)\b
  | \bwinget(\.exe)?\s+(install|uninstall|upgrade|remove|import|export|purge|source)\b
  | \b(choco|pip|pip3|npm|pnpm|yarn)\s+(install|i|uninstall|un|remove|update|up|add)\b
  | \b(curl|wget)\b.*\s-(o|O)\s
  | \b(invoke-expression|iex)\b
"""
)


def truncate(text, limit: int = MAX_LINE) -> str:
    # 去掉 NUL 等控制字符（UTF-16 输出、乱码里常见），时间线才干净
    text = " ".join(_CONTROL_RE.sub("", str(text or "")).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def first_line(text, limit: int = 80) -> str:
    for line in str(text or "").splitlines():
        if line.strip():
            return truncate(line, limit)
    return ""


def message_text(message) -> str:
    """把一条消息里所有 text 块拼起来。"""
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts = []
    for block in content:
        if isinstance(block, dict) and block.get("type") == "text" and block.get("text"):
            parts.append(str(block["text"]))
    return "".join(parts)


def has_tool_calls(message) -> bool:
    if not isinstance(message, dict):
        return False
    content = message.get("content")
    if not isinstance(content, list):
        return False
    return any(
        isinstance(block, dict) and block.get("type") in ("toolCall", "tool_call", "tool_use")
        for block in content
    )


def result_text(result) -> str:
    """工具结果里的文本（result.content[].text）。"""
    if isinstance(result, str):
        return result
    if not isinstance(result, dict):
        return ""
    content = result.get("content")
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    return "\n".join(
        str(block.get("text") or "")
        for block in content
        if isinstance(block, dict) and block.get("type") == "text"
    )


def describe_args(tool: str, args: dict) -> str:
    """时间线里显示的工具参数摘要。"""
    args = args if isinstance(args, dict) else {}
    name = str(tool or "").lower()
    if name in ("bash", "powershell"):
        return str(args.get("command") or "")
    if name in ("read",):
        return f"读取 {args.get('path') or ''}"
    if name in ("ls",):
        return f"列出 {args.get('path') or '.'}"
    if name in ("write", "edit", "multiedit"):
        return f"{name} {args.get('path') or ''}"
    return f"{tool} {json.dumps(args, ensure_ascii=False)}" if args else str(tool or "")


def _mask_data_quotes(command: str) -> str:
    """把「明显是数据」的引号内容换成 X，其余引号原样保留。

    这样 `Select-String -Pattern "pi-coding-agent"` 这类只读查询不会误报；
    而藏在引号里的写命令（`cmd /c "del x"`、`bash -c "rm x"`、`powershell -Command "Remove-Item x"`、
    `& "Remove-Item" x`）仍然能被识别。
    """
    masked = _DATA_ARG_RE.sub(lambda m: m.group(1) + "X", command)
    return _ECHO_CMD_RE.sub(lambda m: _ANY_QUOTED.sub("X", m.group(0)), masked)


def looks_mutating(tool: str, args: dict) -> str | None:
    """只读检查阶段用来识别写操作；命中时返回触发的那段命令，否则返回 None。"""
    name = str(tool or "").lower()
    if name in _MUTATING_TOOLS:
        return f"{tool} {describe_args(tool, args)}"
    if name in ("bash", "powershell"):
        command = str((args or {}).get("command") or "")
        # 只忽略数据位置上的引号（-Pattern / -Path / echo 等），命令本身照常检查
        match = _MUTATING_CMD.search(_mask_data_quotes(command))
        if match:
            return command
    return None


class EventMapper:
    """把 pi 的 JSON 事件逐条喂进来，产出时间线行，并记录最终结论与错误。"""

    def __init__(self, phase: str):
        self.phase = phase
        self.final_text = ""
        self.stop_reason: str | None = None
        self.error: str | None = None
        self.settled = False
        self.aborted = False
        self.retried_out = False
        self.mutating: str | None = None
        self._started = False

    def feed(self, event: dict) -> list[dict]:
        if not isinstance(event, dict):
            return []
        kind = event.get("type")
        if kind == "agent_start":
            if self._started:
                return []
            self._started = True
            return [{"kind": "plan", "text": _PHASE_START.get(self.phase, "pi Agent 启动")}]

        if kind == "tool_execution_start":
            tool = str(event.get("toolName") or "tool")
            args = event.get("args") if isinstance(event.get("args"), dict) else {}
            if self.phase == "check":
                hit = looks_mutating(tool, args)
                if hit:
                    self.mutating = hit
                    return [
                        {"kind": "info", "text": f"已中止：检查阶段不允许写操作（{truncate(hit, 80)}）"}
                    ]
            prefix = "只读检查" if self.phase == "check" else "执行"
            return [{"kind": "tool", "text": f"{prefix}：{truncate(describe_args(tool, args), 140)}"}]

        if kind == "tool_execution_end":
            tool = str(event.get("toolName") or "tool")
            out = result_text(event.get("result"))
            if event.get("isError"):
                return [{"kind": "info", "text": f"失败：{tool}：{first_line(out) or '命令返回错误'}"}]
            ms = event.get("durationMs")
            dur = f" · {int(ms)} ms" if isinstance(ms, (int, float)) else ""
            tail = f" · {first_line(out)}" if out.strip() else ""
            return [{"kind": "ok", "text": f"已完成：{tool}{dur}{tail}"}]

        if kind == "message_end":
            message = event.get("message")
            if not isinstance(message, dict) or message.get("role") != "assistant":
                return []
            if message.get("stopReason"):
                self.stop_reason = str(message["stopReason"])
            lines = []
            if self.stop_reason in ("error", "aborted") or message.get("errorMessage"):
                self.error = str(message.get("errorMessage") or f"模型返回 {self.stop_reason}")
                lines.append({"kind": "info", "text": f"模型返回错误：{truncate(self.error)}"})
            text = message_text(message)
            if text and not has_tool_calls(message):
                self.final_text = text
            return lines

        if kind == "auto_retry_start":
            attempt = event.get("attempt")
            total = event.get("maxAttempts")
            reason = truncate(event.get("errorMessage") or "", 80)
            return [{"kind": "info", "text": f"模型重试中（第 {attempt}/{total} 次）：{reason}"}]

        if kind == "auto_retry_end":
            if event.get("success", True):
                return []
            self.retried_out = True
            self.error = str(event.get("finalError") or "模型重试失败")
            return [{"kind": "info", "text": f"重试失败：{truncate(self.error)}"}]

        if kind == "agent_settled":
            self.settled = True
            self.aborted = bool(event.get("aborted"))
            return [{"kind": "info", "text": "pi Agent 已中止"}] if self.aborted else []

        return []

    @property
    def succeeded(self) -> bool:
        return (
            self.settled
            and not self.aborted
            and self.stop_reason not in ("error", "aborted")
            and not self.retried_out
            and self.error is None
        )


# ---------------------------------------------------------------------- 结果解析
def _balanced_objects(text: str) -> list[dict]:
    """按出现顺序返回文本里所有括号配对且能解析的 JSON 对象（含嵌套的外层对象）。"""
    found: list[dict] = []
    index = text.find("{")
    while index != -1:
        depth = 0
        in_string = False
        escaped = False
        end = -1
        for pos in range(index, len(text)):
            char = text[pos]
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
            elif char == '"':
                in_string = True
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    end = pos
                    break
        if end == -1:
            break  # 从这个 { 起就没有配对的 }，更靠后的 { 也不会有
        try:
            obj = json.loads(text[index : end + 1])
        except ValueError:
            obj = None
        if isinstance(obj, dict):
            found.append(obj)
        index = text.find("{", index + 1)
    return found


def extract_json(text: str, required_key: str | None = None) -> dict | None:
    """取文本里的 JSON 对象：先看 ```json 代码块，再看正文里括号配对的 {...}。

    给了 required_key 时返回最后一个带这个键的对象（模型改口时以最后一条为准；
    嵌套对象里只有外层带这个键）；否则返回最后一个对象。
    """
    if not text:
        return None
    candidates: list[dict] = []
    for raw in re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S):
        try:
            obj = json.loads(raw)
        except ValueError:
            continue
        if isinstance(obj, dict):
            candidates.append(obj)
    candidates.extend(_balanced_objects(text))
    if not candidates:
        return None
    if required_key:
        for obj in reversed(candidates):
            if required_key in obj:
                return obj
        return None
    return candidates[-1]


def _normalize_tag(value) -> str:
    tag = str(value or "").strip()
    return tag if tag in TAGS else "需要管理员"


def _normalize_plan(raw) -> list[dict]:
    plan: list[dict] = []
    if not isinstance(raw, list):
        return plan
    for item in raw:
        if isinstance(item, dict):
            text = str(item.get("text") or "").strip()
            if text:
                plan.append({"text": text, "tag": _normalize_tag(item.get("tag"))})
        elif isinstance(item, str) and item.strip():
            plan.append({"text": item.strip(), "tag": "需要管理员"})
    return plan


def parse_verdict(text: str) -> dict | None:
    """检查阶段的结论；格式不对返回 None。"""
    obj = extract_json(text, "verdict")
    if not isinstance(obj, dict):
        return None
    verdict = str(obj.get("verdict") or "").strip().lower()
    if verdict not in ("done", "not_done"):
        return None
    evidence = obj.get("evidence")
    evidence = [str(x).strip() for x in evidence if str(x).strip()] if isinstance(evidence, list) else []
    if verdict == "done" and not evidence:
        return None  # 说「已完成」却拿不出证据，不采信
    return {
        "verdict": verdict,
        "summary": str(obj.get("summary") or "").strip(),
        "evidence": evidence,
        "check_text": str(obj.get("check_text") or "").strip(),
        "plan": _normalize_plan(obj.get("plan")),
        "writes": bool(obj.get("writes", verdict == "not_done")),
        "confirm_summary": str(obj.get("confirm_summary") or "").strip(),
    }


def parse_result(text: str) -> dict | None:
    """执行阶段的结果；格式不对返回 None。"""
    obj = extract_json(text, "result")
    if not isinstance(obj, dict):
        return None
    result = str(obj.get("result") or "").strip().lower()
    if result not in ("ok", "failed"):
        return None
    return {
        "result": result,
        "summary": str(obj.get("summary") or "").strip(),
        "reason": str(obj.get("reason") or "").strip(),
    }


_VERDICT_RE = re.compile(r'["\']?verdict["\']?\s*:\s*["\'](done|not_done)["\']', re.I)


def verdict_from_text(text: str) -> str | None:
    """解析不出 JSON 时的退路：在最终回复里找 verdict 字段。"""
    match = _VERDICT_RE.search(text or "")
    return match.group(1).lower() if match else None
