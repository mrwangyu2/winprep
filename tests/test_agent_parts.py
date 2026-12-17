import tempfile
import time
import unittest
from pathlib import Path

from winprep import ai_tasks
from winprep.agent import AgentRunner
from winprep.agent_log import RunLogWriter
from winprep.history import HistoryStore
from winprep.demo_agent import DemoAgentBackend, clean_name, kind_of
from winprep.run_control import PENDING, RunControl
from winprep.session import SessionState
from winprep.task_plan import load_plan

SNAPSHOT_KEYS = [
    "categories",
    "confirmation",
    "counts",
    "events",
    "goal",
    "id",
    "paused",
    "started_at",
    "status",
    "totals",
]


def _categories(*titles):
    return [
        {
            "title": t,
            "count_checked": 1,
            "count_total": 1,
            "state": "pending",
            "lamp": "pending",
            "meta": "待开始",
            "tasks": ["任务"],
        }
        for t in titles
    ]


class TestSessionState(unittest.TestCase):
    def _session(self):
        return SessionState.begin("目标", _categories("卸载清理"), {"categories": 1, "tasks": 1})

    def test_confirm_flow(self):
        s = self._session()
        self.assertEqual(s.status, "running")
        self.assertTrue(s.active)

        s.set_category("卸载清理", "active", "分析中")
        self.assertEqual(s.categories[0]["lamp"], "active")

        s.wait_confirm({"title": "卸载 27 个预装应用"}, "卸载清理")
        self.assertEqual(s.status, "waiting_confirm")
        self.assertEqual(s.categories[0]["state"], "waiting")
        self.assertEqual(s.categories[0]["meta"], "执行中 · 等待确认")

        s.pause()
        self.assertEqual((s.status, s.paused), ("paused", True))
        s.unpause()
        self.assertEqual((s.status, s.paused), ("waiting_confirm", False))

        s.decide()
        self.assertEqual((s.status, s.paused), ("running", False))
        self.assertIsNotNone(s.confirmation)  # 卡片由工作线程取走决策后撤下
        s.resume()
        self.assertIsNone(s.confirmation)
        self.assertEqual(s.status, "running")

        s.set_category("卸载清理", "done", "已完成")
        self.assertEqual(s.categories[0]["lamp"], "ok")
        s.complete()
        self.assertEqual(s.status, "done")
        self.assertFalse(s.active)

    def test_complete_while_paused_ends_done(self):
        # 暂停标志在最后一刻才落下时也要落到终态，否则会话会停在「已暂停」而线程已退出
        s = self._session()
        s.pause()
        s.complete()
        self.assertEqual((s.status, s.paused), ("done", False))
        self.assertFalse(s.active)

    def test_stop(self):
        s = self._session()
        s.wait_confirm({"title": "x"}, "卸载清理")
        s.stop()
        self.assertEqual(s.status, "stopped")
        self.assertIsNone(s.confirmation)
        self.assertFalse(s.active)

    def test_idle(self):
        idle = SessionState.idle()
        self.assertEqual(idle.status, "idle")
        self.assertEqual(idle.counts, {"categories": 0, "tasks": 0})
        self.assertFalse(idle.active)
        self.assertEqual(sorted(idle.snapshot()), SNAPSHOT_KEYS)

    def test_snapshot_is_public_deep_copy(self):
        s = self._session()
        s.add_event("plan", "规划")
        snap = s.snapshot()
        self.assertEqual(sorted(snap), SNAPSHOT_KEYS)
        snap["events"].append({"time": "x"})
        snap["categories"][0]["title"] = "被改"
        self.assertEqual(len(s.events), 1)
        self.assertEqual(s.categories[0]["title"], "卸载清理")


class TestRunControl(unittest.TestCase):
    def test_decision_pending_then_value(self):
        control = RunControl()
        self.assertIs(control.take_decision(), PENDING)
        control.submit_decision(True)
        self.assertIs(control.take_decision(), True)
        self.assertIs(control.take_decision(), PENDING)

    def test_cancel_discards_pending_decision(self):
        control = RunControl()
        control.submit_decision(True)
        control.cancel_current()
        self.assertIs(control.take_decision(), PENDING)
        self.assertFalse(control.stop_requested)

    def test_spawn_and_cancel_joins_thread(self):
        control = RunControl()

        def worker():
            while not control.stop_requested:
                time.sleep(0.01)

        control.spawn(worker)
        control.cancel_current()
        self.assertFalse(control.stop_requested)
        self.assertFalse(control._thread.is_alive())


