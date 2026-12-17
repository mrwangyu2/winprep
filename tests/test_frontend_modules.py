"""前端 ES 模块图的加载检查（需要 node；缺少时跳过）。

在 Node 里用最小的 window / document 桩加载 web/app.js：只验证模块图能完成链接
（语法正确、import / export 名称都能解析），不执行任何 DOM 逻辑。
"""

import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")

SCRIPT = """
globalThis.window = { addEventListener() {}, location: { search: "" } };
globalThis.document = { readyState: "loading", addEventListener() {} };
await import(process.argv[1]);
"""


@unittest.skipUnless(NODE, "需要 node 才能加载 ES 模块")
class TestFrontendModules(unittest.TestCase):
    def test_module_graph_links(self):
        entry = (ROOT / "web" / "app.js").as_uri()
        proc = subprocess.run(
            [NODE, "--input-type=module", "-e", SCRIPT, entry],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            cwd=ROOT,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main()
