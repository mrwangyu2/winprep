import json
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from winprep import ai_tasks
from winprep.agent import AgentRunner
from winprep.agent_log import RunLogWriter
from winprep.history import HISTORY_LIMIT, HistoryStore
from winprep.run_record import build_record, format_duration, render_markdown
from winprep.session import SessionState


def _session(started=datetime(2026, 12, 16, 16, 20, 33), status="done", goal="目标"):
    """构造一个时间固定的会话：三个类别分别为已完成 / 已驳回 / 执行中。"""
    session = SessionState.begin(goal, [], {"categories": 0, "tasks": 0})
    session.started_dt = started
    session.id = started.strftime("%Y%m%d%H%M%S%f")
    session.started_at = started.strftime("%H:%M:%S")
    session.status = status
    session.categories = [
        {"title": "卸载清理", "count_checked": 8, "count_total": 8, "state": "done", "lamp": "ok", "meta": "已完成", "tasks": []},
        {"title": "常用应用及配置", "count_checked": 9, "count_total": 10, "state": "skipped", "lamp": "skipped", "meta": "已驳回 · 已跳过", "tasks": []},
        {"title": "系统优化", "count_checked": 11, "count_total": 12, "state": "active", "lamp": "active", "meta": "执行中", "tasks": []},
    ]
    session.counts = {"categories": 3, "tasks": 28}
    session.events = [
        {"time": "16:20:33", "kind": "plan", "text": "解析目标"},
        {"time": "16:20:38", "kind": "ask", "text": "需要确认：卸载 27 个预装应用，是否允许？"},
    ]
    return session


def _record(started, goal="目标", status="done"):
    return build_record(_session(started, status=status, goal=goal), started + timedelta(minutes=4, seconds=10))


class TestRunRecord(unittest.TestCase):
    def test_format_duration(self):
        self.assertEqual(format_duration(250000), "4 分 10 秒")
        self.assertEqual(format_duration(48000), "0 分 48 秒")
        self.assertEqual(format_duration(0), "0 分 0 秒")
        self.assertEqual(format_duration(-5), "0 分 0 秒")
        self.assertEqual(format_duration(None), "0 分 0 秒")

    def test_build_record_completed(self):
        session = _session()
        session.categories[1]["state"] = "done"
        record = build_record(session, datetime(2026, 12, 16, 16, 24, 43))
        self.assertEqual(record["id"], "20261216162033000000")
        self.assertEqual(record["started_at"], "2026-12-16 16:20:33")
        self.assertEqual(record["finished_at"], "2026-12-16 16:24:43")
        self.assertEqual(record["duration_ms"], 250000)
        self.assertEqual(record["status"], "done")
        self.assertEqual(record["result"], "completed")
        self.assertEqual(record["counts"], {"categories": 3, "tasks": 28})
        self.assertEqual([c["state"] for c in record["categories"]], ["done", "done", "pending"])
        self.assertEqual(len(record["events"]), 2)
        # 记录是拷贝，不会随后续会话变化
        session.events.append({"time": "x", "kind": "ok", "text": "y"})
        self.assertEqual(len(record["events"]), 2)

    def test_build_record_rejected(self):
        record = build_record(_session(), datetime(2026, 12, 16, 16, 24, 43))
        self.assertEqual(record["status"], "done")
        self.assertEqual(record["result"], "rejected")
        self.assertEqual(record["categories"][1]["meta"], "已驳回 · 已跳过")

    def test_build_record_stopped(self):
        record = build_record(_session(status="waiting_confirm"), datetime(2026, 12, 16, 16, 21, 21))
        self.assertEqual(record["status"], "stopped")
        self.assertEqual(record["result"], "stopped")

    def test_render_markdown_roundtrip(self):
        record = build_record(_session(), datetime(2026, 12, 16, 16, 24, 43))
        text = render_markdown(record)
        self.assertIn("# pi Agent 运行记录 · 2026-12-16 16:20:33", text)
        self.assertIn("| 结果 | 含驳回 |", text)
        self.assertIn("- `16:20:38` **ASK** 需要确认：卸载 27 个预装应用，是否允许？", text)
        self.assertIn("- 常用应用及配置：已驳回 · 已跳过（9 项）", text)
        self.assertEqual(HistoryStore.parse(text), record)


class HistoryStoreCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = HistoryStore(self.root)

    def tearDown(self):
        self.tmp.cleanup()


class TestHistoryStore(HistoryStoreCase):
    def test_empty(self):
        self.assertEqual(self.store.list(), {"items": [], "total": 0, "counts": {"all": 0, "completed": 0, "rejected": 0, "stopped": 0}, "limit": HISTORY_LIMIT})
        self.assertIsNone(self.store.get("20261216162033000000"))
        self.assertIsNone(self.store.export("20261216162033000000"))
        self.assertFalse(self.store.delete("20261216162033000000"))
        self.assertEqual(self.store.clear(), 0)

    def test_save_list_and_get(self):
        older = _record(datetime(2026, 12, 15, 14, 2, 9), goal="旧的一次")
        newer = _record(datetime(2026, 12, 16, 16, 20, 33), goal="新的一次")
        self.assertTrue(self.store.save(older))
        self.assertTrue(self.store.save(newer))

        listing = self.store.list()
        self.assertEqual(listing["total"], 2)
        self.assertEqual([i["goal"] for i in listing["items"]], ["新的一次", "旧的一次"])  # 倒序
        self.assertEqual(listing["counts"], {"all": 2, "completed": 0, "rejected": 2, "stopped": 0})
        first = listing["items"][0]
        self.assertEqual(first["event_count"], 2)
        self.assertEqual(first["categories"], [{"title": "卸载清理", "state": "done"}, {"title": "常用应用及配置", "state": "skipped"}, {"title": "系统优化", "state": "pending"}])
        self.assertNotIn("events", first)

        record = self.store.get(newer["id"])
        self.assertEqual(record, newer)
        self.assertEqual(self.store.get(older["id"])["goal"], "旧的一次")

    def test_export(self):
        record = _record(datetime(2026, 12, 16, 16, 20, 33))
        self.store.save(record)
        exported = self.store.export(record["id"])
        self.assertEqual(exported["filename"], f"winprep-agent-{record['id']}.md")
        self.assertIn("## 记录数据", exported["content"])

    def test_invalid_ids_are_rejected(self):
        for bad in ("", None, "../x", "abc", "2026121616203300000", "202612161620330000000"):
            self.assertIsNone(self.store.get(bad))
            self.assertIsNone(self.store.export(bad))
            self.assertFalse(self.store.delete(bad))
        self.assertFalse(self.store.save({"id": "../evil"}))

    def test_delete_and_clear(self):
        first = _record(datetime(2026, 12, 15, 14, 2, 9))
        second = _record(datetime(2026, 12, 16, 16, 20, 33))
        self.store.save(first)
        self.store.save(second)
        self.assertTrue(self.store.delete(first["id"]))
        self.assertFalse(self.store.delete(first["id"]))
        self.assertEqual(self.store.list()["total"], 1)
        self.assertEqual(self.store.clear(), 1)
        self.assertEqual(self.store.list()["total"], 0)
        self.assertEqual(list((self.root / "logs").glob("agent-*.md")), [])

    def test_prunes_oldest_beyond_limit(self):
        store = HistoryStore(self.root, limit=3)
        base = datetime(2026, 12, 10, 9, 0, 0)
        for i in range(5):
            store.save(_record(base + timedelta(days=i), goal=f"第 {i} 次"))
        listing = store.list()
        self.assertEqual(listing["total"], 3)
        self.assertEqual([i["goal"] for i in listing["items"]], ["第 4 次", "第 3 次", "第 2 次"])
        self.assertEqual(len(list((self.root / "logs").glob("agent-*.md"))), 3)

    def test_unparsable_files_are_skipped(self):
        logs = self.root / "logs"
        logs.mkdir(parents=True)
        (logs / "agent-20260101000000000000.md").write_text("# 旧格式记录\n\n没有记录数据块\n", encoding="utf-8")
        (logs / "agent-20260102000000000000.md").write_text("## 记录数据\n\n```json\n{not json}\n```\n", encoding="utf-8")
        self.store.save(_record(datetime(2026, 12, 16, 16, 20, 33)))
        self.assertEqual(self.store.list()["total"], 1)
        self.assertEqual(self.store.clear(), 3)

    def test_parse_picks_last_valid_block(self):
        good = json.dumps(_record(datetime(2026, 12, 16, 16, 20, 33)), ensure_ascii=False)
        text = "```json\n{broken\n```\n\n```json\n" + good + "\n```\n"
        self.assertEqual(HistoryStore.parse(text)["id"], "20261216162033000000")
        self.assertIsNone(HistoryStore.parse("```json\n{\"id\": \"x\"}\n```"))  # 缺字段
        self.assertIsNone(HistoryStore.parse("没有代码块"))


