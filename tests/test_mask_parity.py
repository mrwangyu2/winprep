"""API Key 掩码算法的前后端一致性校验（需要 node；缺少时跳过）。

后端 `winprep.model_config.mask_key` 与前端 `web/js/views/model.js` 的 `maskKey` 是同一套规则的
两份实现（界面输入框与预览行用前端的，接口返回用后端的），这里保证两者对同一批 Key 给出相同结果。
"""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from winprep.model_config import mask_key

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
MODULE = (ROOT / "web" / "js" / "views" / "model.js").as_uri()

KEYS = ["U7ncj4WxO9R7JbHO", "abc", "", "1234567", "123456", "12345", "ab", "密钥密钥密钥密钥", " spaced key "]

SCRIPT = """
globalThis.window = { addEventListener() {}, location: { search: "" } };
globalThis.document = { readyState: "loading", addEventListener() {} };
const { maskKey } = await import(process.argv[1]);
process.stdout.write(JSON.stringify(JSON.parse(process.argv[2]).map(maskKey)));
"""


@unittest.skipUnless(NODE, "需要 node 才能加载 ES 模块")
class TestMaskParity(unittest.TestCase):
    def test_frontend_and_backend_masks_match(self):
        proc = subprocess.run(
            [NODE, "--input-type=module", "-e", SCRIPT, MODULE, json.dumps(KEYS)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            cwd=ROOT,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout), [mask_key(k) for k in KEYS])


if __name__ == "__main__":
    unittest.main()
