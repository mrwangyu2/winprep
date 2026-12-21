"""基础配置：让 pi Agent 跑起来的 3 步向导。

01 安装 pi Agent → 02 模型连接（含 hosts 绑定与 DeepSeek 官网兜底）→ 03 验证 pi Agent。
每一步都先探测；已经满足的步骤自动标为「已满足」。耗时操作（npm 安装、模型测试、验证）
在后台线程里跑，界面通过 `state()` 轮询 `busy` 与日志。
"""

from __future__ import annotations

import copy
import json
import threading
import time
from pathlib import Path

from .basic.hosts_step import HostsStep
from .basic.node_step import NodeStep
from .basic.winget_installer import WingetInstaller
from .elevate import is_admin
from .model_config import DEFAULTS, ModelConfig, test_connection
from .pi.prompts import verify_prompt
from .pi.runner import PiRunner
from .proc import run_cmd

PI_PACKAGE = "@earendil-works/pi-coding-agent"
FALLBACK_BASE_URL = "https://api.deepseek.com"
FALLBACK_API_NAME = "deepseek-flash"
FALLBACK_KEY_URL = "https://platform.deepseek.com/api_keys"
NODE_DOWNLOAD_URL = "https://nodejs.org/"
STATE_FILENAME = "setup_state.json"

STEPS = [
    {
        "id": "install_pi",
        "no": "01",
        "title": "安装 pi Agent",
        "desc": "需要 Node.js",
        "lead": "pi Agent 是执行任务的程序。它依赖 Node.js，没有的话会先装 Node.js。",
        "rows": [
            {"text": "检查 Node.js 是否已经安装，没有就用 winget 安装", "tag": "需要联网"},
            {"text": "用 npm 全局安装最新版的 pi Agent", "tag": "需要联网"},
            {"text": "复检：pi --version 能输出版本号", "tag": "自动复检"},
        ],
    },
    {
        "id": "model",
        "no": "02",
        "title": "模型连接",
        "desc": "默认 deepseek-flash",
        "lead": "默认用 ai.sohuno.com 的 deepseek-flash。先确认 hosts 绑定，再测试能不能连。",
        "rows": [
            {"text": "确认 hosts 绑定，缺少或绑错时先备份再写入", "tag": "需要管理员"},
            {"text": "测试模型接口能否连通", "tag": "只读"},
            {"text": "把模型参数写进 pi Agent 的配置", "tag": "本机配置"},
        ],
    },
    {
        "id": "verify",
        "no": "03",
        "title": "验证 pi Agent",
        "desc": "试跑一句，看它回答",
        "lead": "用刚配好的模型给 pi Agent 发一句话，看它能不能正常回答。",
        "rows": [
            {"text": "发送：你好，请用一句话介绍你自己", "tag": "只读"},
            {"text": "把 pi Agent 的回答显示出来", "tag": "只读"},
        ],
    },
]
STEP_IDS = [step["id"] for step in STEPS]


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _tail(text: str) -> str:
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return lines[-1] if lines else ""


