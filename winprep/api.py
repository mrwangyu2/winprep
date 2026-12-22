"""前端调用的业务 API 门面（HTTP /api/<method>）。

只负责把请求转交给各业务模块；窗口控制、诊断记录与 HTTP 传输分别在
winprep.window_control / diagnostics / http_api。
"""

from __future__ import annotations

from pathlib import Path

from . import ai_tasks, model_config
from .boot import collect_boot_info
from .elevate import relaunch_as_admin
from .history import HistoryStore
from .model_config import ModelConfig
from .net_prep import NetPrep
from .pi import PiRunner
from .run_engine import RunEngine
from .setup_wizard import SetupWizard


class Api:
    def __init__(self, base_dir: Path, pi=None):
        self.base_dir = Path(base_dir)
        self.data_dir = self.base_dir / "data"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.tasks_path = ai_tasks.ensure_tasks_file(self.data_dir / ai_tasks.TASKS_FILENAME)
        self.model_config = ModelConfig(self.data_dir)
        self.history = HistoryStore(self.data_dir)
        # pi 可注入（测试用假执行器），应用里用真实的 PiRunner
        self.pi = pi or PiRunner(self.data_dir, model_config=self.model_config)
        self.wizard = SetupWizard(self.data_dir, model_config=self.model_config, pi=self.pi)
        self.net = NetPrep(self.data_dir)
        self.engine = RunEngine(self.data_dir, pi=self.pi, history=self.history)

    # ------------------------------------------------------------ 启动信息
    def get_boot(self):
        return collect_boot_info(self)

    # ------------------------------------------------------------ 基础配置（3 步向导）
    def setup_state(self, refresh=True):
        return self.wizard.state(bool(refresh))

    def setup_run(self, step_id, payload=None):
        return self.wizard.run(str(step_id), payload if isinstance(payload, dict) else None)

    def setup_skip(self, step_id, skipped=True):
        return self.wizard.skip(str(step_id), bool(skipped))

    # ------------------------------------------------------------ 翻墙准备项
    def net_state(self, refresh=True):
        return self.net.state(bool(refresh))

    def net_run(self):
        return self.net.run()

    # ------------------------------------------------------------ 任务配置（Markdown 清单）
    def get_tasks_md(self):
        return {
            "content": ai_tasks.read_tasks_file(self.tasks_path),
            "path": str(self.tasks_path.resolve()),
        }

    def parse_tasks(self, content):
        return ai_tasks.parse_markdown(str(content or ""))

    def save_tasks_md(self, content):
        return ai_tasks.save_and_parse(self.tasks_path, str(content or ""))

    # ------------------------------------------------------------ 模型连接
    def get_model_config(self):
        return self.model_config.view()

    def save_model_config(self, base_url=None, api_key=None, api_name=None):
        return self.model_config.save(base_url, api_key, api_name)

    def reset_model_config(self):
        return self.model_config.reset()

    def test_model_config(self, base_url=None, api_key=None, api_name=None):
        return model_config.test_connection(base_url, api_key, api_name)

    # ------------------------------------------------------------ 执行历史
    def history_list(self):
        """历史列表：摘要项 + 各结果数量。"""
        return self.history.list()

    def history_get(self, record_id):
        """单条运行记录（含完整时间线）；不存在时返回 None。"""
        return self.history.get(record_id)

    def history_delete(self, record_id):
        return {"ok": self.history.delete(record_id)}

    def history_clear(self):
        return {"ok": True, "removed": self.history.clear()}

    def history_export(self, record_id):
        """该条记录的 Markdown：{filename, content}；不存在时返回 None。"""
        return self.history.export(record_id)

    # ------------------------------------------------------------ 任务执行（逐项、幂等）
    def run_state(self):
        return self.engine.snapshot()

    def run_summary(self):
        """启动信息里的运行概览（不触发任何执行）。"""
        return self.engine.summary()

    def run_start(self):
        """开始（或重新开始）一轮：先逐项检查，已完成的跳过，停在第一项未完成的任务。"""
        return self.engine.start()

    def run_execute(self):
        return self.engine.execute()

    def run_confirm(self, allow):
        return self.engine.confirm(bool(allow))

    def run_skip(self):
        return self.engine.skip()

    def run_retry(self):
        return self.engine.retry()

    def run_pause(self):
        return self.engine.pause()

    def run_resume(self):
        return self.engine.resume()

    def run_stop(self):
        return self.engine.stop()

    def run_continuous(self, allow):
        """「连续执行」开关：开启后当前项完成后自动执行下一项，需要确认时自动允许。"""
        return self.engine.set_continuous(bool(allow))

    # ------------------------------------------------------------ 管理员权限
    def relaunch_admin(self):
        """以管理员身份重启 WinPrep；发起成功后前端关闭当前窗口。"""
        self.engine.stop()  # 先结束进行中的运行并留痕
        ok, message = relaunch_as_admin()
        return {"ok": ok, "message": message}


def rpc_handlers(api: Api) -> dict:
    """返回可被 HTTP 层分发的公开方法（名称 → 绑定方法）。"""
    cls = type(api)
    return {
        name: getattr(api, name)
        for name in dir(cls)
        if not name.startswith("_") and callable(getattr(cls, name, None))
    }
