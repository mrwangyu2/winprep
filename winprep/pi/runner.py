"""PiRunner：应用与 pi 之间唯一的接口。

三个阶段各起一个 pi 进程（JSON 模式）：
- verify  验证：不给工具，只回一句话；
- check   只读检查：判断任务是否已完成，并给出未完成时的计划；
- execute 执行：按用户确认过的计划改动系统。
"""

from __future__ import annotations

import json
import threading
from pathlib import Path

from ..model_config import ModelConfig
from ..proc import run_cmd
from .agent_dir import PiAgentDir
from .command import build_argv, find_git_bash, resolve_pi
from .events import EventMapper, first_line, parse_result, parse_verdict, truncate, verdict_from_text
from .process import PiProcess
from .prompts import check_prompt, execute_prompt, verify_prompt

VERIFY_HARD, VERIFY_IDLE = 90.0, 45.0
# 检查阶段的只读查询偶尔很慢（如 dism / Get-WindowsOptionalFeature），留够 3 分钟
CHECK_HARD, CHECK_IDLE = 300.0, 180.0
# 安装 / 卸载 / 下载类命令（winget、rustup、MSI）可能几分钟没有任何输出，
# pi 在执行工具时也不会发声：空闲超时不能太短，否则会把正在安装的进程杀掉
EXECUTE_HARD, EXECUTE_IDLE = 3600.0, 900.0

_KILLED_TEXT = {
    "timeout": "pi 运行超时，已中止",
    "idle": "pi 长时间没有输出，已中止",
    "user": "已暂停",
}


