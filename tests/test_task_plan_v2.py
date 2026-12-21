import tempfile
import unittest
from pathlib import Path

from winprep.ai_tasks import DEFAULT_TASKS_MD
from winprep.task_parser import parse_markdown
from winprep.task_plan import PlanError, build_plan, load_plan, split_sub, tag_for

DOC = """# 清单

## 甲类
- [x] 卸载东西一
  - 卸载：东西一（App.One）
  - 说明：这是预装应用
  - 现状：还在
  - 方式：用 Remove-AppxPackage
  - 验收：Get-AppxPackage 查不到 App.One
- [x] 只读核对
  - 核对：清单是否一致
- [ ] 不执行的任务
  - 验收：不会用到

## 乙类
- [x] 没有子项的任务
"""


class TestHelpers(unittest.TestCase):
    def test_split_sub(self):
        parts = split_sub(["  - 卸载：东西一", "验收：不存在", "现状：还在", "方式：命令行", "说明：备注"])
        self.assertEqual(parts["check"], ["不存在"])
        self.assertEqual(parts["hint"], ["还在"])
        self.assertEqual(parts["method"], ["命令行"])
        self.assertEqual(parts["actions"], ["卸载：东西一", "说明：备注"])

    def test_tag_for(self):
        self.assertEqual(tag_for("核对：清单是否一致"), "只读")
        self.assertEqual(tag_for("说明：这是预装应用"), "只读")
        self.assertEqual(tag_for("卸载：东西一"), "需要管理员")
        self.assertEqual(tag_for("安装：Foo（从 GitHub Releases 下载）"), "需要联网")
        self.assertEqual(tag_for("改注册表"), "需要管理员")


class TestBuildPlan(unittest.TestCase):
    def setUp(self):
        self.plan = build_plan(parse_markdown(DOC))

    def test_only_checked_tasks_in_document_order(self):
        self.assertEqual([t.name for t in self.plan.tasks], ["卸载东西一", "只读核对", "没有子项的任务"])
        self.assertEqual([t.index for t in self.plan.tasks], [1, 2, 3])
        self.assertEqual([t.key for t in self.plan.tasks], ["c0t0", "c0t1", "c1t0"])
        self.assertEqual([c["title"] for c in self.plan.categories], ["甲类", "乙类"])
        self.assertEqual([c["total"] for c in self.plan.categories], [2, 1])
        self.assertEqual(self.plan.counts, {"categories": 2, "tasks": 3, "excluded": 1, "total": 4})

    def test_acceptance_becomes_check_text(self):
        task = self.plan.tasks[0]
        self.assertEqual(task.check_text, "Get-AppxPackage 查不到 App.One")
        self.assertEqual(task.current_hint, "还在")
        self.assertEqual(task.method, "用 Remove-AppxPackage")
        self.assertIn("卸载：东西一（App.One）", task.sub)

    def test_check_text_falls_back_to_name(self):
        self.assertEqual(self.plan.tasks[2].check_text, "「没有子项的任务」是否已经完成")

    def test_rows_and_writes(self):
        first = self.plan.tasks[0]
        self.assertEqual([r["tag"] for r in first.rows], ["需要管理员", "只读"])
        self.assertTrue(first.writes)
        second = self.plan.tasks[1]
        self.assertEqual(second.rows[0]["tag"], "只读")
        self.assertFalse(second.writes)

    def test_rows_are_capped(self):
        sub = [f"卸载：东西{i}" for i in range(9)]
        plan = build_plan(parse_markdown("## 甲\n- [x] 任务\n" + "".join(f"  - {s}\n" for s in sub)))
        rows = plan.tasks[0].rows
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[-1], {"text": "还有 4 项", "tag": "只读"})

    def test_long_row_is_truncated(self):
        long_text = "卸载：" + "长" * 200
        plan = build_plan(parse_markdown(f"## 甲\n- [x] 任务\n  - {long_text}\n"))
        self.assertLessEqual(len(plan.tasks[0].rows[0]["text"]), 80)
        self.assertTrue(plan.tasks[0].rows[0]["text"].endswith("…"))

    def test_policy_and_notes(self):
        parsed = parse_markdown("> 基线说明\n\n## 确认策略\n- 写入前确认\n\n## 甲\n- [x] 任务\n")
        plan = build_plan(parsed)
        self.assertEqual(plan.policy, ["写入前确认"])
        self.assertIn("基线说明", plan.notes)


class TestDefaultList(unittest.TestCase):
    def test_default_tasks(self):
        plan = build_plan(parse_markdown(DEFAULT_TASKS_MD))
        self.assertEqual(plan.counts["tasks"], 35)
        self.assertEqual(plan.counts["excluded"], 3)
        self.assertEqual([c["total"] for c in plan.categories], [8, 16, 11])
        self.assertEqual(len({t.key for t in plan.tasks}), 35)
        self.assertTrue(all(t.check_text for t in plan.tasks))
        self.assertTrue(plan.policy)


class TestLoadPlan(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "tasks.md"

    def tearDown(self):
        self.tmp.cleanup()

    def test_load(self):
        self.path.write_text(DOC, encoding="utf-8")
        self.assertEqual(len(load_plan(self.path).tasks), 3)

    def test_invalid_markdown_raises(self):
        self.path.write_text("# 清单\n- [x 少了右括号\n", encoding="utf-8")
        with self.assertRaises(PlanError) as ctx:
            load_plan(self.path)
        self.assertTrue(ctx.exception.errors)


if __name__ == "__main__":
    unittest.main()
