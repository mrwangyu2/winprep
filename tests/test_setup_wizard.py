import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from winprep import setup_wizard
from winprep.model_config import ModelConfig
from winprep.setup_wizard import SetupWizard

OK_TEST = {"ok": True, "message": "连接测试通过 · 模型 deepseek-flash · 延迟 120 ms", "latency_ms": 120, "endpoint": "https://api.ai.sohuno.com/v1/chat/completions"}
FAIL_TEST = {"ok": False, "message": "无法连接模型接口：超时", "latency_ms": None, "endpoint": "https://api.ai.sohuno.com/v1/chat/completions"}


class FakeNode:
    def __init__(self, ok=True, apply_ok=True):
        self.ok = ok
        self.apply_ok = apply_ok
        self.applied = 0
        self.probes = 0

    def probe(self):
        self.probes += 1
        return self.ok, "node v24.18.1" if self.ok else "未找到 node 命令"

    def apply(self):
        self.applied += 1
        if self.apply_ok:
            self.ok = True
            return True, "winget 安装 OpenJS.NodeJS.LTS 完成"
        return False, "未找到 winget，无法自动安装"


class FakeHosts:
    def __init__(self, ok=True, apply_ok=True):
        self.ok = ok
        self.apply_ok = apply_ok
        self.applied = 0

    def probe(self):
        return self.ok, "hosts 已绑定：ai.sohuno.com=10.32.73.66" if self.ok else "hosts 缺少绑定：ai.sohuno.com → 10.32.73.66"

    def apply(self):
        self.applied += 1
        if self.apply_ok:
            self.ok = True
            return True, "已写入 hosts（备份：hosts.winprep.bak）"
        return False, "写入 hosts 失败：需要管理员权限，请以管理员身份运行 WinPrep 后重试（hosts 文件未被修改）"


class FakeAgentDir:
    def __init__(self):
        self.written = []

    def write(self, base_url, api_name):
        self.written.append((base_url, api_name))
        return {}


class FakePi:
    def __init__(self, available=True, verify_ok=True):
        self.available_ok = available
        self.verify_ok = verify_ok
        self.agent_dir = FakeAgentDir()
        self.verified = 0

    def available(self):
        return {
            "ok": self.available_ok,
            "version": "1.7.0" if self.available_ok else "",
            "path": "C:/npm/pi.cmd" if self.available_ok else "",
            "node": "C:/node.exe",
            "error": "" if self.available_ok else "未找到 pi",
        }

    def verify(self, on_line=None):
        self.verified += 1
        if on_line:
            on_line("ok", "pi Agent 回答：你好！")
        if self.verify_ok:
            return {"ok": True, "reply": "你好！我是 pi Agent。", "error": ""}
        return {"ok": False, "reply": "", "error": "模型返回错误：401"}


