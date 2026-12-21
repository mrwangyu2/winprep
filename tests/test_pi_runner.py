"""PiRunner.check 的结论采信规则：pi 说「已完成」必须给出证据。

正则兜底只在「未完成」方向采信——否则「已完成」会绕过 parse_verdict 的证据要求，
任务在没有任何证据的情况下被标成「已完成 · 跳过」。
"""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from winprep.pi.prompts import CHECK_SYSTEM
from winprep.pi.runner import PiRunner


def out(final_text, ok=True):
    return {
        "ok": ok,
        "final_text": final_text,
        "error": "" if ok else "pi 异常退出",
        "aborted": False,
        "killed_reason": None,
        "returncode": 0,
    }


class CheckVerdictCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runner = PiRunner(Path(self.tmp.name))
        self.task = SimpleNamespace(
            category="甲类",
            name="任务一",
            sub=(),
            check_text="东西一不存在",
            current_hint="",
            rows=({"text": "卸载：东西一", "tag": "需要管理员"},),
        )
        self.lines = []

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, text, ok=True):
        self.runner._run = lambda *args, **kwargs: out(text, ok)
        return self.runner.check(self.task, [], on_line=lambda kind, line: self.lines.append((kind, line)))

    def test_done_with_evidence_is_accepted(self):
        res = self.check('```json\n{"verdict":"done","summary":"已经卸载","evidence":["包不存在"]}\n```')
        self.assertTrue(res["ok"])
        self.assertTrue(res["parsed"])
        self.assertEqual(res["verdict"]["verdict"], "done")
        self.assertEqual(res["verdict"]["evidence"], ["包不存在"])

    def test_done_without_evidence_is_not_accepted(self):
        res = self.check('```json\n{"verdict":"done","summary":"已经卸载","evidence":[]}\n```')
        self.assertFalse(res["parsed"])
        self.assertEqual(res["verdict"]["verdict"], "not_done")
        self.assertTrue(res["verdict"]["writes"])  # 必须由用户确认
        self.assertIn("没有给出证据", res["verdict"]["summary"])

    def test_done_from_plain_text_is_not_accepted(self):
        res = self.check('检查完毕，verdict: "done"，任务已经完成。')
        self.assertFalse(res["parsed"])
        self.assertEqual(res["verdict"]["verdict"], "not_done")
        self.assertIn("没有给出证据", res["verdict"]["summary"])

    def test_not_done_from_plain_text_is_accepted(self):
        res = self.check('检查完毕，verdict: "not_done"，东西还在。')
        self.assertTrue(res["parsed"])
        self.assertEqual(res["verdict"]["verdict"], "not_done")
        self.assertTrue(res["verdict"]["writes"])
        self.assertEqual(res["verdict"]["plan"], list(self.task.rows))  # 没有计划时用清单里的静态行

    def test_unparseable_reply_is_not_done(self):
        res = self.check("我看了一下，好像没问题。")
        self.assertFalse(res["parsed"])
        self.assertEqual(res["verdict"]["verdict"], "not_done")
        self.assertTrue(res["verdict"]["writes"])

    def test_failed_run_is_not_done(self):
        res = self.check("", ok=False)
        self.assertFalse(res["ok"])
        self.assertFalse(res["parsed"])
        self.assertEqual(res["verdict"]["verdict"], "not_done")
        self.assertEqual(res["error"], "pi 异常退出")


class CheckScopeRule(unittest.TestCase):
    def test_prompt_says_staged_packages_do_not_count_as_present(self):
        self.assertIn("-AllUsers", CHECK_SYSTEM)
        self.assertIn("Staged", CHECK_SYSTEM)
        self.assertIn("以当前用户", CHECK_SYSTEM)
        self.assertIn("不要全盘递归搜索", CHECK_SYSTEM)
        self.assertIn("confirm_summary", CHECK_SYSTEM)
        self.assertNotIn("__ENCODING__", CHECK_SYSTEM)
        self.assertIn("WSL_UTF8", CHECK_SYSTEM)

    def test_prompts_ask_for_upgrade_check_when_software_exists(self):
        self.assertIn("最新稳定版", CHECK_SYSTEM)
        self.assertIn("升级：", CHECK_SYSTEM)
        self.assertIn("winget show", CHECK_SYSTEM)
        self.assertIn("不要执行升级", CHECK_SYSTEM)
        # 执行阶段：已存在但不是最新版时升级并复检版本号
        from winprep.pi.prompts import EXECUTE_SYSTEM, check_prompt
        from types import SimpleNamespace

        self.assertIn("升级到最新稳定版并复检版本号", EXECUTE_SYSTEM)
        task = SimpleNamespace(category="类", name="装软件", sub=(), check_text="验收", current_hint="")
        self.assertIn("是否需要升级到最新稳定版", check_prompt(task, []))

    def test_default_list_scopes_acceptance_to_current_user(self):
        text = (Path(__file__).resolve().parents[1] / "winprep" / "default_tasks.md").read_text(encoding="utf-8")
        self.assertIn("验收：当前用户下 Get-AppxPackage 不再返回上述包名", text)
        self.assertNotIn("验收：Get-AppxPackage 不再返回上述包名", text)


if __name__ == "__main__":
    unittest.main()
