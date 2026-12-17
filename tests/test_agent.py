import tempfile
import time
import unittest
from pathlib import Path

from winprep import ai_tasks
from winprep.agent import AgentRunner


def wait_for(predicate, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if predicate():
            return True
        time.sleep(0.05)
    return False


class TestAgentRunner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmp.name)
        ai_tasks.ensure_tasks_file(self.data_dir / ai_tasks.TASKS_FILENAME)
        self.runner = AgentRunner(self.data_dir)

    def tearDown(self):
        self.tmp.cleanup()

    def test_full_flow_with_confirmations(self):
        snap = self.runner.start("清理并安装常用应用")
        self.assertIn(snap["status"], ("running", "waiting_confirm"))

        # 等待第一次确认（卸载清理）
        self.assertTrue(wait_for(lambda: self.runner.snapshot()["status"] == "waiting_confirm"))
        snap = self.runner.snapshot()
        self.assertIsNotNone(snap["confirmation"])
        self.assertIn("卸载", snap["confirmation"]["title"])
        self.assertIn("27", snap["confirmation"]["title"])
        self.assertEqual(snap["counts"]["categories"], 3)
        self.assertEqual(snap["totals"], {"tasks": 38, "excluded": 3})
        kinds = [e["kind"] for e in snap["events"]]
        self.assertIn("plan", kinds)
        self.assertIn("ask", kinds)
        active = [c for c in snap["categories"] if c["lamp"] == "active"]
        self.assertEqual(len(active), 1)

        # 允许第一个类别
        self.runner.confirm(True)
        self.assertTrue(
            wait_for(
                lambda: self.runner.snapshot()["confirmation"] is not None
                and "常用应用" in self.runner.snapshot()["confirmation"]["title"]
            )
        )
        snap = self.runner.snapshot()
        states = {c["title"]: c["state"] for c in snap["categories"]}
        self.assertEqual(states["卸载清理"], "done")

        # 驳回第二个类别
        self.runner.confirm(False)
        self.assertTrue(
            wait_for(
                lambda: self.runner.snapshot()["confirmation"] is not None
                and "系统优化" in self.runner.snapshot()["confirmation"]["title"]
            )
        )
        states = {c["title"]: c["state"] for c in self.runner.snapshot()["categories"]}
        self.assertEqual(states["常用应用及配置"], "skipped")

        # 允许第三个类别
        self.runner.confirm(True)
        self.assertTrue(wait_for(lambda: self.runner.snapshot()["status"] == "done"))
        snap = self.runner.snapshot()
        states = {c["title"]: c["state"] for c in snap["categories"]}
        self.assertEqual(states, {"卸载清理": "done", "常用应用及配置": "skipped", "系统优化": "done"})
        self.assertIsNone(snap["confirmation"])
        self.assertIn("ok", [e["kind"] for e in snap["events"]])
        self.assertEqual(snap["events"][-1]["kind"], "ok")  # 收尾事件与终态一起落定

        # 运行日志已写入
        logs = list((self.data_dir / "logs").glob("agent-*.md"))
        self.assertEqual(len(logs), 1)
        log_text = logs[0].read_text(encoding="utf-8")
        self.assertIn("pi Agent", log_text)
        self.assertIn("卸载清理", log_text)

    def test_pause_and_resume(self):
        # 只保留一个类别，允许一次后即可结束
        (self.data_dir / ai_tasks.TASKS_FILENAME).write_text(
            "# AI 任务清单\n\n## 卸载清理\n- [x] 卸载预装应用（3 项）\n", encoding="utf-8"
        )
        self.runner.start("清理预装软件")
        self.assertTrue(wait_for(lambda: self.runner.snapshot()["status"] == "waiting_confirm"))
        snap = self.runner.set_paused(True)
        self.assertEqual(snap["status"], "paused")
        self.assertTrue(snap["paused"])
        snap = self.runner.set_paused(False)
        self.assertEqual(snap["status"], "waiting_confirm")
        self.assertFalse(snap["paused"])
        self.runner.confirm(True)
        self.assertTrue(wait_for(lambda: self.runner.snapshot()["status"] == "done"))

    def test_default_goal_and_empty_tasks(self):
        # 空清单（没有类别）时应直接完成并记录提示
        (self.data_dir / ai_tasks.TASKS_FILENAME).write_text("# 空\n> 没有任务\n", encoding="utf-8")
        self.runner.start("")
        self.assertTrue(wait_for(lambda: self.runner.snapshot()["status"] == "done"))
        snap = self.runner.snapshot()
        self.assertEqual(snap["counts"]["categories"], 0)
        self.assertTrue(any("没有已勾选的任务" in e["text"] for e in snap["events"]))
        self.assertTrue(wait_for(lambda: len(list((self.data_dir / "logs").glob("agent-*.md"))) == 1))

    def test_run_with_nothing_checked_is_recorded(self):
        # 有类别但一项都没勾选：运行结束同样要留一条记录
        (self.data_dir / ai_tasks.TASKS_FILENAME).write_text(
            "# AI 任务清单\n\n## 卸载清理\n- [ ] 任务一\n- [ ] 任务二\n", encoding="utf-8"
        )
        self.runner.start("没有勾选")
        self.assertTrue(wait_for(lambda: self.runner.snapshot()["status"] == "done"))
        snap = self.runner.snapshot()
        self.assertEqual(snap["counts"], {"categories": 0, "tasks": 0})
        self.assertEqual(snap["totals"], {"tasks": 2, "excluded": 2})
        self.assertTrue(wait_for(lambda: len(list((self.data_dir / "logs").glob("agent-*.md"))) == 1))

    def test_restart_during_run_does_not_block(self):
        # 旧线程要拿 RunControl.lock 才能看到停止标志；开始新一轮时不能占着这把锁去等它
        self.runner.start("第一次")
        self.assertTrue(wait_for(lambda: self.runner.snapshot()["status"] == "waiting_confirm"))
        old_thread = self.runner._control._thread
        began = time.perf_counter()
        self.runner.start("第二次")
        elapsed = time.perf_counter() - began
        try:
            self.assertLess(elapsed, 1.0, "开始新一轮不应等到 join 超时")
            self.assertFalse(old_thread.is_alive())
            self.assertEqual(self.runner.snapshot()["goal"], "第二次")
        finally:
            self.runner._control.cancel_current()


if __name__ == "__main__":
    unittest.main()
