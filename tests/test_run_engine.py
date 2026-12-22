import tempfile
import threading
import time
import unittest
from pathlib import Path

from winprep.history import HistoryStore
from winprep.run_engine import RunEngine

DOC = """# 清单

## 甲类
- [x] 任务一
  - 卸载：东西一
  - 验收：东西一不存在
- [x] 任务二
  - 验收：东西二不存在
- [x] 任务三
  - 验收：东西三不存在

## 乙类
- [x] 任务四
  - 验收：东西四不存在
- [ ] 不执行的任务
"""

SNAPSHOT_KEYS = {
    "id", "status", "paused", "rerun", "continuous", "started_at", "elapsed_ms", "rev", "counts",
    "categories", "tasks", "current", "result",
}


def done(summary="已经完成"):
    return {
        "ok": True,
        "parsed": True,
        "verdict": {
            "verdict": "done", "summary": summary, "evidence": ["证据"], "check_text": "",
            "plan": [], "writes": False, "confirm_summary": "",
        },
        "error": "",
        "aborted": False,
    }


def todo(summary="还没做", writes=True, parsed=True, plan=None):
    return {
        "ok": True,
        "parsed": parsed,
        "verdict": {
            "verdict": "not_done", "summary": summary, "evidence": ["证据"], "check_text": "检查什么",
            "plan": plan if plan is not None else [{"text": "卸载：东西", "tag": "需要管理员"}],
            "writes": writes, "confirm_summary": "卸载 1 个东西",
        },
        "error": "",
        "aborted": False,
    }


def exec_ok(summary="已卸载并复检"):
    return {"ok": True, "result": {"result": "ok", "summary": summary, "reason": ""}, "error": "", "aborted": False}


def exec_failed(reason="拒绝访问，需要管理员权限"):
    return {"ok": False, "result": {"result": "failed", "summary": "", "reason": reason}, "error": reason, "aborted": False}


class FakePi:
    """按脚本返回结果的假 pi；gate 置位时模拟耗时，期间 cancel() 会让它提前返回。"""

    def __init__(self, checks, executes=()):
        self.checks = list(checks)
        self.executes = list(executes)
        self.check_calls = []
        self.execute_calls = []
        self.cancelled = 0
        self.gate: threading.Event | None = None
        self.entered = threading.Event()
        self._busy = False
        self._cancel = threading.Event()

    def _call(self, script, label, on_line):
        self._busy = True
        self._cancel.clear()
        self.entered.set()
        try:
            if on_line:
                on_line("tool", label)
            if self.gate is not None:
                self.gate.wait(10)
            if self._cancel.is_set():
                return {"ok": False, "parsed": False, "verdict": {"verdict": "not_done", "summary": "已中止", "evidence": [], "check_text": "", "plan": [], "writes": True, "confirm_summary": ""}, "error": "已暂停", "aborted": True}
            if not script:
                raise AssertionError("脚本用完了：" + label)
            return script.pop(0)
        finally:
            self._busy = False

    def check(self, task, policy, on_line=None):
        self.check_calls.append(task.name)
        return self._call(self.checks, "只读检查 " + task.name, on_line)

    def execute(self, task, plan, policy, on_line=None):
        self.execute_calls.append((task.name, [dict(row) for row in plan]))
        return self._call(self.executes, "执行 " + task.name, on_line)

    def cancel(self, reason="user"):
        if self._busy:
            self.cancelled += 1
            self._cancel.set()
            if self.gate is not None:
                self.gate.set()


