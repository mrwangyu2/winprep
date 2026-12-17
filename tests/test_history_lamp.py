"""历史记录类别状态映射（categoryLamp）的回归测试（需要 node；缺少时跳过）。

categoryLamp 把记录里的 done / skipped / pending 映射成界面指示灯的 ok / skipped / pending。
列表和详情都走这一个函数，避免其中一处漏映射。
"""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
MODULE = (ROOT / "web" / "js" / "views" / "run-parts.js").as_uri()

SCRIPT = """
const { categoryLamp } = await import(process.argv[1]);
const states = ["done", "skipped", "pending", "active", "", undefined];
process.stdout.write(JSON.stringify(states.map(categoryLamp)));
"""


@unittest.skipUnless(NODE, "需要 node 才能加载 ES 模块")
class TestCategoryLamp(unittest.TestCase):
    def test_mapping(self):
        proc = subprocess.run(
            [NODE, "--input-type=module", "-e", SCRIPT, MODULE],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            cwd=ROOT,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout), ["ok", "skipped", "pending", "pending", "pending", "pending"])

    def test_history_view_uses_shared_mapping(self):
        text = (ROOT / "web" / "js" / "views" / "history.js").read_text(encoding="utf-8")
        self.assertEqual(text.count("categoryLamp(c.state)"), 2)  # 列表行与详情任务队列
        self.assertNotIn('data-state="\' + esc(c.state)', text)  # 不再把原始状态直接写进样式


if __name__ == "__main__":
    unittest.main()