class PiRunner:
    def __init__(self, data_dir, *, model_config=None, spawn=None, resolver=None):
        self.data_dir = Path(data_dir)
        self.model_config = model_config or ModelConfig(self.data_dir)
        self.agent_dir = PiAgentDir(self.data_dir)
        self._spawn = spawn or PiProcess
        self._resolve = resolver or resolve_pi
        self._bash: str | None = None
        self._bash_checked = False
        self._current = None
        self._current_lock = threading.Lock()

    # ------------------------------------------------------------------ 工具
    def _shell_tools(self) -> list[str]:
        if not self._bash_checked:
            self._bash = find_git_bash()
            self._bash_checked = True
        return ["powershell"] + (["bash"] if self._bash else [])

    def check_tools(self) -> list[str]:
        """检查阶段：只读工具 + shell（靠提示词与写命令黑名单保证只读）。"""
        return ["read", "ls"] + self._shell_tools()

    def execute_tools(self) -> list[str]:
        return ["read", "write", "edit", "ls"] + self._shell_tools()

    # ------------------------------------------------------------------ 可用性
    def available(self) -> dict:
        """pi 是否可用：{"ok", "version", "path", "node", "error"}。"""
        resolved = self._resolve()
        if not resolved:
            return {
                "ok": False,
                "version": "",
                "path": "",
                "node": None,
                "error": "未找到 pi（PATH 与 %APPDATA%\\npm 里都没有）",
            }
        paths = self.agent_dir.paths()
        paths["dir"].mkdir(parents=True, exist_ok=True)
        argv = list(resolved["argv_prefix"]) + ["--agent-dir", str(paths["dir"]), "-ne", "--version"]
        code, out, err = run_cmd(argv, timeout=60)
        if code != 0:
            return {
                "ok": False,
                "version": "",
                "path": resolved["path"],
                "node": resolved.get("node"),
                "error": truncate(err or out or f"pi --version 失败（代码 {code}）"),
            }
        return {
            "ok": True,
            "version": first_line(out),
            "path": resolved["path"],
            "node": resolved.get("node"),
            "error": "",
        }

    # ------------------------------------------------------------------ 进程
    def _run(self, phase, prompt, *, tools=None, no_tools=False, hard_timeout, idle_timeout, on_line=None) -> dict:
        def emit(kind: str, text: str) -> None:
            if on_line:
                on_line(kind, text)

        resolved = self._resolve()
        if not resolved:
            return {
                "ok": False,
                "final_text": "",
                "error": "未找到 pi（PATH 未刷新或尚未安装）",
                "aborted": False,
                "killed_reason": "missing",
                "returncode": -1,
            }

        cfg = self.model_config.load()
        paths = self.agent_dir.write(self.model_config.pi_base_url(), cfg["api_name"])
        # 提示词放在 prompts/ 下（工作目录保持为空，pi 不会去翻任务文件）
        prompt_file = paths["prompts"][phase].parent / f"task-{phase}.md"
        prompt_file.write_text(prompt, encoding="utf-8")

        extra_paths = [str(Path(resolved["path"]).parent)]
        if resolved.get("node"):
            extra_paths.append(str(Path(resolved["node"]).parent))
        env = self.agent_dir.env(cfg["api_key"], extra_paths=extra_paths)
        argv = build_argv(
            resolved,
            agent_dir=paths["dir"],
            prompt_ref="@../prompts/" + prompt_file.name,
            system_prompt=paths["prompts"][phase],
            model=cfg["api_name"],
            tools=tools,
            no_tools=no_tools,
        )

        mapper = EventMapper(phase)
        holder: dict = {}

        def on_raw(line: str) -> None:
            if not line.strip():
                return
            try:
                event = json.loads(line)
            except ValueError:
                emit("info", f"pi：{truncate(line, 200)}")
                return
            for item in mapper.feed(event):
                emit(item["kind"], item["text"])
            if mapper.mutating:
                holder["proc"].kill("mutating")

        proc = self._spawn(
            argv,
            cwd=paths["work"],
            env=env,
            hard_timeout=hard_timeout,
            idle_timeout=idle_timeout,
            on_line=on_raw,
        )
        holder["proc"] = proc
        with self._current_lock:
            self._current = proc
        proc.start()
        try:
            code = proc.wait()
        finally:
            with self._current_lock:
                self._current = None

        killed = getattr(proc, "killed_reason", None)
        ok = mapper.succeeded and killed is None
        error = mapper.error
        if not ok and not error and killed is None:
            tail = [line for line in getattr(proc, "stderr_tail", []) if line.strip()]
            error = truncate(tail[-1]) if tail else f"pi 异常退出（代码 {code}）"
        if killed in _KILLED_TEXT:
            error = _KILLED_TEXT[killed]
        return {
            "ok": ok,
            "final_text": mapper.final_text,
            "error": error or "",
            "aborted": mapper.aborted or killed is not None,
            "killed_reason": killed,
            "returncode": code,
        }

    def cancel(self, reason: str = "user") -> None:
        """外部请求中止当前调用（暂停 / 停止）；没有进行中的调用时什么都不做。"""
        with self._current_lock:
            proc = self._current
        if proc is not None:
            proc.kill(reason)

    # ------------------------------------------------------------------ 阶段
    def verify(self, on_line=None) -> dict:
        """验证 pi Agent：发一句话，拿到回复。返回 {"ok", "reply", "error"}。"""
        out = self._run(
            "verify",
            verify_prompt(),
            no_tools=True,
            hard_timeout=VERIFY_HARD,
            idle_timeout=VERIFY_IDLE,
            on_line=on_line,
        )
        reply = out["final_text"].strip()
        if out["ok"] and reply:
            if on_line:
                on_line("ok", f"pi Agent 回答：{truncate(reply, 200)}")
            return {"ok": True, "reply": reply, "error": ""}
        error = out["error"] or "pi 没有返回内容"
        if on_line:
            on_line("info", f"验证失败：{truncate(error)}")
        return {"ok": False, "reply": reply, "error": error}

    def check(self, task, policy, on_line=None) -> dict:
        """只读检查一项任务。返回 {"ok", "parsed", "verdict", "error", "aborted"}。

        verdict 一定存在：解析不出结论时按「未完成 + 必须确认」处理。
        """
        out = self._run(
            "check",
            check_prompt(task, policy),
            tools=self.check_tools(),
            hard_timeout=CHECK_HARD,
            idle_timeout=CHECK_IDLE,
            on_line=on_line,
        )
        rows = list(getattr(task, "rows", None) or [])
        if out["killed_reason"] == "mutating":
            return self._unparsed(out, rows, "检查被中止：检测到写操作，已按未完成处理", on_line)
        if not out["ok"]:
            return self._unparsed(out, rows, f"检查没有完成：{out['error']}", on_line)

        verdict = parse_verdict(out["final_text"])
        if verdict is None:
            # 退路只在「未完成」方向采信。说「已完成」必须给出证据，
            # 否则会绕过 parse_verdict 里「已完成要有证据」这条保护，任务会被错误跳过。
            guess = verdict_from_text(out["final_text"])
            if guess == "done":
                return self._unparsed(out, rows, "pi 说「已完成」但没有给出证据，不采信，已按未完成处理", on_line)
            if guess == "not_done":
                verdict = {
                    "verdict": guess,
                    "summary": truncate(out["final_text"], 120),
                    "evidence": [],
                    "check_text": "",
                    "plan": [],
                    "writes": True,
                    "confirm_summary": "",
                }
                if on_line:
                    on_line("info", "检查结果不是标准格式，已按「未完成」处理")
        if verdict is None:
            return self._unparsed(out, rows, "检查结果无法解析，已按未完成处理", on_line)

        if verdict["verdict"] == "not_done" and not verdict["plan"]:
            verdict["plan"] = rows
        if not verdict["check_text"]:
            verdict["check_text"] = str(getattr(task, "check_text", "") or "")
        if not verdict["confirm_summary"]:
            verdict["confirm_summary"] = str(getattr(task, "name", "") or "")
        if on_line:
            on_line("ok", f"pi 结论：{truncate(verdict['summary'] or verdict['verdict'])}")
        return {"ok": True, "parsed": True, "verdict": verdict, "error": "", "aborted": False}

    def execute(self, task, plan, policy, on_line=None) -> dict:
        """按已确认的计划执行。返回 {"ok", "result", "error", "aborted"}。"""
        out = self._run(
            "execute",
            execute_prompt(task, plan, policy),
            tools=self.execute_tools(),
            hard_timeout=EXECUTE_HARD,
            idle_timeout=EXECUTE_IDLE,
            on_line=on_line,
        )
        if not out["ok"]:
            reason = out["error"] or "执行没有完成"
            if on_line:
                on_line("info", f"执行失败：{truncate(reason)}")
            return {
                "ok": False,
                "result": {"result": "failed", "summary": "", "reason": reason},
                "error": reason,
                "aborted": out["aborted"],
            }
        result = parse_result(out["final_text"])
        if result is None:
            result = {"result": "failed", "summary": "", "reason": "pi 未返回明确结果（见执行信息）"}
        if on_line:
            on_line("ok" if result["result"] == "ok" else "info", f"pi 结论：{truncate(result['summary'] or result['reason'])}")
        return {
            "ok": result["result"] == "ok",
            "result": result,
            "error": result["reason"] if result["result"] != "ok" else "",
            "aborted": False,
        }

    # ------------------------------------------------------------------ 辅助
    @staticmethod
    def _unparsed(out: dict, rows: list, summary: str, on_line) -> dict:
        if on_line:
            on_line("info", summary)
        return {
            "ok": False,
            "parsed": False,
            "verdict": {
                "verdict": "not_done",
                "summary": summary,
                "evidence": [],
                "check_text": "",
                "plan": rows,
                "writes": True,
                "confirm_summary": "",
            },
            "error": out["error"],
            "aborted": out["aborted"],
        }
