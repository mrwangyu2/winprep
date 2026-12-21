import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from winprep.history import HISTORY_LIMIT, HistoryStore
from winprep.run_record import build_record, format_duration, render_markdown
from winprep.run_state import RunState
from winprep.task_parser import parse_markdown
from winprep.task_plan import build_plan

DOC = """## 甲
- [x] 任务一
  - 验收：一
- [x] 任务二
  - 验收：二

## 乙
- [x] 任务三
  - 验收：三
"""

OLD_RECORD = {
    "id": "20261215140209000000",
    "started_at": "2026-12-15 14:02:09",
    "finished_at": "2026-12-15 14:06:35",
    "duration_ms": 266000,
    "goal": "旧版的一句话目标",
    "status": "done",
    "result": "completed",
    "counts": {"categories": 3, "tasks": 28},
    "categories": [{"title": "卸载清理", "count_checked": 8, "count_total": 8, "state": "done", "meta": "已完成"}],
    "events": [{"time": "14:02:09", "kind": "plan", "text": "解析目标"}],
}


def _record(started=datetime(2026, 12, 16, 16, 20, 33), states=("done_skipped", "executed", "skipped"), failed=(False, True, True), stopped=False):
    """构造一条时间固定的记录：三个任务分别落到给定状态。"""
    state = RunState(started.strftime("%Y%m%d%H%M%S%f"), build_plan(parse_markdown(DOC)), started)
    for key, task_state, has_failed in zip(state.order, states, failed):
        if task_state == "pending":
            continue
        state.begin_task(key)
        state.add_line("tool", f"处理 {state.by_key[key].name}")
        if has_failed:
            state.tasks[key]["failed_once"] = True
        state.mark_terminal(key, task_state, "细节")
    if stopped:
        state.status, state.result = "stopped", "stopped"
    else:
        state.status = "finished"
        state.result = "rejected" if "skipped" in states else "completed"
    return build_record(state, started + timedelta(minutes=4, seconds=10))