class TestTaskPlan(unittest.TestCase):
    def test_load_plan(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / ai_tasks.TASKS_FILENAME
            path.write_text(
                "# 清单\n\n## 清理\n- [x] 任务一\n- [ ] 任务二\n\n## 空类别\n\n## 优化\n- [x] 任务三\n",
                encoding="utf-8",
            )
            plan = load_plan(path)
        self.assertEqual([c["title"] for c in plan.selected], ["清理", "优化"])
        self.assertEqual([c["title"] for c in plan.categories], ["清理", "优化"])  # 空类别不生成进度行
        self.assertEqual(plan.categories[0]["count_checked"], 1)
        self.assertEqual(plan.categories[0]["count_total"], 2)
        self.assertEqual(plan.categories[0]["tasks"], ["任务一"])
        self.assertEqual(plan.counts, {"categories": 2, "tasks": 2})
        self.assertEqual(plan.totals, {"tasks": 3, "excluded": 1})


class TestDemoAgentBackend(unittest.TestCase):
    def test_kind_of(self):
        self.assertEqual(kind_of("卸载清理"), "cleanup")
        self.assertEqual(kind_of("常用应用及配置"), "apps")
        self.assertEqual(kind_of("系统优化"), "optimize")
        self.assertEqual(kind_of("其它"), "generic")

    def test_explicit_mapping_wins_over_keywords(self):
        from unittest import mock

        from winprep import demo_agent

        with mock.patch.dict(demo_agent.CATEGORY_KINDS, {"网络优化": demo_agent.KIND_APPS}):
            self.assertEqual(kind_of("网络优化"), "apps")  # 标题含「优化」，但显式登记为 apps
        self.assertEqual(kind_of("网络优化"), "optimize")  # 未登记时退回关键词推断

    def test_clean_name(self):
        self.assertEqual(clean_name("卸载预装应用（27 项；不存在则跳过）"), "卸载预装应用")

    def test_cleanup_confirmation(self):
        cat = {
            "title": "卸载清理",
            "tasks": [
                {"name": "卸载预装应用（27 项；不存在则跳过）"},
                {"name": "精简自启动项（现有 15 项，停用 6 项，清理 2 项失效）"},
            ],
        }
        cf = DemoAgentBackend().build_confirmation(cat)
        self.assertEqual(cf["title"], "卸载 27 个预装应用")
        self.assertIn("27", cf["impact"])

    def test_apps_confirmation_summarizes(self):
        cat = {"title": "常用应用及配置", "tasks": [{"name": f"安装第 {i} 项（winget: X{i}）"} for i in range(9)]}
        cf = DemoAgentBackend().build_confirmation(cat)
        self.assertEqual(cf["title"], "安装并配置常用应用")
        self.assertIn("共 9 项", cf["desc"])
        self.assertIn("安装第 0 项", cf["desc"])
        self.assertNotIn("安装第 2 项", cf["desc"])

    def test_optimize_and_generic_confirmation(self):
        backend = DemoAgentBackend()
        optimize = backend.build_confirmation({"title": "系统优化", "tasks": [{"name": "a"}, {"name": "b"}]})
        self.assertEqual(optimize["title"], "应用系统优化设置")
        self.assertIn("2 项", optimize["impact"])
        generic = backend.build_confirmation({"title": "其它", "tasks": [{"name": "a"}]})
        self.assertEqual(generic["title"], "执行「其它」")

    def test_pre_tools(self):
        backend = DemoAgentBackend()
        self.assertEqual(len(backend.pre_tools({"title": "卸载清理", "tasks": []})), 2)
        apps = backend.pre_tools({"title": "常用应用及配置", "tasks": [{"name": f"安装第 {i} 项（x）"} for i in range(9)]})
        self.assertEqual(len(apps), 1)
        self.assertIn("等 9 项", apps[0])
        self.assertIn("只读", backend.pre_tools({"title": "其它", "tasks": []})[0])

    def test_execute_emits_tool_then_ok(self):
        events, sleeps = [], []
        DemoAgentBackend().execute(
            {"title": "系统优化", "tasks": [{"name": "x"}]},
            {"command": "powercfg /h off"},
            lambda kind, text: events.append((kind, text)),
            lambda seconds: sleeps.append(seconds),
        )
        self.assertEqual(events[0], ("tool", "powercfg /h off"))
        self.assertEqual(events[1][0], "ok")
        self.assertIn("系统优化 完成", events[1][1])
        self.assertEqual(sleeps, [0.6])


class TestRunLogWriter(unittest.TestCase):
    def test_writes_history_record(self):
        with tempfile.TemporaryDirectory() as td:
            session = SessionState.begin("目标", _categories("卸载清理"), {"categories": 1, "tasks": 2})
            session.add_event("plan", "规划")
            session.set_category("卸载清理", "done", "已完成")
            session.complete()
            RunLogWriter(Path(td)).write(session)

            logs = list((Path(td) / "logs").glob("agent-*.md"))
            self.assertEqual(len(logs), 1)
            text = logs[0].read_text(encoding="utf-8")
            record = HistoryStore(Path(td)).get(session.id)
        self.assertIn("pi Agent", text)
        self.assertIn("**PLAN** 规划", text)
        self.assertIn("卸载清理：已完成（1 项）", text)
        self.assertEqual(record["result"], "completed")
        self.assertEqual(record["status"], "done")


class TestAgentRunnerSnapshot(unittest.TestCase):
    def test_snapshot_has_no_internal_fields(self):
        with tempfile.TemporaryDirectory() as td:
            data_dir = Path(td)
            (data_dir / ai_tasks.TASKS_FILENAME).write_text(
                "# 清单\n\n## 清理\n- [x] 任务一\n", encoding="utf-8"
            )
            runner = AgentRunner(data_dir)
            idle = runner.snapshot()
            self.assertEqual(idle["status"], "idle")
            self.assertEqual(sorted(idle), SNAPSHOT_KEYS)

            runner.start("目标")
            self._wait(runner, "waiting_confirm")
            snap = runner.snapshot()
            self.assertEqual(sorted(snap), SNAPSHOT_KEYS)
            self.assertNotIn("parsed", snap)
            self.assertNotIn("selected", snap)
            self.assertEqual(snap["counts"], {"categories": 1, "tasks": 1})
            self.assertEqual(snap["totals"], {"tasks": 1, "excluded": 0})

            runner.confirm(True)
            self._wait(runner, "done")
            self.assertEqual(runner.snapshot()["status"], "done")

    @staticmethod
    def _wait(runner, status, timeout=5.0):
        deadline = time.time() + timeout
        while time.time() < deadline and runner.snapshot()["status"] != status:
            time.sleep(0.05)
        return runner.snapshot()["status"] == status


if __name__ == "__main__":
    unittest.main()