class TestRunLogWriter(HistoryStoreCase):
    def test_writes_history_record(self):
        session = _session()
        session.status = "done"
        RunLogWriter(self.root).write(session)
        listing = self.store.list()
        self.assertEqual(listing["total"], 1)
        self.assertEqual(listing["items"][0]["id"], session.id)
        self.assertEqual(listing["items"][0]["result"], "rejected")


class TestAgentRunnerHistory(HistoryStoreCase):
    def setUp(self):
        super().setUp()
        (self.root / ai_tasks.TASKS_FILENAME).write_text(
            "# 清单\n\n## 清理\n- [x] 任务一\n", encoding="utf-8"
        )
        self.runner = AgentRunner(self.root)
        self.store = HistoryStore(self.root)

    @staticmethod
    def _wait(runner, status, timeout=5.0):
        deadline = time.time() + timeout
        while time.time() < deadline and runner.snapshot()["status"] != status:
            time.sleep(0.05)
        return runner.snapshot()["status"] == status

    def test_completed_run_is_recorded(self):
        self.runner.start("目标")
        self.assertTrue(self._wait(self.runner, "waiting_confirm"))
        self.assertEqual(self.store.list()["total"], 0)  # 进行中不进历史
        self.runner.confirm(True)
        self.assertTrue(self._wait(self.runner, "done"))

        listing = self.store.list()
        self.assertEqual(listing["total"], 1)
        self.assertEqual(listing["items"][0]["result"], "completed")
        record = self.store.get(listing["items"][0]["id"])
        self.assertEqual(record["status"], "done")
        self.assertEqual(record["goal"], "目标")
        self.assertEqual(record["categories"][0]["state"], "done")
        self.assertTrue(any(e["kind"] == "ask" for e in record["events"]))
        self.assertTrue(any(e["kind"] == "ok" for e in record["events"]))

    def test_cancelled_run_is_recorded_as_stopped(self):
        self.runner.start("第一次")
        self.assertTrue(self._wait(self.runner, "waiting_confirm"))
        self.runner.start("第二次")  # 取消第一次
        self.assertTrue(self._wait(self.runner, "waiting_confirm"))
        self.runner.confirm(True)
        self.assertTrue(self._wait(self.runner, "done"))

        items = self.store.list()["items"]
        self.assertEqual({i["goal"]: i["result"] for i in items}, {"第一次": "stopped", "第二次": "completed"})
        first = next(i for i in items if i["goal"] == "第一次")
        record = self.store.get(first["id"])
        self.assertEqual(record["status"], "stopped")
        self.assertEqual(record["categories"][0]["state"], "pending")
        self.assertTrue(any(e["kind"] == "ask" for e in record["events"]))


if __name__ == "__main__":
    unittest.main()