def wait_idle(wizard, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline and wizard.state(refresh=False)["busy"]:
        time.sleep(0.02)
    return wizard.state()


class WizardCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.model_config = ModelConfig(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def wizard(self, *, node=None, hosts=None, pi=None, npm=None):
        return SetupWizard(
            self.root,
            node=node or FakeNode(),
            hosts=hosts or FakeHosts(),
            model_config=self.model_config,
            pi=pi or FakePi(),
            npm=npm or (lambda: (0, "added 1 package", "")),
            admin=lambda: False,
        )

    def step(self, state, step_id):
        return next(s for s in state["steps"] if s["id"] == step_id)


class TestState(WizardCase):
    def test_provisional_before_first_probe(self):
        wizard = self.wizard()
        node = wizard.node
        state = wizard.state(refresh=False)
        self.assertFalse(state["checked"])
        self.assertEqual([s["state"] for s in state["steps"]], ["current", "pending", "pending"])
        self.assertEqual(state["current"], "install_pi")
        self.assertEqual(node.probes, 0)  # 启动时不探测

    def test_nothing_satisfied(self):
        state = self.wizard(node=FakeNode(ok=False), hosts=FakeHosts(ok=False), pi=FakePi(available=False)).state()
        self.assertTrue(state["checked"])
        self.assertEqual([s["state"] for s in state["steps"]], ["current", "pending", "pending"])
        self.assertEqual(state["ready"], 0)
        self.assertFalse(state["all_done"])
        self.assertIn("未找到 node", self.step(state, "install_pi")["detail"])

    def test_all_satisfied(self):
        self.model_config.mark_tested(OK_TEST["endpoint"])
        (self.root / "setup_state.json").write_text(
            json.dumps({"verify": {"ok": True, "reply": "你好", "at": "2026-12-21 10:00:00"}}), encoding="utf-8"
        )
        state = self.wizard().state()
        self.assertEqual([s["state"] for s in state["steps"]], ["done", "done", "done"])
        self.assertTrue(state["all_done"])
        self.assertIsNone(state["current"])
        self.assertEqual(state["ready"], 3)
        self.assertEqual(self.step(state, "verify")["reply"], "你好")
        self.assertEqual(self.step(state, "model")["default"]["state"], "ok")
        self.assertFalse(self.step(state, "model")["fallback"]["open"])

    def test_model_step_shows_hosts_and_untested_default(self):
        state = self.wizard(hosts=FakeHosts(ok=False)).state()
        model = self.step(state, "model")
        self.assertFalse(model["hosts"]["ok"])
        self.assertEqual(model["default"]["state"], "wait")
        self.assertEqual(model["default"]["base_url"], "https://api.ai.sohuno.com")
        self.assertFalse(model["fallback"]["open"])
        self.assertEqual(model["fallback"]["base_url"], "https://api.deepseek.com")

    def test_refresh_false_uses_cached_probes(self):
        wizard = self.wizard()
        wizard.state()
        before = wizard.node.probes
        wizard.state(refresh=False)
        wizard.state(refresh=False)
        self.assertEqual(wizard.node.probes, before)


class TestInstallStep(WizardCase):
    def test_installs_pi_when_missing(self):
        calls = []
        pi = FakePi(available=False)

        def npm():
            calls.append(1)
            pi.available_ok = True  # 装完就能找到
            return 0, "added 1 package", ""

        wizard = self.wizard(pi=pi, npm=npm)
        started = wizard.run("install_pi")
        self.assertTrue(started["ok"] and started["started"])
        state = wait_idle(wizard)
        self.assertEqual(calls, [1])
        self.assertEqual(self.step(state, "install_pi")["state"], "done")
        self.assertIn("1.7.0", self.step(state, "install_pi")["result"]["message"])

    def test_skips_npm_when_pi_present(self):
        calls = []
        wizard = self.wizard(npm=lambda: (calls.append(1), (0, "", ""))[1])
        wizard.run("install_pi")
        state = wait_idle(wizard)
        self.assertEqual(calls, [])
        self.assertTrue(self.step(state, "install_pi")["ok"])

    def test_installs_node_first(self):
        node = FakeNode(ok=False)
        pi = FakePi(available=False)
        wizard = self.wizard(node=node, pi=pi, npm=lambda: (setattr(pi, "available_ok", True), (0, "", ""))[1])
        wizard.run("install_pi")
        state = wait_idle(wizard)
        self.assertEqual(node.applied, 1)
        self.assertEqual(self.step(state, "install_pi")["state"], "done")

    def test_pi_not_found_after_npm_points_to_restart(self):
        wizard = self.wizard(pi=FakePi(available=False), npm=lambda: (0, "added 1 package", ""))
        wizard.run("install_pi")
        state = wait_idle(wizard)
        result = self.step(state, "install_pi")["result"]
        self.assertFalse(result["ok"])
        self.assertIn("PATH 未刷新", result["message"])

    def test_missing_node_and_winget_points_to_nodejs_org(self):
        wizard = self.wizard(node=FakeNode(ok=False, apply_ok=False))
        wizard.run("install_pi")
        state = wait_idle(wizard)
        result = self.step(state, "install_pi")["result"]
        self.assertFalse(result["ok"])
        self.assertIn("nodejs.org", result["message"])
        self.assertEqual(self.step(state, "install_pi")["state"], "fault")

    def test_npm_failure_is_reported(self):
        wizard = self.wizard(pi=FakePi(available=False), npm=lambda: (1, "", "npm ERR! network\nnpm ERR! code EAI_AGAIN"))
        wizard.run("install_pi")
        state = wait_idle(wizard)
        result = self.step(state, "install_pi")["result"]
        self.assertFalse(result["ok"])
        self.assertIn("EAI_AGAIN", result["message"])

    def test_second_run_while_busy_is_refused(self):
        release = threading.Event()

        def npm():
            release.wait(5)
            return 0, "", ""

        wizard = self.wizard(pi=FakePi(available=False), npm=npm)
        wizard.run("install_pi")
        again = wizard.run("verify")
        self.assertFalse(again["ok"])
        self.assertFalse(again["started"])
        release.set()
        wait_idle(wizard)

    def test_unknown_step(self):
        res = self.wizard().run("nope")
        self.assertFalse(res["ok"])


class TestModelStep(WizardCase):
    def test_default_model_ok_writes_pi_config(self):
        pi = FakePi()
        wizard = self.wizard(hosts=FakeHosts(ok=False), pi=pi)
        with mock.patch.object(setup_wizard, "test_connection", return_value=OK_TEST):
            wizard.run("model")
            state = wait_idle(wizard)
        model = self.step(state, "model")
        self.assertEqual(model["state"], "done")
        self.assertTrue(model["hosts"]["ok"])
        self.assertEqual(model["default"]["state"], "ok")
        self.assertTrue(self.model_config.test_status()["tested_ok"])
        self.assertEqual(pi.agent_dir.written, [("https://api.ai.sohuno.com/v1", "deepseek-flash")])

    def test_default_model_unreachable_opens_fallback(self):
        wizard = self.wizard()
        with mock.patch.object(setup_wizard, "test_connection", return_value=FAIL_TEST):
            wizard.run("model")
            state = wait_idle(wizard)
        model = self.step(state, "model")
        self.assertEqual(model["state"], "fault")
        self.assertEqual(model["default"]["state"], "fault")
        self.assertTrue(model["fallback"]["open"])
        self.assertFalse(self.model_config.test_status()["tested_ok"])

    def test_fallback_key_is_tested_then_saved(self):
        wizard = self.wizard()
        with mock.patch.object(setup_wizard, "test_connection", return_value={**OK_TEST, "endpoint": "https://api.deepseek.com/chat/completions"}) as test:
            wizard.run("model", {"base_url": "https://api.deepseek.com", "api_key": "sk-user", "api_name": "deepseek-flash"})
            state = wait_idle(wizard)
        test.assert_called_once_with("https://api.deepseek.com", "sk-user", "deepseek-flash", timeout=20.0)
        model = self.step(state, "model")
        self.assertEqual(model["state"], "done")
        self.assertTrue(model["default"]["is_fallback"])
        self.assertFalse(model["fallback"]["open"])
        self.assertEqual(self.model_config.load()["api_key"], "sk-user")
        self.assertEqual(self.model_config.pi_base_url(), "https://api.deepseek.com")

    def test_empty_fallback_key_is_rejected(self):
        wizard = self.wizard()
        with mock.patch.object(setup_wizard, "test_connection") as test:
            wizard.run("model", {"api_key": "  "})
            state = wait_idle(wizard)
        test.assert_not_called()
        self.assertFalse(self.step(state, "model")["result"]["ok"])
        self.assertIn("API Key", self.step(state, "model")["result"]["message"])

    def test_hosts_permission_failure_flags_admin(self):
        wizard = self.wizard(hosts=FakeHosts(ok=False, apply_ok=False))
        with mock.patch.object(setup_wizard, "test_connection") as test:
            wizard.run("model")
            state = wait_idle(wizard)
        test.assert_not_called()
        model = self.step(state, "model")
        self.assertEqual(model["state"], "fault")
        self.assertTrue(model["needs_admin"])
        self.assertTrue(model["hosts"]["needs_admin"])
        self.assertFalse(state["admin"])


class TestVerifyStep(WizardCase):
    def test_verify_stores_reply_and_persists(self):
        pi = FakePi()
        wizard = self.wizard(pi=pi)
        wizard.run("verify")
        state = wait_idle(wizard)
        verify = self.step(state, "verify")
        self.assertEqual(verify["state"], "done")
        self.assertEqual(verify["reply"], "你好！我是 pi Agent。")
        self.assertTrue(verify["verified_at"])
        stored = json.loads((self.root / "setup_state.json").read_text(encoding="utf-8"))
        self.assertTrue(stored["verify"]["ok"])
        # 重新打开后仍然记得
        again = self.wizard(pi=pi).state()
        self.assertEqual(self.step(again, "verify")["state"], "done")

    def test_verify_failure(self):
        wizard = self.wizard(pi=FakePi(verify_ok=False))
        wizard.run("verify")
        state = wait_idle(wizard)
        verify = self.step(state, "verify")
        self.assertEqual(verify["state"], "fault")
        self.assertIn("401", verify["result"]["message"])
        self.assertEqual(verify["reply"], "")


class TestSkip(WizardCase):
    def test_skip_and_unskip(self):
        wizard = self.wizard(node=FakeNode(ok=False), pi=FakePi(available=False))
        wizard.state()
        res = wizard.skip("install_pi")
        self.assertTrue(res["ok"])
        self.assertEqual(self.step(res["state"], "install_pi")["state"], "skipped")
        self.assertEqual(res["state"]["current"], "model")
        res = wizard.skip("install_pi", False)
        self.assertEqual(self.step(res["state"], "install_pi")["state"], "current")
        stored = json.loads((self.root / "setup_state.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["skipped"], [])

    def test_skip_unknown_step(self):
        self.assertFalse(self.wizard().skip("nope")["ok"])


if __name__ == "__main__":
    unittest.main()
