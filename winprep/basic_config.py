"""基本配置门面：调度「网络环境（翻墙）」与「AI 与开发环境」步骤。

职责仅限：步骤注册表、短时缓存、单步执行（run_step）与全部执行（fix_all）。
具体探测/安装/持久化分别由 winprep.basic 下的模块承担：
    - steps（步骤绑定）      - packages / detection / client_installer / winget_installer
    - node_step / python_step / cli_tools_step / ai_env_step / connectivity
    - summary_builder（摘要构建）  - summary_store（state.json 存储）

读取约定：summary() 只读（命中缓存或重新探测，不落盘）；
probe_all() / run_step() / fix_all() 在重新探测后把摘要写入 state.json。
"""

from __future__ import annotations

import threading
import time
from pathlib import Path

from .basic.client_installer import ClientInstaller
from .basic.connectivity import ConnectivityChecker
from .basic.constants import CLI_TOOLS, CONNECTIVITY_URL, MODULES, SOFTWARE_SOURCE_URL
from .basic.packages import SoftwarePackages
from .basic.settings import SettingsStore
from .basic.steps import build_dev_env, build_steps
from .basic.summary_builder import build_probe_summary, build_provisional_summary
from .basic.summary_store import SummaryStore
from .basic.winget_installer import WingetInstaller

__all__ = ["BasicConfig", "MODULES", "SOFTWARE_SOURCE_URL", "CLI_TOOLS", "CONNECTIVITY_URL"]


class BasicConfig:
    def __init__(self, data_dir: Path, cache_seconds: float = 8.0):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.cache_seconds = cache_seconds
        self._lock = threading.RLock()
        #: 串行化会写入 state.json 的操作（probe_all / run_step / fix_all）。
        #: 安装器在它里面运行（可能几分钟），所以只读摘要 summary() 不拿它，不会被安装阻塞。
        self._run_lock = threading.Lock()
        self._cache: dict | None = None
        self._cache_ts = 0.0

        settings = SettingsStore(self.data_dir)
        self._packages = SoftwarePackages(self.data_dir, settings)
        self._connectivity = ConnectivityChecker()
        self._summary_store = SummaryStore(self.data_dir)
        dev_env = build_dev_env(WingetInstaller(), settings)
        self.steps = build_steps(ClientInstaller(self._packages), self._connectivity, dev_env)
        self._packages.ensure_dir()

    # ------------------------------------------------------------------ 基础
    def step_by_id(self, step_id: str) -> dict | None:
        for step in self.steps:
            if step["id"] == step_id:
                return step
        return None

    def _safe_probe(self, step: dict) -> tuple[bool, str]:
        try:
            ok, detail = step["probe_fn"]()
            return bool(ok), str(detail)
        except Exception as exc:  # pragma: no cover - 防御
            return False, f"预检异常：{exc}"

    def _safe_apply(self, step: dict) -> tuple[bool, str]:
        try:
            ok, detail = step["apply_fn"]()
            return bool(ok), str(detail)
        except Exception as exc:
            return False, f"执行异常：{exc}"

    # ------------------------------------------------------------ 摘要与执行
    def initial_summary(self) -> dict:
        """启动时立即返回：优先上次预检结果，其次占位状态；不会触发慢探测。"""
        saved = self._summary_store.read()
        if saved is not None:
            return saved
        return build_provisional_summary(MODULES, self.steps)

    def summary(self, force: bool = False) -> dict:
        """返回所有步骤的当前状态（只读）；带短时缓存，force=True 强制重新预检。"""
        with self._lock:
            if not force and self._cache is not None and (time.time() - self._cache_ts) < self.cache_seconds:
                return self._cache
            data = build_probe_summary(MODULES, self.steps, self._safe_probe)
            self._cache = data
            self._cache_ts = time.time()
            return data

    def _reprobe_and_save(self) -> dict:
        """强制重新预检并把结果写入 state.json（调用方需持有 _run_lock）。"""
        data = self.summary(force=True)
        self._summary_store.save(data)
        return data

    def probe_all(self) -> dict:
        with self._run_lock:
            with self._lock:
                return self._reprobe_and_save()

    def run_step(self, step_id: str) -> dict:
        step = self.step_by_id(step_id)
        if step is None:
            return {"ok": False, "message": f"未知步骤：{step_id}", "summary": self.summary()}
        with self._run_lock:
            ok, message = self._safe_apply(step)
            with self._lock:
                self._cache = None
                summary = self._reprobe_and_save()
        return {"ok": ok, "message": message, "step_id": step_id, "summary": summary}

    def fix_all(self) -> dict:
        with self._run_lock:
            before = self.summary(force=True)
            status_map = {s["id"]: s for m in before["modules"] for s in m["steps"]}
            results = []
            for step in self.steps:
                cur = status_map.get(step["id"])
                if cur and cur["ok"]:
                    results.append(
                        {
                            "id": step["id"],
                            "name": step["name"],
                            "ok": True,
                            "skipped": True,
                            "message": "已满足，跳过",
                        }
                    )
                    continue
                ok, message = self._safe_apply(step)
                results.append(
                    {
                        "id": step["id"],
                        "name": step["name"],
                        "ok": ok,
                        "skipped": False,
                        "message": message,
                    }
                )
            with self._lock:
                self._cache = None
                summary = self._reprobe_and_save()
        return {
            "ok": all(r["ok"] for r in results),
            "results": results,
            "summary": summary,
        }