class TestRunRecord(unittest.TestCase):
    def test_format_duration(self):
        self.assertEqual(format_duration(250000), "4 分 10 秒")
        self.assertEqual(format_duration(48000), "0 分 48 秒")
        self.assertEqual(format_duration(0), "0 分 0 秒")
        self.assertEqual(format_duration(-5), "0 分 0 秒")
        self.assertEqual(format_duration(None), "0 分 0 秒")

    def test_build_record_rejected(self):
        record = _record()
        self.assertEqual(record["id"], "20261216162033000000")
        self.assertEqual(record["started_at"], "2026-12-16 16:20:33")
        self.assertEqual(record["finished_at"], "2026-12-16 16:24:43")
        self.assertEqual(record["duration_ms"], 250000)
        self.assertEqual(record["status"], "done")
        self.assertEqual(record["result"], "rejected")
        # 任务二未通过后重试成功（算完成，不算未通过）；任务三未通过后被跳过（算未通过）
        self.assertEqual(record["summary"], "任务清单 3 项 · 完成 2 · 跳过 1 · 未通过 1 · 重试后完成 1")
        self.assertEqual(record["goal"], record["summary"])
        self.assertEqual(record["failed_count"], 1)
        self.assertEqual(record["retried_count"], 1)
        self.assertEqual([t["state"] for t in record["tasks"]], ["done_skipped", "executed", "skipped"])
        self.assertEqual([t["failed"] for t in record["tasks"]], [False, True, True])
        self.assertEqual([c["state"] for c in record["categories"]], ["done", "skipped"])
        self.assertEqual(record["categories"][0]["meta"], "完成 2 · 跳过 0 · 重试后完成 1")
        self.assertEqual(record["categories"][1]["meta"], "完成 0 · 跳过 1 · 未通过 1")
        self.assertEqual(record["counts"]["tasks"], 3)
        self.assertEqual(record["counts"]["categories"], 2)
        self.assertEqual(len(record["events"]), 7)  # 每个任务两行（读取任务 + 处理），外加一行「已跳过」

    def test_build_record_completed(self):
        record = _record(states=("executed", "executed", "done_skipped"), failed=(False, False, False))
        self.assertEqual(record["result"], "completed")
        self.assertEqual(record["summary"], "任务清单 3 项 · 完成 3 · 跳过 0")
        self.assertEqual(record["failed_count"], 0)
        self.assertEqual([c["state"] for c in record["categories"]], ["done", "done"])

    def test_build_record_stopped(self):
        record = _record(states=("executed", "pending", "pending"), failed=(False, False, False), stopped=True)
        self.assertEqual(record["status"], "stopped")
        self.assertEqual(record["result"], "stopped")
        self.assertIn("已终止", record["summary"])
        self.assertEqual([c["state"] for c in record["categories"]], ["pending", "pending"])

    def test_render_markdown_roundtrip(self):
        record = _record()
        text = render_markdown(record)
        self.assertIn("# pi Agent 运行记录 · 2026-12-16 16:20:33", text)
        self.assertIn("| 结果 | 含驳回 · 含未通过 1 项 |", text)
        self.assertIn("### 甲（完成 2 · 跳过 0 · 重试后完成 1）", text)
        self.assertIn("### 乙（完成 0 · 跳过 1 · 未通过 1）", text)
        self.assertIn("- 本次已完成：任务二（细节）", text)
        self.assertIn("**PLAN** 读取任务：任务一", text)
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
        self.assertEqual(
            self.store.list(),
            {"items": [], "total": 0, "counts": {"all": 0, "completed": 0, "rejected": 0, "stopped": 0}, "limit": HISTORY_LIMIT},
        )
        self.assertIsNone(self.store.get("20261216162033000000"))
        self.assertIsNone(self.store.export("20261216162033000000"))
        self.assertFalse(self.store.delete("20261216162033000000"))
        self.assertEqual(self.store.clear(), 0)

    def test_save_list_and_get(self):
        older = _record(datetime(2026, 12, 15, 14, 2, 9), states=("executed", "executed", "executed"), failed=(False, False, False))
        newer = _record()
        self.assertTrue(self.store.save(older))
        self.assertTrue(self.store.save(newer))

        listing = self.store.list()
        self.assertEqual(listing["total"], 2)
        self.assertEqual([i["id"] for i in listing["items"]], [newer["id"], older["id"]])  # 倒序
        self.assertEqual(listing["counts"], {"all": 2, "completed": 1, "rejected": 1, "stopped": 0})
        first = listing["items"][0]
        self.assertEqual(first["summary"], "任务清单 3 项 · 完成 2 · 跳过 1 · 未通过 1 · 重试后完成 1")
        self.assertEqual(first["failed_count"], 1)
        self.assertEqual(first["event_count"], 7)
        self.assertEqual(first["categories"], [{"title": "甲", "state": "done"}, {"title": "乙", "state": "skipped"}])
        self.assertNotIn("events", first)

        self.assertEqual(self.store.get(newer["id"]), newer)
        self.assertEqual(self.store.get(older["id"])["result"], "completed")

    def test_old_records_still_parse(self):
        self.assertTrue(self.store.save(OLD_RECORD))
        item = self.store.list()["items"][0]
        self.assertEqual(item["summary"], "旧版的一句话目标")
        self.assertEqual(item["failed_count"], 0)
        self.assertEqual(self.store.get(OLD_RECORD["id"]), OLD_RECORD)

    def test_export(self):
        record = _record()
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
        second = _record()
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
            store.save(_record(base + timedelta(days=i)))
        listing = store.list()
        self.assertEqual(listing["total"], 3)
        self.assertEqual(
            [i["started_at"] for i in listing["items"]],
            ["2026-12-14 09:00:00", "2026-12-13 09:00:00", "2026-12-12 09:00:00"],
        )
        self.assertEqual(len(list((self.root / "logs").glob("agent-*.md"))), 3)

    def test_unparsable_files_are_skipped(self):
        logs = self.root / "logs"
        logs.mkdir(parents=True)
        (logs / "agent-20260101000000000000.md").write_text("# 旧格式记录\n\n没有记录数据块\n", encoding="utf-8")
        (logs / "agent-20260102000000000000.md").write_text("## 记录数据\n\n```json\n{not json}\n```\n", encoding="utf-8")
        self.store.save(_record())
        self.assertEqual(self.store.list()["total"], 1)
        self.assertEqual(self.store.clear(), 3)

    def test_parse_picks_last_valid_block(self):
        good = json.dumps(_record(), ensure_ascii=False)
        text = "```json\n{broken\n```\n\n```json\n" + good + "\n```\n"
        self.assertEqual(HistoryStore.parse(text)["id"], "20261216162033000000")
        self.assertIsNone(HistoryStore.parse("```json\n{\"id\": \"x\"}\n```"))  # 缺字段
        self.assertIsNone(HistoryStore.parse("没有代码块"))


if __name__ == "__main__":
    unittest.main()
