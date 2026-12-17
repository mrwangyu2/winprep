"""pi Agent 任务执行引擎（会话编排）。

只负责会话生命周期：启动/快照、暂停与继续、确认等待、线程停止。
演示用的探测/确认/执行文案由注入的 backend 提供（默认 DemoAgentBackend），
运行日志由注入的 RunLogWriter 持久化，任务计划由 task_plan 加载，
状态迁移集中在 SessionState，线程与确认信号由 RunControl 管理。
"""

from __future__ import annotations

import threading
import time
from pathlib import Path

from .agent_log import RunLogWriter
from .demo_agent import DemoAgentBackend
from .run_control import PENDING, RunControl
from .session import SessionState
from .task_plan import TaskPlan, load_plan
from .task_repository import TASKS_FILENAME

DEFAULT_GOAL = (
    "按清单清理预装应用与卸载残留，按本机已装软件安装常用应用，配置开发环境并优化系统。"
)


class _StopRun(Exception):
    pass


class AgentRunner:
    def __init__(self, data_dir: Path, backend=None, log_writer=None):
        self.data_dir = Path(data_dir)
        self._tasks_path = self.data_dir / TASKS_FILENAME
        self._backend = backend or DemoAgentBackend()
        self._log_writer = log_writer or RunLogWriter(self.data_dir)
        self._control = RunControl()
        #: 串行化「开始一轮」；等待旧线程退出时不持有 RunControl.lock
        self._start_lock = threading.Lock()
        self._session: SessionState | None = None
        self.last_goal = DEFAULT_GOAL

    # ------------------------------------------------------------ 公共接口
    def snapshot(self) -> dict:
        with self._control.lock:
            return (self._session or SessionState.idle()).snapshot()

    def start(self, goal: str | None = None) -> dict:
        with self._start_lock:
            return self._start((goal or "").strip() or DEFAULT_GOAL)

    def confirm(self, allow: bool) -> dict:
        with self._control.lock:
            sess = self._session
            if sess and sess.status in ("waiting_confirm", "paused") and sess.confirmation:
                sess.decide()
                self._control.submit_decision(allow)
            return (sess or SessionState.idle()).snapshot()

    def set_paused(self, paused: bool) -> dict:
        with self._control.lock:
            sess = self._session
            if sess and sess.active:
                sess.pause() if paused else sess.unpause()
            return (sess or SessionState.idle()).snapshot()

    # ------------------------------------------------------------ 内部实现
    def _start(self, goal: str) -> dict:
        """停掉上一轮再开新一轮。

        cancel_current() 会等旧线程退出；这段时间不能持有 RunControl.lock，
        否则旧线程拿不到锁、看不到停止标志，只能等 join 超时（界面跟着卡住）。
        """
        self._control.cancel_current()
        with self._control.lock:
            return self._start_locked(goal)

    def _start_locked(self, goal: str) -> dict:
        self.last_goal = goal
        plan = load_plan(self._tasks_path)
        sess = SessionState.begin(goal, plan.categories, plan.counts, totals=plan.totals)
        self._session = sess
        self._control.arm()
        self._control.spawn(self._run, (sess, plan))
        return sess.snapshot()

    def _ensure_current(self, sess: SessionState) -> None:
        if self._session is not sess or self._control.stop_requested:
            raise _StopRun

    def _emit(self, sess: SessionState, kind: str, text: str) -> None:
        with self._control.lock:
            self._ensure_current(sess)
            sess.add_event(kind, text)

    def _set_cat(self, sess: SessionState, title: str, state: str, meta: str) -> None:
        with self._control.lock:
            self._ensure_current(sess)
            sess.set_category(title, state, meta)

    def _sleep(self, sess: SessionState, seconds: float) -> None:
        """可被暂停、停止与会话替换打断的等待。"""
        elapsed = 0.0
        step = 0.04
        while elapsed < seconds:
            with self._control.lock:
                self._ensure_current(sess)
                paused = sess.paused
            if not paused:
                elapsed += step
            time.sleep(step)

    def _wait_confirm(self, sess: SessionState) -> bool:
        while True:
            with self._control.lock:
                self._ensure_current(sess)
            decision = self._control.take_decision()
            if decision is PENDING:
                continue
            if decision is None:
                raise _StopRun
            return decision

    def _execute_category(self, sess: SessionState, cat: dict, cf: dict) -> None:
        """演示执行器入口：把事件发射/等待能力交给 backend。"""
        self._backend.execute(
            cat,
            cf,
            emit=lambda kind, text: self._emit(sess, kind, text),
            sleep=lambda seconds: self._sleep(sess, seconds),
        )

    # ------------------------------------------------------------ 会话流程
    def _run_category(self, sess: SessionState, cat: dict) -> None:
        title = cat["title"]
        self._set_cat(sess, title, "active", "分析中")
        self._emit(sess, "plan", f"处理「{title}」：{len(cat['tasks'])} 项任务")
        self._sleep(sess, 0.35)
        for line in self._backend.pre_tools(cat):
            self._emit(sess, "tool", line)
            self._sleep(sess, 0.4)

        cf = self._backend.build_confirmation(cat)
        with self._control.lock:
            self._ensure_current(sess)
            sess.wait_confirm(cf, title)
        self._emit(sess, "ask", f"需要确认：{cf['title']}，是否允许？")

        decision = self._wait_confirm(sess)
        with self._control.lock:
            self._ensure_current(sess)
            sess.resume()
        if not decision:
            self._set_cat(sess, title, "skipped", "已驳回 · 已跳过")
            self._emit(sess, "info", f"已驳回：跳过「{title}」")
            self._sleep(sess, 0.3)
            return

        self._set_cat(sess, title, "active", "执行中")
        self._execute_category(sess, cat, cf)
        self._sleep(sess, 0.35)
        self._set_cat(sess, title, "done", "已完成")

    def _run(self, sess: SessionState, plan: TaskPlan) -> None:
        try:
            selected = plan.selected
            if not selected:
                self._emit(sess, "info", "任务清单里没有已勾选的任务，请先在「AI 任务」中勾选")
                with self._control.lock:
                    if self._session is sess:
                        sess.complete()
                self._log_writer.write(sess)
                return

            self._emit(
                sess,
                "plan",
                f"读取任务清单：{len(plan.categories)} 个类别 · {plan.counts['tasks']} 项待执行"
                f" · {plan.totals['excluded']} 项排除",
            )
            self._sleep(sess, 0.45)

            plan_bits = " → ".join(f"{c['title']} {len(c['tasks'])} 项" for c in selected)
            self._emit(sess, "plan", f"生成计划：{plan_bits}")
            self._sleep(sess, 0.45)

            for cat in selected:
                self._run_category(sess, cat)

            with self._control.lock:
                self._ensure_current(sess)
                # 最后一条事件与终态一起落定：此后即使被新一轮取消，记录也是完整的
                sess.add_event("ok", "全部任务已处理完毕 · 结果已记录")
                sess.complete()
            self._log_writer.write(sess)
        except _StopRun:
            with self._control.lock:
                if self._session is sess and sess.status != "done":
                    sess.stop()
            self._log_writer.write(sess)
        except Exception as exc:  # pragma: no cover - 防御
            with self._control.lock:
                if self._session is sess:
                    sess.stop()
            try:
                self._emit(sess, "info", f"执行异常：{exc}")
            except Exception:
                pass
            self._log_writer.write(sess)
