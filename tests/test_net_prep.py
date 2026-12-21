import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from winprep import net_prep
from winprep.net_prep import NetPrep


class FakeInstaller:
    def __init__(self, results=None):
        self.results = list(results or [])
        self.calls = []

    def install(self, display_name, patterns, probe_fn):
        self.calls.append(display_name)
        return self.results.pop(0) if self.results else (True, f"已安装 {display_name}")


class FakeConnectivity:
    def __init__(self, results=None):
        self.results = list(results or [(True, "HTTP 204 · 80 ms")])
        self.probes = 0

    def probe(self):
        self.probes += 1
        return self.results.pop(0) if len(self.results) > 1 else self.results[0]


def wait_idle(prep, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline and prep.state(refresh=False)["busy"]:
        time.sleep(0.02)
    return prep.state()


class NetPrepCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def prep(self, installer=None, connectivity=None):
        return NetPrep(
            self.root,
            installer=installer or FakeInstaller(),
            connectivity=connectivity or FakeConnectivity(),
            admin=lambda: True,
        )

    @staticmethod
    def clients(boost=False, ninja=False):
        return mock.patch.object(net_prep, "probe_boostnet", return_value=(boost, "BoostNet" if boost else "未检测到 BoostNet 客户端")), mock.patch.object(
            net_prep, "probe_ninja", return_value=(ninja, "Ninja" if ninja else "未检测到 Ninja Desktop")
        )


class TestState(NetPrepCase):
    def test_provisional_before_first_probe(self):
        prep = self.prep(connectivity=FakeConnectivity())
        state = prep.state(refresh=False)
        self.assertFalse(state["checked"])
        self.assertEqual(prep.connectivity.probes, 0)
        self.assertEqual(len(state["rows"]), 3)

    def test_connected(self):
        prep = self.prep()
        with mock.patch.object(net_prep, "probe_boostnet", return_value=(True, "BoostNet")), mock.patch.object(
            net_prep, "probe_ninja", return_value=(False, "未检测到")
        ):
            state = prep.state()
        self.assertTrue(state["ok"])
        self.assertEqual(state["label"], "海外站点可以访问")
        self.assertTrue(state["clients"]["boostnet"]["ok"])
        self.assertTrue(state["admin"])

    def test_not_connected(self):
        prep = self.prep(connectivity=FakeConnectivity([(False, "无法访问 google.com/generate_204：超时")]))
        with mock.patch.object(net_prep, "probe_boostnet", return_value=(False, "未检测到")), mock.patch.object(
            net_prep, "probe_ninja", return_value=(False, "未检测到")
        ):
            state = prep.state()
        self.assertFalse(state["ok"])
        self.assertIn("连不上", state["label"])


class TestRun(NetPrepCase):
    def test_installs_missing_client_then_verifies(self):
        installer = FakeInstaller([(True, "已运行安装包 BoostNet_Setup.exe")])
        prep = self.prep(installer=installer)
        with mock.patch.object(net_prep, "probe_boostnet", return_value=(False, "未检测到")), mock.patch.object(
            net_prep, "probe_ninja", return_value=(False, "未检测到")
        ):
            started = prep.run()
            self.assertTrue(started["ok"] and started["started"])
            state = wait_idle(prep)
        self.assertEqual(installer.calls, ["BoostNet 客户端"])
        self.assertTrue(state["result"]["ok"])
        self.assertTrue(state["ok"])

    def test_skips_install_when_a_client_exists(self):
        installer = FakeInstaller()
        prep = self.prep(installer=installer)
        with mock.patch.object(net_prep, "probe_boostnet", return_value=(False, "未检测到")), mock.patch.object(
            net_prep, "probe_ninja", return_value=(True, "已找到 Ninja Desktop")
        ):
            prep.run()
            state = wait_idle(prep)
        self.assertEqual(installer.calls, [])
        self.assertTrue(state["result"]["ok"])

    def test_tries_ninja_when_boostnet_installer_missing(self):
        installer = FakeInstaller([(False, "未找到 BoostNet 客户端安装包"), (True, "已运行安装包 NinjaDesktop.msi")])
        prep = self.prep(installer=installer)
        with mock.patch.object(net_prep, "probe_boostnet", return_value=(False, "未检测到")), mock.patch.object(
            net_prep, "probe_ninja", return_value=(False, "未检测到")
        ):
            prep.run()
            state = wait_idle(prep)
        self.assertEqual(installer.calls, ["BoostNet 客户端", "Ninja Desktop"])
        self.assertTrue(state["result"]["ok"])

    def test_missing_installers_report_source(self):
        message = "未找到 BoostNet 客户端安装包：请从 i1616 软件包合集（翻墙）下载安装包"
        prep = self.prep(installer=FakeInstaller([(False, message), (False, message)]))
        with mock.patch.object(net_prep, "probe_boostnet", return_value=(False, "未检测到")), mock.patch.object(
            net_prep, "probe_ninja", return_value=(False, "未检测到")
        ):
            prep.run()
            state = wait_idle(prep)
        self.assertFalse(state["result"]["ok"])
        self.assertIn("i1616", state["result"]["message"])

    def test_connectivity_failure_guides_user(self):
        prep = self.prep(connectivity=FakeConnectivity([(False, "超时")]))
        with mock.patch.object(net_prep, "probe_boostnet", return_value=(True, "BoostNet")), mock.patch.object(
            net_prep, "probe_ninja", return_value=(False, "未检测到")
        ):
            prep.run()
            state = wait_idle(prep)
        self.assertFalse(state["result"]["ok"])
        self.assertIn("开启代理", state["result"]["message"])

    def test_second_run_while_busy_is_refused(self):
        release = threading.Event()
        connectivity = FakeConnectivity()
        original = connectivity.probe

        def slow_probe():
            release.wait(5)
            return original()

        connectivity.probe = slow_probe
        prep = self.prep(connectivity=connectivity)
        with mock.patch.object(net_prep, "probe_boostnet", return_value=(True, "BoostNet")), mock.patch.object(
            net_prep, "probe_ninja", return_value=(False, "未检测到")
        ):
            prep.run()
            again = prep.run()
            self.assertFalse(again["ok"])
            self.assertFalse(again["started"])
            release.set()
            wait_idle(prep)


if __name__ == "__main__":
    unittest.main()
