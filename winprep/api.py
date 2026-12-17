"""前端调用的业务 API 门面（HTTP /api/<method>）。

只负责把请求转交给各业务模块；窗口控制、诊断记录与 HTTP 传输分别在
winprep.window_control / diagnostics / http_api。
"""

from __future__ import annotations

from pathlib import Path

from . import ai_tasks, model_config
from .agent import AgentRunner
from .basic_config import BasicConfig
from .boot import collect_boot_info
from .history import HistoryStore
from .model_config import ModelConfig


class Api:
    def __init__(self, base_dir: Path):
        self.base_dir = Path(base_dir)
        self.data_dir = self.base_dir / "data"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.tasks_path = ai_tasks.ensure_tasks_file(self.data_dir / ai_tasks.TASKS_FILENAME)
        self.basic = BasicConfig(self.data_dir)
        self.runner = AgentRunner(self.data_dir)
        self.model_config = ModelConfig(self.data_dir)
        self.history = HistoryStore(self.data_dir)

    # ------------------------------------------------------------ 启动信息
    def get_boot(self):
        return collect_boot_info(self.basic, self.model_config, self.tasks_path)

    # ------------------------------------------------------------ 基本配置
    def probe_all(self):
        return self.basic.probe_all()

    def run_step(self, step_id):
        return self.basic.run_step(str(step_id))

    def fix_all(self):
        return self.basic.fix_all()

    # ------------------------------------------------------------ AI 任务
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

    # ------------------------------------------------------------ pi Agent
    def agent_start(self, goal=None):
        return self.runner.start(goal)

    def agent_state(self):
        return self.runner.snapshot()

    def agent_confirm(self, allow=None):
        return self.runner.confirm(bool(allow))

    def agent_pause(self, paused=None):
        return self.runner.set_paused(bool(paused))

    # ------------------------------------------------------------ 执行历史
    def history_list(self):
        """历史列表：摘要项 + 各结果数量（全部 / 已完成 / 含驳回 / 已终止）。"""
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


def rpc_handlers(api: Api) -> dict:
    """返回可被 HTTP 层分发的公开方法（名称 → 绑定方法）。"""
    cls = type(api)
    return {
        name: getattr(api, name)
        for name in dir(cls)
        if not name.startswith("_") and callable(getattr(cls, name, None))
    }
