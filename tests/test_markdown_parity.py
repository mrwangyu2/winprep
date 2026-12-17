"""前端 Markdown 解析器与后端解析器的一致性校验（需要 node；缺少时跳过）。"""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from winprep.ai_tasks import DEFAULT_TASKS_MD, parse_markdown

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
SCRIPT = ROOT / "tests" / "markdown_parity.mjs"
MODULE = ROOT / "web" / "js" / "markdown-parse.js"

MALFORMED = """# 标题
- [x] 孤立任务

## 清理
- [?] 错误写法
- [x] 正常任务
  - 子项一
  - 子项二
- [ ]
- [x]
- [ ] 排除的任务

## 确认策略
- 每次写入前确认
- [x] 策略里的任务
"""


def _expected(content: str) -> dict:
    parsed = parse_markdown(content)
    return {
        "errors": parsed["errors"],
        "stats": {
            "categories": parsed["stats"]["categories"],
            "selected": parsed["stats"]["selected"],
            "excluded": parsed["stats"]["excluded"],
        },
        "categories": [
            {
                "title": c["title"],
                "tasks": [{"checked": t["checked"], "name": t["name"], "sub": t["sub"]} for t in c["tasks"]],
            }
            for c in parsed["categories"]
        ],
    }


@unittest.skipUnless(NODE, "需要 node 才能运行前端解析器")
class TestMarkdownParity(unittest.TestCase):
    def _assert_parity(self, content: str) -> None:
        with tempfile.TemporaryDirectory() as td:
            fixture = Path(td) / "fixture.md"
            expected_path = Path(td) / "expected.json"
            fixture.write_text(content, encoding="utf-8")
            expected_path.write_text(json.dumps(_expected(content), ensure_ascii=False), encoding="utf-8")
            proc = subprocess.run(
                [NODE, str(SCRIPT), str(MODULE), str(fixture), str(expected_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=30,
            )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "MATCH", proc.stdout)

    def test_default_tasks_parity(self):
        self._assert_parity(DEFAULT_TASKS_MD)

    def test_malformed_parity(self):
        expected = _expected(MALFORMED)
        self.assertEqual(len(expected["errors"]), 5)  # 两份解析器都要报出这 5 处错误
        self._assert_parity(MALFORMED)


if __name__ == "__main__":
    unittest.main()
