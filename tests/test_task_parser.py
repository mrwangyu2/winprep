import unittest

from winprep.task_parser import classify_line, parse_markdown, selected_categories


class TestClassifyLine(unittest.TestCase):
    def test_kinds(self):
        cases = [
            ("", "blank"),
            ("   ", "blank"),
            ("# 标题", "title"),
            ("## 类别", "h2"),
            ("> 引用", "quote"),
            ("- [x] 任务", "task"),
            ("  - [ ] 任务", "task"),
            ("- [?] 错误", "bad_checkbox"),
            ("  - 子项", "sub"),
            ("- 普通条目", "bullet"),
            ("随便一行", "text"),
        ]
        for line, kind in cases:
            self.assertEqual(classify_line(line)[0], kind, line)

    def test_task_payload(self):
        kind, data = classify_line("  - [X] 卸载（27 项）  ")
        self.assertEqual(kind, "task")
        self.assertTrue(data["checked"])
        self.assertEqual(data["name"], "卸载（27 项）")

    def test_titles_are_trimmed(self):
        self.assertEqual(classify_line("#  标题 ")[1]["text"], "标题")
        self.assertEqual(classify_line("##  类别 ")[1]["text"], "类别")


class TestParseMarkdown(unittest.TestCase):
    def test_policy_and_sub_items(self):
        md = (
            "# 标题\n\n> 目标\n\n## 清理\n- [x] 任务一\n  - 方式：A\n  - 验收：B\n- [ ] 任务二\n\n"
            "## 确认策略\n- 每次写入前确认\n- 删除前列清单\n"
        )
        parsed = parse_markdown(md)
        self.assertTrue(parsed["ok"], parsed["errors"])
        self.assertEqual(parsed["title"], "标题")
        self.assertEqual(parsed["notes"], "目标")
        self.assertEqual(parsed["confirm_policy"], ["每次写入前确认", "删除前列清单"])
        cat = parsed["categories"][0]
        self.assertEqual([t["name"] for t in cat["tasks"]], ["任务一", "任务二"])
        self.assertEqual(cat["tasks"][0]["sub"], ["方式：A", "验收：B"])
        self.assertEqual(parsed["stats"], {"categories": 1, "selected": 1, "excluded": 1, "total": 2})
        self.assertEqual([c["title"] for c in selected_categories(parsed)], ["清理"])

    def test_warnings(self):
        md = "## 清理\n- 普通列表项\n- [x] 任务\n  - 子项\n游离文本\n  - [x] 缩进任务\n"
        parsed = parse_markdown(md)
        self.assertTrue(parsed["ok"], parsed["errors"])
        joined = "\n".join(parsed["warnings"])
        self.assertIn("第 2 行：类别下的普通列表项", joined)
        self.assertIn("第 5 行：未识别的行", joined)
        self.assertEqual([t["name"] for t in parsed["categories"][0]["tasks"]], ["任务", "缩进任务"])

    def test_orphan_sub_and_top_level_bullet(self):
        parsed = parse_markdown("- 顶层列表项\n## 清理\n  - 孤儿子项\n- [x] 任务\n")
        self.assertTrue(parsed["ok"], parsed["errors"])
        joined = "\n".join(parsed["warnings"])
        self.assertIn("第 1 行：列表项不在任何类别下", joined)
        self.assertIn("第 3 行：子项前没有对应任务", joined)
        self.assertEqual(parsed["categories"][0]["tasks"][0]["sub"], [])

    def test_task_in_policy_is_error(self):
        parsed = parse_markdown("## 清理\n- [x] 任务\n## 确认策略\n- [x] 策略任务\n")
        self.assertFalse(parsed["ok"])
        self.assertEqual(parsed["errors"], ["第 4 行：确认策略下应写普通条目，而不是复选框任务"])
        self.assertEqual(parsed["stats"]["selected"], 1)

    def test_category_resets_policy_and_task(self):
        parsed = parse_markdown("## 确认策略\n- 规则\n## 清理\n  - 孤儿子项\n- [x] 任务\n")
        self.assertTrue(parsed["ok"], parsed["errors"])
        self.assertEqual(parsed["confirm_policy"], ["规则"])
        self.assertIn("第 4 行：子项前没有对应任务", "\n".join(parsed["warnings"]))

    def test_title_defaults_and_crlf(self):
        parsed = parse_markdown("## 清理\r\n- [x] 任务\r\n")
        self.assertEqual(parsed["title"], "AI 任务清单")
        self.assertEqual(parsed["stats"]["selected"], 1)


if __name__ == "__main__":
    unittest.main()
