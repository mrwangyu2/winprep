import tempfile
import threading
import unittest
from pathlib import Path

from winprep.basic_config import BasicConfig


class TestBasicConfig(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bc = BasicConfig(Path(self.tmp.name), cache_seconds=0)
        # 替换为可控的假探针 / 假执行器，避免触碰真实系统
        self.state = {step["id"]: {"ok": False} for step in self.bc.steps}
        for step in self.bc.steps:
            sid = step["id"]
            step["probe_fn"] = lambda sid=sid: (self.state[sid]["ok"], "ok" if self.state[sid]["ok"] else "未满足")
            step["apply_fn"] = lambda sid=sid: self._fake_apply(sid)

    def _fake_apply(self, sid):
        self.state[sid]["ok"] = True
        return True, f"applied {sid}"

    def tearDown(self):
        self.tmp.cleanup()

    def test_summary_shape_and_stats(self):
        self.state["ai.node"]["ok"] = True
        self.state["ai.python"]["ok"] = True
        summary = self.bc.probe_all()
        self.assertEqual([m["id"] for m in summary["modules"]], ["network", "ai"])
        self.assertEqual(summary["modules"][0]["total"], 3)
        self.assertEqual(summary["modules"][1]["total"], 4)
        self.assertEqual(summary["modules"][1]["ready"], 2)
        self.assertEqual(summary["stats"], {"ready": 2, "total": 7})
        self.assertEqual(len(summary["last_run"]), 2)
        self.assertTrue((Path(self.tmp.name) / "state.json").exists())

    def test_run_step(self):
        res = self.bc.run_step("net.boostnet")
        self.assertTrue(res["ok"])
        self.assertIn("applied net.boostnet", res["message"])
        self.assertEqual(res["summary"]["modules"][0]["ready"], 1)

    def test_run_unknown_step(self):
        res = self.bc.run_step("does.not.exist")
        self.assertFalse(res["ok"])
        self.assertIn("未知步骤", res["message"])

    def test_fix_all_skips_ready_and_applies_rest(self):
        self.state["ai.node"]["ok"] = True
        self.state["ai.python"]["ok"] = True
        res = self.bc.fix_all()
        self.assertTrue(res["ok"])
        skipped = [r["id"] for r in res["results"] if r["skipped"]]
        applied = [r["id"] for r in res["results"] if not r["skipped"]]
        self.assertEqual(skipped, ["ai.node", "ai.python"])
        self.assertEqual(len(applied), 5)
        self.assertEqual(res["summary"]["stats"], {"ready": 7, "total": 7})

    def test_summary_not_blocked_while_step_runs(self):
        # 安装器可能跑几分钟；只读摘要不能被它占着的锁挡住
        started = threading.Event()
        release = threading.Event()

        def slow_apply():
            started.set()
            release.wait(5)
            self.state["net.boostnet"]["ok"] = True
            return True, "applied slowly"

        self.bc.step_by_id("net.boostnet")["apply_fn"] = slow_apply
        worker = threading.Thread(target=self.bc.run_step, args=("net.boostnet",), daemon=True)
        worker.start()
        self.assertTrue(started.wait(5))
        try:
            done = threading.Event()
            result = {}

            def read():
                result["summary"] = self.bc.summary(force=True)
                done.set()

            threading.Thread(target=read, daemon=True).start()
            self.assertTrue(done.wait(2), "只读摘要被安装中的步骤阻塞")
        finally:
            release.set()
            worker.join(5)
        self.assertEqual(result["summary"]["modules"][0]["ready"], 0)

    def test_network_steps_match_flip_design(self):
        network = [s for s in self.bc.steps if s["module"] == "network"]
        self.assertEqual([s["name"] for s in network], ["安装 BoostNet 客户端", "安装 Ninja Desktop", "验证翻墙连通性"])
        self.assertEqual([s["id"] for s in network], ["net.boostnet", "net.ninja", "net.conn"])
        self.assertTrue((Path(self.tmp.name) / "software_packages" / "README.txt").exists())


if __name__ == "__main__":
    unittest.main()
