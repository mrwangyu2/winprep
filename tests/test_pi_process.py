import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from winprep.pi.process import PiProcess

SCRIPT = r"""
import json, sys, time
print(json.dumps({"type": "agent_start"}), flush=True)
print(json.dumps({"type": "message_end", "message": {"role": "assistant", "content": [{"type": "text", "text": "含 分隔符的一行"}]}}), flush=True)
print("warn on stderr", file=sys.stderr, flush=True)
__SLEEP__
"""


def make_process(tmp, sleep, **kwargs):
    return PiProcess(
        [sys.executable, "-u", "-c", SCRIPT.replace("__SLEEP__", sleep)],
        cwd=Path(tmp.name),
        env={"PATH": ""},
        **kwargs,
    )


class TestPiProcess(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_reads_lines_and_stderr(self):
        lines, errs = [], []
        proc = make_process(self.tmp, "", on_line=lines.append, on_stderr=errs.append)
        proc.start()
        self.assertEqual(proc.wait(timeout=30), 0)
        self.assertEqual(len(lines), 2)
        self.assertEqual(json.loads(lines[0])["type"], "agent_start")
        # 只按 LF 切分：JSON 字符串里的 U+2028 不会把一行切开
        self.assertEqual(json.loads(lines[1])["message"]["content"][0]["text"], "含 分隔符的一行")
        self.assertIn("warn on stderr", errs)
        self.assertIn("warn on stderr", proc.stderr_tail)
        self.assertIsNone(proc.killed_reason)

    def test_kill_stops_sleeping_process(self):
        seen = threading.Event()
        lines = []

        def on_line(line):
            lines.append(line)
            seen.set()

        proc = make_process(self.tmp, "time.sleep(60)", on_line=on_line)
        proc.start()
        self.assertTrue(seen.wait(15))
        started = time.monotonic()
        proc.kill("user")
        proc.wait(timeout=20)
        self.assertLess(time.monotonic() - started, 10)
        self.assertEqual(proc.killed_reason, "user")

    def test_hard_timeout(self):
        proc = make_process(self.tmp, "time.sleep(60)", hard_timeout=1.0, idle_timeout=0)
        proc.start()
        started = time.monotonic()
        proc.wait(timeout=30)
        self.assertLess(time.monotonic() - started, 15)
        self.assertEqual(proc.killed_reason, "timeout")

    def test_idle_timeout(self):
        proc = make_process(self.tmp, "time.sleep(60)", hard_timeout=0, idle_timeout=1.0)
        proc.start()
        started = time.monotonic()
        proc.wait(timeout=30)
        self.assertLess(time.monotonic() - started, 15)
        self.assertEqual(proc.killed_reason, "idle")

    def test_kill_reason_is_recorded_once(self):
        proc = make_process(self.tmp, "time.sleep(60)")
        proc.start()
        proc.kill("user")
        proc.kill("timeout")
        proc.wait(timeout=20)
        self.assertEqual(proc.killed_reason, "user")


if __name__ == "__main__":
    unittest.main()