def wait_status(engine, status, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if engine.snapshot()["status"] == status:
            return True
        time.sleep(0.02)
    return False


class EngineCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.tasks = self.root / "winprep-agent-tasks.md"
        self.tasks.write_text(DOC, encoding="utf-8")
        self.history = HistoryStore(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def engine(self, pi):
        return RunEngine(self.root, pi=pi, history=self.history, tasks_path=self.tasks)

    def states(self, engine):
        return [t["state"] for t in engine.snapshot()["tasks"]]

    def records(self):
        return self.history.list()["items"]


class TestIdle(EngineCase):
    def test_idle_snapshot(self):
        snap = self.engine(FakePi([])).snapshot()
        self.assertEqual(set(snap), SNAPSHOT_KEYS)
        self.assertEqual(snap["status"], "idle")
        self.assertIsNone(snap["current"])
        self.assertEqual(snap["counts"]["total"], 0)

    def test_actions_are_refused_when_idle(self):
        engine = self.engine(FakePi([]))
        for action in (engine.execute, engine.skip, engine.retry, engine.resume, engine.pause, engine.stop):
            self.assertFalse(action()["ok"])
        self.assertEqual(self.records(), [])


class TestStart(EngineCase):
    def test_skips_done_tasks_and_stops_at_first_not_done(self):
        engine = self.engine(FakePi([done(), done(), todo()]))
        self.assertTrue(engine.start()["ok"])
        self.assertTrue(wait_status(engine, "ready"))
        snap = engine.snapshot()
        self.assertEqual(self.states(engine), ["done_skipped", "done_skipped", "ready", "pending"])
        self.assertEqual(snap["counts"]["done"], 2)
        self.assertEqual(snap["counts"]["pending"], 1)
        self.assertEqual(snap["current"]["key"], "c0t2")
        self.assertEqual(snap["current"]["name"], "任务三")
        self.assertEqual(snap["current"]["check"]["verdict"], "not_done")
        self.assertEqual(snap["current"]["check"]["text"], "检查什么")
        self.assertEqual(snap["current"]["skipped_before"], 2)
        self.assertEqual(snap["current"]["plan"], [{"text": "卸载：东西", "tag": "需要管理员"}])
        self.assertTrue(any("先检查了前 2 项" in line["text"] for line in snap["current"]["log"]))
        self.assertEqual([c["state"] for c in snap["categories"]], ["active", "pending"])
        self.assertEqual(self.records(), [])  # 进行中不进历史

    def test_unparsed_verdict_is_treated_as_not_done(self):
        engine = self.engine(FakePi([todo(parsed=False, summary="检查结果无法解析")]))
        engine.start()
        self.assertTrue(wait_status(engine, "ready"))
        check = engine.snapshot()["current"]["check"]
        self.assertFalse(check["parsed"])
        self.assertEqual(check["state"], "fault")

    def test_all_done_finishes_immediately(self):
        engine = self.engine(FakePi([done(), done(), done(), done()]))
        engine.start()
        self.assertTrue(wait_status(engine, "finished"))
        snap = engine.snapshot()
        self.assertEqual(snap["result"], {"result": "completed", "failed": 0, "retried": 0})
        self.assertEqual(self.states(engine), ["done_skipped"] * 4)
        record = self.history.get(self.records()[0]["id"])
        self.assertEqual(record["counts"]["executed"], 0)
        self.assertTrue(any("本次全部跳过" in e["text"] for e in record["events"]))

    def test_only_a_run_after_a_previous_one_is_a_rerun(self):
        engine = self.engine(FakePi([done()] * 8))
        engine.start()
        self.assertTrue(wait_status(engine, "finished"))
        self.assertFalse(engine.snapshot()["rerun"])
        engine.start()
        self.assertTrue(wait_status(engine, "finished"))
        self.assertTrue(engine.snapshot()["rerun"])

    def test_invalid_list_is_rejected(self):
        self.tasks.write_text("# 清单\n- [x 少了括号\n", encoding="utf-8")
        engine = self.engine(FakePi([]))
        res = engine.start()
        self.assertFalse(res["ok"])
        self.assertIn("格式有误", res["message"])
        self.assertEqual(engine.snapshot()["status"], "idle")

    def test_empty_selection_is_rejected(self):
        self.tasks.write_text("# 清单\n\n## 甲\n- [ ] 不执行\n", encoding="utf-8")
        res = self.engine(FakePi([])).start()
        self.assertFalse(res["ok"])
        self.assertIn("没有勾选", res["message"])


class TestExecute(EngineCase):
    def test_confirm_then_execute_completes_run(self):
        pi = FakePi([done(), done(), todo(), done()], [exec_ok()])
        engine = self.engine(pi)
        engine.start()
        wait_status(engine, "ready")

        self.assertTrue(engine.execute()["ok"])
        self.assertTrue(wait_status(engine, "confirming"))
        snap = engine.snapshot()
        self.assertEqual(snap["current"]["confirm"], {"summary": "卸载 1 个东西"})
        self.assertTrue(any(line["kind"] == "ask" for line in snap["current"]["log"]))

        self.assertTrue(engine.confirm(True)["ok"])
        self.assertTrue(wait_status(engine, "finished"))
        self.assertEqual(self.states(engine), ["done_skipped", "done_skipped", "executed", "done_skipped"])
        self.assertEqual(pi.execute_calls[0][0], "任务三")
        self.assertEqual(pi.execute_calls[0][1], [{"text": "卸载：东西", "tag": "需要管理员"}])
        record = self.history.get(self.records()[0]["id"])
        self.assertEqual(record["result"], "completed")
        self.assertEqual(record["summary"], "任务清单 4 项 · 完成 4 · 跳过 0")
        self.assertEqual([t["state"] for t in record["tasks"]], ["done_skipped", "done_skipped", "executed", "done_skipped"])
        self.assertEqual([c["state"] for c in record["categories"]], ["done", "done"])

    def test_reject_marks_skipped_and_run_is_rejected(self):
        pi = FakePi([done(), done(), todo(), done()])
        engine = self.engine(pi)
        engine.start()
        wait_status(engine, "ready")
        engine.execute()
        wait_status(engine, "confirming")
        engine.confirm(False)
        self.assertTrue(wait_status(engine, "finished"))
        self.assertEqual(self.states(engine), ["done_skipped", "done_skipped", "skipped", "done_skipped"])
        self.assertEqual(pi.execute_calls, [])
        record = self.history.get(self.records()[0]["id"])
        self.assertEqual(record["result"], "rejected")
        self.assertEqual([c["state"] for c in record["categories"]], ["skipped", "done"])

    def test_skip_from_ready(self):
        engine = self.engine(FakePi([todo(), done(), done(), done()]))
        engine.start()
        wait_status(engine, "ready")
        self.assertTrue(engine.skip()["ok"])
        self.assertTrue(wait_status(engine, "finished"))
        self.assertEqual(self.states(engine), ["skipped", "done_skipped", "done_skipped", "done_skipped"])
        self.assertEqual(self.records()[0]["result"], "rejected")

    def test_read_only_plan_needs_no_confirm(self):
        pi = FakePi([todo(writes=False), done(), done(), done()], [exec_ok()])
        engine = self.engine(pi)
        engine.start()
        wait_status(engine, "ready")
        engine.execute()
        self.assertTrue(wait_status(engine, "finished"))
        self.assertEqual(pi.executes, [])

    def test_unparsed_verdict_always_asks(self):
        engine = self.engine(FakePi([todo(parsed=False), done(), done(), done()], [exec_ok()]))
        engine.start()
        wait_status(engine, "ready")
        engine.execute()
        self.assertTrue(wait_status(engine, "confirming"))

    def test_actions_in_wrong_state_are_refused(self):
        engine = self.engine(FakePi([todo(), done(), done(), done()], [exec_ok()]))
        engine.start()
        wait_status(engine, "ready")
        self.assertFalse(engine.confirm(True)["ok"])
        self.assertFalse(engine.retry()["ok"])
        self.assertFalse(engine.resume()["ok"])
        self.assertFalse(engine.pause()["ok"])
        self.assertEqual(engine.snapshot()["status"], "ready")


class TestFailure(EngineCase):
    def _to_failed(self, executes):
        pi = FakePi([todo(), done(), done(), done()], executes)
        engine = self.engine(pi)
        engine.start()
        wait_status(engine, "ready")
        engine.execute()
        wait_status(engine, "confirming")
        engine.confirm(True)
        self.assertTrue(wait_status(engine, "failed"))
        return pi, engine

    def test_failure_shows_reason_and_keeps_timeline(self):
        _, engine = self._to_failed([exec_failed()])
        snap = engine.snapshot()
        self.assertEqual(snap["current"]["state"], "failed")
        self.assertEqual(snap["current"]["failure"], "拒绝访问，需要管理员权限")
        self.assertEqual(snap["current"]["status_text"][:3], "未通过")
        self.assertEqual(snap["counts"]["failed"], 1)
        self.assertEqual(self.records(), [])

    def test_retry_reruns_without_second_confirm(self):
        pi, engine = self._to_failed([exec_failed(), exec_ok("这次成功了")])
        self.assertTrue(engine.retry()["ok"])
        self.assertTrue(wait_status(engine, "finished"))
        self.assertEqual(len(pi.execute_calls), 2)
        self.assertEqual(self.states(engine)[0], "executed")
        record = self.history.get(self.records()[0]["id"])
        self.assertEqual(record["result"], "completed")
        self.assertEqual(record["failed_count"], 0)
        self.assertEqual(record["retried_count"], 1)
        self.assertEqual(engine.snapshot()["counts"]["failed"], 0)
        self.assertEqual(engine.snapshot()["counts"]["retried"], 1)
        self.assertIn("重试后完成 1", record["summary"])
        self.assertNotIn("未通过", record["summary"])

    def test_skip_after_failure(self):
        _, engine = self._to_failed([exec_failed()])
        self.assertTrue(engine.skip()["ok"])
        self.assertTrue(wait_status(engine, "finished"))
        self.assertEqual(self.states(engine), ["skipped", "done_skipped", "done_skipped", "done_skipped"])
        record = self.history.get(self.records()[0]["id"])
        self.assertEqual(record["result"], "rejected")
        self.assertEqual(record["failed_count"], 1)
        self.assertTrue(record["tasks"][0]["failed"])


class TestPauseAndStop(EngineCase):
    def test_pause_during_check_then_resume(self):
        pi = FakePi([todo(), done(), done(), done()], [exec_ok()])
        pi.gate = threading.Event()
        engine = self.engine(pi)
        engine.start()
        self.assertTrue(pi.entered.wait(5))
        self.assertTrue(engine.pause()["ok"])
        self.assertTrue(wait_status(engine, "paused"))
        self.assertEqual(pi.cancelled, 1)
        self.assertEqual(len(pi.check_calls), 1)
        pi.gate = None
        self.assertTrue(engine.resume()["ok"])
        self.assertTrue(wait_status(engine, "ready"))
        self.assertEqual(len(pi.check_calls), 2)  # 重新检查这一项
        self.assertEqual(engine.snapshot()["current"]["key"], "c0t0")

    def test_pause_during_execute_then_skip(self):
        pi = FakePi([todo(), done(), done(), done()], [exec_ok(), exec_ok()])
        engine = self.engine(pi)
        engine.start()
        wait_status(engine, "ready")
        engine.execute()
        wait_status(engine, "confirming")
        pi.gate = threading.Event()
        engine.confirm(True)
        self.assertTrue(pi.entered.wait(5))
        engine.pause()
        self.assertTrue(wait_status(engine, "paused"))
        pi.gate = None
        engine.skip()
        self.assertTrue(wait_status(engine, "finished"))
        self.assertEqual(self.states(engine)[0], "skipped")

    def test_stop_writes_stopped_record(self):
        pi = FakePi([todo(), done(), done(), done()])
        pi.gate = threading.Event()
        engine = self.engine(pi)
        engine.start()
        self.assertTrue(pi.entered.wait(5))
        self.assertTrue(engine.stop()["ok"])
        self.assertTrue(wait_status(engine, "stopped"))
        record = self.history.get(self.records()[0]["id"])
        self.assertEqual(record["result"], "stopped")
        self.assertEqual(record["status"], "stopped")
        self.assertIn("已终止", record["summary"])

    def test_restart_cancels_previous_run(self):
        pi = FakePi([done()] * 8)
        gate = threading.Event()
        pi.gate = gate
        engine = self.engine(pi)
        engine.start()
        self.assertTrue(pi.entered.wait(5))
        pi.gate = None
        gate.set()  # 放行第一次调用（它随后会发现自己已被取消）
        self.assertTrue(engine.start()["ok"])
        self.assertTrue(wait_status(engine, "finished"))
        results = sorted(item["result"] for item in self.records())
        self.assertEqual(results, ["completed", "stopped"])


class TestContinuous(EngineCase):
    def test_auto_executes_and_auto_confirms_until_finished(self):
        # 任务一、任务二已完成；任务三未完成（要写系统）→ 自动确认并执行；任务四已完成
        pi = FakePi([done(), done(), todo(), done()], [exec_ok()])
        engine = self.engine(pi)
        self.assertFalse(engine.snapshot()["continuous"])
        self.assertTrue(engine.set_continuous(True)["ok"])
        self.assertTrue(engine.snapshot()["continuous"])
        engine.start()
        self.assertTrue(wait_status(engine, "finished"))
        self.assertEqual(len(pi.execute_calls), 1)
        self.assertEqual(pi.execute_calls[0][0], "任务三")
        record = self.history.get(self.records()[0]["id"])
        self.assertEqual(record["result"], "completed")
        self.assertTrue(any("已确认（连续执行）" in e["text"] for e in record["events"]))
        self.assertFalse(any(e["kind"] == "ask" for e in record["events"]))

    def test_stops_at_failure_and_waits_for_retry_or_skip(self):
        pi = FakePi([todo(), done(), done(), done()], [exec_failed()])
        engine = self.engine(pi)
        engine.set_continuous(True)
        engine.start()
        self.assertTrue(wait_status(engine, "failed"))
        snap = engine.snapshot()
        self.assertEqual(snap["status"], "failed")
        self.assertEqual(snap["current"]["failure"], "拒绝访问，需要管理员权限")
        self.assertEqual(len(pi.execute_calls), 1)
        self.assertTrue(engine.skip()["ok"])
        self.assertTrue(wait_status(engine, "finished"))
        self.assertEqual(self.states(engine), ["skipped", "done_skipped", "done_skipped", "done_skipped"])

    def test_turning_on_while_ready_proceeds_automatically(self):
        pi = FakePi([todo(writes=False), done(), done(), done()], [exec_ok()])
        engine = self.engine(pi)
        engine.start()
        self.assertTrue(wait_status(engine, "ready"))
        self.assertEqual(pi.execute_calls, [])
        self.assertTrue(engine.set_continuous(True)["ok"])
        self.assertTrue(wait_status(engine, "finished"))
        self.assertEqual(len(pi.execute_calls), 1)
        self.assertEqual(self.states(engine)[0], "executed")

    def test_turning_on_while_confirming_auto_allows(self):
        pi = FakePi([todo(), done(), done(), done()], [exec_ok()])
        engine = self.engine(pi)
        engine.start()
        wait_status(engine, "ready")
        engine.execute()
        self.assertTrue(wait_status(engine, "confirming"))
        self.assertTrue(engine.set_continuous(True)["ok"])
        self.assertTrue(wait_status(engine, "finished"))
        self.assertEqual(len(pi.execute_calls), 1)

    def test_pause_blocks_auto_confirm_until_resumed(self):
        pi = FakePi([todo(), done(), done(), done()], [exec_ok()])
        engine = self.engine(pi)
        engine.start()
        wait_status(engine, "ready")
        engine.execute()
        self.assertTrue(wait_status(engine, "confirming"))
        self.assertTrue(engine.pause()["ok"])
        self.assertTrue(wait_status(engine, "paused"))
        engine.set_continuous(True)
        time.sleep(0.3)
        self.assertEqual(engine.snapshot()["status"], "paused")  # 暂停中不自动确认
        self.assertEqual(pi.execute_calls, [])
        self.assertTrue(engine.resume()["ok"])
        self.assertTrue(wait_status(engine, "finished"))
        self.assertEqual(len(pi.execute_calls), 1)

    def test_switch_is_not_persisted_between_engines(self):
        engine = self.engine(FakePi([]))
        self.assertTrue(engine.set_continuous(True)["ok"])
        self.assertTrue(engine.snapshot()["continuous"])
        # 不跨重启保留：每次启动默认关闭，也不写任何选项文件
        self.assertFalse(self.engine(FakePi([])).snapshot()["continuous"])
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["winprep-agent-tasks.md"])

    def test_idle_toggle_is_allowed(self):
        engine = self.engine(FakePi([]))
        self.assertFalse(engine.snapshot()["continuous"])
        self.assertTrue(engine.set_continuous(True)["ok"])
        self.assertTrue(engine.snapshot()["continuous"])


if __name__ == "__main__":
    unittest.main()