class SetupWizard:
    def __init__(
        self,
        data_dir,
        *,
        node=None,
        hosts=None,
        model_config=None,
        pi=None,
        npm=None,
        admin=None,
    ):
        self.data_dir = Path(data_dir)
        self.node = node or NodeStep(WingetInstaller())
        self.hosts = hosts or HostsStep()
        self.model_config = model_config or ModelConfig(self.data_dir)
        self.pi = pi or PiRunner(self.data_dir, model_config=self.model_config)
        self._npm = npm or self._npm_install
        self._admin = admin or is_admin
        self._lock = threading.RLock()
        self._path = self.data_dir / STATE_FILENAME
        stored = self._read()
        self._skipped: set[str] = set(stored.get("skipped") or [])
        self._verify: dict | None = stored.get("verify") or None
        self._results: dict = dict(stored.get("results") or {})
        self._busy: dict | None = None
        self._probes: dict | None = None

    # ------------------------------------------------------------------ 持久化
    def _read(self) -> dict:
        if not self._path.exists():
            return {}
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except Exception:
            return {}
        return data if isinstance(data, dict) else {}

    def _store(self) -> None:
        with self._lock:
            data = {
                "skipped": sorted(self._skipped),
                "verify": self._verify,
                "results": self._results,
            }
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            self._path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

    # ------------------------------------------------------------------ 探测
    def _probe_all(self) -> dict:
        node_ok, node_detail = self.node.probe()
        pi = self.pi.available()
        hosts_ok, hosts_detail = self.hosts.probe()
        status = self.model_config.test_status()
        cfg = self.model_config.load()
        return {
            "node": {"ok": node_ok, "detail": node_detail},
            "pi": dict(pi),
            "hosts": {"ok": hosts_ok, "detail": hosts_detail},
            "status": status,
            "cfg": cfg,
        }

    # ------------------------------------------------------------------ 状态
    def _provisional(self) -> dict:
        steps = []
        for meta in STEPS:
            step = {**copy.deepcopy(meta), "ok": False, "state": "pending", "detail": "尚未检测", "result": None}
            steps.append(step)
        steps[0]["state"] = "current"
        self._decorate(steps, None)
        return {
            "checked": False,
            "steps": steps,
            "ready": 0,
            "total": len(STEPS),
            "current": STEP_IDS[0],
            "all_done": False,
            "pi": {"ok": False, "version": "", "path": "", "node": None, "error": "尚未检测"},
            "busy": copy.deepcopy(self._busy),
            "admin": bool(self._admin()),
        }

    def _decorate(self, steps: list, probes: dict | None) -> None:
        """给模型连接与验证两步补上各自特有的字段。"""
        by_id = {step["id"]: step for step in steps}
        cfg = (probes or {}).get("cfg") or self.model_config.load()
        status = (probes or {}).get("status") or self.model_config.test_status()
        hosts = (probes or {}).get("hosts") or {"ok": False, "detail": "尚未检测"}
        result = self._results.get("model") or {}
        tested = result.get("tested") or {}

        default_state = "wait"
        default_detail = "未测试"
        if status["tested_ok"]:
            default_state, default_detail = "ok", f"连接正常 · {cfg['api_name']}"
        elif tested and tested.get("base_url") == cfg["base_url"] and not tested.get("ok", True):
            default_state, default_detail = "fault", tested.get("message") or "连不上"
        by_id["model"].update(
            {
                "hosts": {
                    "ok": hosts["ok"],
                    "detail": hosts["detail"],
                    "needs_admin": bool(result.get("needs_admin")),
                },
                "default": {
                    "state": default_state,
                    "detail": default_detail,
                    "base_url": cfg["base_url"],
                    "api_name": cfg["api_name"],
                    "endpoint": status["endpoint"],
                    "is_fallback": cfg["base_url"] != DEFAULTS["base_url"],
                },
                "fallback": {
                    "open": default_state == "fault",
                    "base_url": FALLBACK_BASE_URL,
                    "api_name": FALLBACK_API_NAME,
                    "api_key_url": FALLBACK_KEY_URL,
                },
                "needs_admin": bool(result.get("needs_admin")),
            }
        )
        verify = self._verify or {}
        by_id["verify"].update(
            {
                "prompt": verify_prompt(),
                "reply": verify.get("reply") or "",
                "verified_at": verify.get("at") or "",
            }
        )

    def _build(self, probes: dict) -> dict:
        node, pi, hosts, status = probes["node"], probes["pi"], probes["hosts"], probes["status"]
        ok_map = {
            "install_pi": node["ok"] and pi["ok"],
            "model": hosts["ok"] and status["tested_ok"],
            "verify": bool(self._verify and self._verify.get("ok")),
        }
        details = {
            "install_pi": (
                f"{node['detail']}；pi Agent {pi['version']}"
                if ok_map["install_pi"]
                else (node["detail"] if not node["ok"] else pi.get("error") or "未找到 pi")
            ),
            "model": hosts["detail"],
            "verify": (self._verify or {}).get("reply") or "还没有验证",
        }
        current = next(
            (sid for sid in STEP_IDS if not ok_map[sid] and sid not in self._skipped),
            None,
        )
        steps = []
        for meta in STEPS:
            sid = meta["id"]
            ok = ok_map[sid]
            result = self._results.get(sid)
            if ok:
                state = "done"
            elif sid in self._skipped:
                state = "skipped"
            elif result and not result.get("ok"):
                state = "fault"
            elif sid == current:
                state = "current"
            else:
                state = "pending"
            steps.append(
                {
                    **copy.deepcopy(meta),
                    "ok": ok,
                    "state": state,
                    "detail": details[sid],
                    "result": copy.deepcopy(result),
                }
            )
        self._decorate(steps, probes)
        ready = sum(1 for sid in STEP_IDS if ok_map[sid])
        return {
            "checked": True,
            "steps": steps,
            "ready": ready,
            "total": len(STEPS),
            "current": current,
            "all_done": ready == len(STEPS),
            "pi": dict(pi),
            "busy": copy.deepcopy(self._busy),
            "admin": bool(self._admin()),
        }

    def state(self, refresh: bool = True) -> dict:
        """向导状态。refresh=False 时不重新探测（启动时用，避免拖慢启动）。"""
        if refresh:
            probes = self._probe_all()
            with self._lock:
                self._probes = probes
        with self._lock:
            if self._probes is None:
                return self._provisional()
            return self._build(self._probes)

    # ------------------------------------------------------------------ 操作
    def skip(self, step_id: str, skipped: bool = True) -> dict:
        if step_id not in STEP_IDS:
            return {"ok": False, "message": "未知步骤", "state": self.state(refresh=False)}
        with self._lock:
            if skipped:
                self._skipped.add(step_id)
            else:
                self._skipped.discard(step_id)
        self._store()
        return {"ok": True, "state": self.state(refresh=False)}

    def run(self, step_id: str, payload: dict | None = None) -> dict:
        if step_id not in STEP_IDS:
            return {"ok": False, "started": False, "message": "未知步骤", "state": self.state(refresh=False)}
        with self._lock:
            if self._busy:
                return {
                    "ok": False,
                    "started": False,
                    "message": "上一步还在执行，请稍候",
                    "state": self._build(self._probes) if self._probes else self._provisional(),
                }
            self._busy = {"step_id": step_id, "started_at": _now(), "log": []}
            self._results.pop(step_id, None)
        threading.Thread(
            target=self._worker, args=(step_id, payload), daemon=True, name=f"setup-{step_id}"
        ).start()
        return {"ok": True, "started": True, "state": self.state(refresh=False)}

    def _log(self, text: str) -> None:
        with self._lock:
            if self._busy is not None:
                self._busy["log"].append(str(text))

    def _worker(self, step_id: str, payload: dict | None) -> None:
        try:
            if step_id == "install_pi":
                result = self._apply_install()
            elif step_id == "model":
                result = self._apply_model(payload)
            else:
                result = self._apply_verify()
        except Exception as exc:  # 后台线程不能吞异常
            result = {"ok": False, "message": f"执行出错：{exc}"}
        with self._lock:
            result["at"] = _now()
            self._results[step_id] = result
            self._store()  # 先落盘，再对外表示「已结束」
            self._busy = None

    # ------------------------------------------------------------------ 各步
    @staticmethod
    def _npm_install() -> tuple[int, str, str]:
        return run_cmd(f"npm install -g {PI_PACKAGE}", timeout=600)

    def _apply_install(self) -> dict:
        self._log("检查 Node.js")
        node_ok, _ = self.node.probe()
        if not node_ok:
            self._log("用 winget 安装 Node.js LTS")
            _, message = self.node.apply()
            self._log(message)
            node_ok, _ = self.node.probe()
            if not node_ok:
                return {
                    "ok": False,
                    "message": f"{message}。没有 winget 或安装失败时，请先手动安装 Node.js（{NODE_DOWNLOAD_URL}），再重新打开 WinPrep。",
                }
        self._log("检查 pi Agent")
        info = self.pi.available()
        if not info["ok"]:
            self._log(f"npm install -g {PI_PACKAGE}")
            code, out, err = self._npm()
            if code != 0:
                return {"ok": False, "message": f"npm 安装 pi Agent 失败：{_tail(err or out) or '未找到 npm'}"}
            info = self.pi.available()
            if not info["ok"]:
                return {
                    "ok": False,
                    "message": "pi Agent 已安装，但当前会话找不到 pi（PATH 未刷新）。请重新打开 WinPrep 后再点「执行这一步」。",
                }
        return {"ok": True, "message": f"pi Agent {info['version']} 已就绪"}

    def _apply_model(self, payload: dict | None) -> dict:
        self._log("检查 hosts 绑定")
        hosts_ok, _ = self.hosts.probe()
        if not hosts_ok:
            self._log("写入 hosts 绑定（先备份为 hosts.winprep.bak）")
            applied, message = self.hosts.apply()
            self._log(message)
            if not applied:
                return {"ok": False, "message": message, "needs_admin": "管理员" in message}

        if payload:
            base_url = str(payload.get("base_url") or FALLBACK_BASE_URL).strip()
            api_key = str(payload.get("api_key") or "").strip()
            api_name = str(payload.get("api_name") or FALLBACK_API_NAME).strip()
            label = "DeepSeek 官网"
        else:
            cfg = self.model_config.load()
            base_url, api_key, api_name = cfg["base_url"], cfg["api_key"], cfg["api_name"]
            label = "当前模型"
        tested = {"base_url": base_url, "api_name": api_name, "ok": False, "message": "", "endpoint": ""}
        if not api_key:
            tested["message"] = "API Key 不能为空"
            return {"ok": False, "message": tested["message"], "tested": tested}

        self._log(f"测试{label}：{base_url} · {api_name}")
        res = test_connection(base_url, api_key, api_name, timeout=20.0)
        tested.update({"ok": bool(res["ok"]), "message": res["message"], "endpoint": res.get("endpoint") or ""})
        if not res["ok"]:
            return {"ok": False, "message": res["message"], "tested": tested}

        if payload:
            saved = self.model_config.save(base_url, api_key, api_name)
            if not saved["ok"]:
                return {"ok": False, "message": "；".join(saved["errors"]), "tested": tested}
        self.model_config.mark_tested(tested["endpoint"])
        self.pi.agent_dir.write(self.model_config.pi_base_url(), api_name)
        return {"ok": True, "message": res["message"], "tested": tested}

    def _apply_verify(self) -> dict:
        prompt = verify_prompt()
        self._log(f"发送：{prompt}")
        res = self.pi.verify(on_line=lambda kind, text: self._log(text))
        if res["ok"]:
            with self._lock:
                self._verify = {"ok": True, "reply": res["reply"], "at": _now()}
            return {"ok": True, "message": "pi Agent 正常应答"}
        with self._lock:
            self._verify = None
        return {"ok": False, "message": res["error"] or "pi Agent 没有应答"}
