import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from winprep.basic import client_installer, connectivity, detection
from winprep.basic.client_installer import ClientInstaller
from winprep.basic.connectivity import ConnectivityChecker
from winprep.basic.constants import SOFTWARE_SOURCE_URL
from winprep.basic.packages import SoftwarePackages
from winprep.basic.settings import SettingsStore
from winprep.basic.steps import build_dev_env, build_steps
from winprep.basic.summary_builder import build_probe_summary, build_provisional_summary
from winprep.basic.summary_store import SummaryStore


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()


class TestSettingsStore(TempDirCase):
    def test_missing_file(self):
        self.assertEqual(SettingsStore(self.root).get("ai_api_key"), "")

    def test_reads_value(self):
        (self.root / "settings.json").write_text(
            json.dumps({"ai_api_key": " k ", "software_packages_dir": "D:/pkgs"}), encoding="utf-8"
        )
        store = SettingsStore(self.root)
        self.assertEqual(store.get("ai_api_key"), "k")
        self.assertEqual(store.get("software_packages_dir"), "D:/pkgs")
        self.assertEqual(store.get("unknown"), "")

    def test_invalid_json_is_ignored(self):
        (self.root / "settings.json").write_text("{not json", encoding="utf-8")
        self.assertEqual(SettingsStore(self.root).get("ai_api_key"), "")


class TestSoftwarePackages(TempDirCase):
    def _packages(self):
        return SoftwarePackages(self.root, SettingsStore(self.root))

    def test_default_dir_and_readme(self):
        packages = self._packages()
        self.assertEqual(packages.dir(), self.root / "software_packages")
        pkg_dir = packages.ensure_dir()
        readme = pkg_dir / "README.txt"
        self.assertTrue(readme.exists())
        self.assertIn(SOFTWARE_SOURCE_URL, readme.read_text(encoding="utf-8"))

    def test_override_dir(self):
        other = self.root / "custom"
        (self.root / "settings.json").write_text(
            json.dumps({"software_packages_dir": str(other)}), encoding="utf-8"
        )
        self.assertEqual(self._packages().dir(), other)

    def test_find_installer(self):
        packages = self._packages()
        pkg_dir = packages.ensure_dir()
        (pkg_dir / "BoostNet_Setup.EXE").write_bytes(b"")
        (pkg_dir / "NinjaDesktop.msi").write_bytes(b"")
        (pkg_dir / "notes.txt").write_text("x", encoding="utf-8")
        self.assertEqual(packages.find_installer(["*boostnet*.exe"]).name, "BoostNet_Setup.EXE")
        self.assertEqual(packages.find_installer(["*ninja*desktop*.msi"]).name, "NinjaDesktop.msi")
        self.assertIsNone(packages.find_installer(["*7zip*.exe"]))


class TestDetection(TempDirCase):
    def test_first_matching_strategy_wins(self):
        calls = []

        def miss(keywords, exe_names):
            calls.append(("miss", keywords, exe_names))
            return False, ""

        def hit(keywords, exe_names):
            calls.append(("hit", keywords, exe_names))
            return True, "已找到安装目录：C:/BoostNet"

        with mock.patch.object(detection, "STRATEGIES", (miss, hit, hit)):
            ok, detail = detection.find_installed_app(["BoostNet"], ["boostnet.exe"])
        self.assertTrue(ok)
        self.assertEqual(detail, "已找到安装目录：C:/BoostNet")
        self.assertEqual([c[0] for c in calls], ["miss", "hit"])
        self.assertEqual(calls[0][1], ["boostnet"])  # 关键词统一转小写
        self.assertEqual(calls[0][2], ["boostnet.exe"])

    def test_none_found(self):
        with mock.patch.object(detection, "STRATEGIES", (lambda k, e: (False, ""),)):
            self.assertEqual(detection.find_installed_app(["x"]), (False, ""))

    def test_from_program_dirs(self):
        (self.root / "BoostNet").mkdir()
        with mock.patch.dict(
            os.environ, {"ProgramFiles": str(self.root), "ProgramFiles(x86)": str(self.root), "LOCALAPPDATA": str(self.root)}
        ):
            ok, detail = detection.from_program_dirs(["boostnet"], [])
        self.assertTrue(ok)
        self.assertIn("BoostNet", detail)

    def test_from_commands(self):
        with mock.patch.object(detection, "which", return_value="C:/tools/jq.exe"):
            ok, detail = detection.from_commands([], ["jq"])
        self.assertTrue(ok)
        self.assertEqual(detail, "已找到命令：C:/tools/jq.exe")


class TestClientInstaller(TempDirCase):
    def setUp(self):
        super().setUp()
        self.packages = SoftwarePackages(self.root, SettingsStore(self.root))
        self.installer = ClientInstaller(self.packages)

    def test_already_installed_skips_installer(self):
        with mock.patch.object(client_installer, "run_cmd") as run:
            ok, msg = self.installer.install("BoostNet 客户端", ["*boostnet*.exe"], lambda: (True, "已安装：BoostNet"))
        self.assertTrue(ok)
        self.assertEqual(msg, "已安装：BoostNet")
        run.assert_not_called()

    def test_missing_installer_message(self):
        ok, msg = self.installer.install("BoostNet 客户端", ["*boostnet*.exe"], lambda: (False, ""))
        self.assertFalse(ok)
        self.assertIn(SOFTWARE_SOURCE_URL, msg)
        self.assertIn(str(self.packages.dir()), msg)

    def test_installs_exe_and_reprobes(self):
        pkg = self.packages.ensure_dir() / "BoostNet_Setup.exe"
        pkg.write_bytes(b"")
        results = iter([(False, ""), (True, "已安装：BoostNet")])
        with mock.patch.object(client_installer, "run_cmd", return_value=(0, "", "")) as run:
            ok, msg = self.installer.install("BoostNet 客户端", ["*boostnet*.exe"], lambda: next(results))
        self.assertTrue(ok)
        self.assertIn("BoostNet_Setup.exe", msg)
        run.assert_called_once_with([str(pkg), "/S"], timeout=900)

    def test_installs_msi(self):
        pkg = self.packages.ensure_dir() / "NinjaDesktop.msi"
        pkg.write_bytes(b"")
        results = iter([(False, ""), (True, "已安装：NinjaDesktop")])
        with mock.patch.object(client_installer, "run_cmd", return_value=(0, "", "")) as run:
            ok, _ = self.installer.install("Ninja Desktop", ["*ninja*.msi"], lambda: next(results))
        self.assertTrue(ok)
        run.assert_called_once_with(["msiexec", "/i", str(pkg), "/qn", "/norestart"], timeout=900)

    def test_reprobe_failure_reports_last_line(self):
        pkg = self.packages.ensure_dir() / "BoostNet_Setup.exe"
        pkg.write_bytes(b"")
        with mock.patch.object(client_installer, "run_cmd", return_value=(1, "", "first\nboom\n")):
            ok, msg = self.installer.install("BoostNet 客户端", ["*boostnet*.exe"], lambda: (False, ""))
        self.assertFalse(ok)
        self.assertIn("boom", msg)
        self.assertNotIn("first", msg)


class _Resp:
    def __init__(self, status):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class TestConnectivityChecker(unittest.TestCase):
    def test_probe_204(self):
        with mock.patch.object(connectivity.urllib.request, "urlopen", return_value=_Resp(204)):
            ok, detail = ConnectivityChecker().probe()
        self.assertTrue(ok)
        self.assertIn("HTTP 204", detail)

    def test_probe_other_status(self):
        with mock.patch.object(connectivity.urllib.request, "urlopen", return_value=_Resp(200)):
            ok, detail = ConnectivityChecker().probe()
        self.assertFalse(ok)
        self.assertIn("HTTP 200", detail)

    def test_probe_error(self):
        with mock.patch.object(connectivity.urllib.request, "urlopen", side_effect=OSError("no route")):
            ok, detail = ConnectivityChecker().probe()
        self.assertFalse(ok)
        self.assertIn("no route", detail)

    def test_apply_failure_guides_user(self):
        checker = ConnectivityChecker()
        with mock.patch.object(checker, "probe", return_value=(False, "超时")):
            ok, msg = checker.apply()
        self.assertFalse(ok)
        self.assertIn("BoostNet", msg)


MODULES = [{"id": "m", "title": "模块", "desc": "d"}]
STEPS = [
    {"id": "a", "module": "m", "no": "01", "name": "A", "desc": "da", "probe": "pa"},
    {"id": "b", "module": "m", "no": "02", "name": "B", "desc": "db", "probe": "pb"},
]


class TestSummaryBuilder(unittest.TestCase):
    def test_probe_summary_partial(self):
        summary = build_probe_summary(MODULES, STEPS, lambda step: (step["id"] == "a", "detail-" + step["id"]))
        mod = summary["modules"][0]
        self.assertEqual((mod["ready"], mod["total"]), (1, 2))
        self.assertEqual([s["ok"] for s in mod["steps"]], [True, False])
        self.assertEqual(mod["steps"][1]["detail"], "detail-b")
        self.assertEqual(summary["stats"], {"ready": 1, "total": 2})
        self.assertIn("1 / 2 已就绪", summary["last_run"][0]["text"])

    def test_probe_summary_all_ready(self):
        summary = build_probe_summary(MODULES, STEPS, lambda step: (True, "ok"))
        self.assertEqual(summary["stats"], {"ready": 2, "total": 2})
        self.assertIn("全部 2 项已就绪", summary["last_run"][0]["text"])

    def test_provisional(self):
        summary = build_provisional_summary(MODULES, STEPS)
        self.assertEqual(summary["stats"], {"ready": 0, "total": 2})
        self.assertEqual(summary["checked_at"], "--:--:--")
        self.assertEqual(summary["last_run"], [])
        self.assertTrue(all(s["detail"] == "尚未检查" for s in summary["modules"][0]["steps"]))


class TestSummaryStore(TempDirCase):
    def test_roundtrip_preserves_other_keys(self):
        path = self.root / "state.json"
        path.write_text(json.dumps({"other": 1}), encoding="utf-8")
        store = SummaryStore(self.root)
        summary = {
            "checked_at": "10:00:00",
            "stats": {"ready": 1, "total": 2},
            "modules": [{"id": "m", "title": "模块", "ready": 1, "total": 2}],
        }
        store.save(summary)
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["other"], 1)
        self.assertEqual(data["last_basic_summary_full"]["modules"][0]["ready"], 1)
        self.assertEqual(store.read(), summary)

    def test_read_missing(self):
        self.assertIsNone(SummaryStore(self.root).read())

    def test_read_invalid(self):
        (self.root / "state.json").write_text("not json", encoding="utf-8")
        self.assertIsNone(SummaryStore(self.root).read())


class TestStepWiring(TempDirCase):
    def test_build_steps_binds_step_objects(self):
        client = mock.Mock()
        conn = mock.Mock()
        dev = build_dev_env(mock.Mock(), SettingsStore(self.root))
        steps = build_steps(client, conn, dev)
        self.assertEqual(
            [s["id"] for s in steps],
            ["net.boostnet", "net.ninja", "net.conn", "ai.node", "ai.python", "ai.cli", "ai.env", "ai.hosts"],
        )
        self.assertIs(steps[2]["probe_fn"], conn.probe)
        self.assertIs(steps[2]["apply_fn"], conn.apply)
        # 绑定方法每次取属性都会新建对象，按「同一实例的同一函数」比较
        self.assertEqual(steps[3]["probe_fn"], dev.node.probe)
        self.assertEqual(steps[4]["apply_fn"], dev.python.apply)
        self.assertEqual(steps[5]["apply_fn"], dev.cli.apply)
        self.assertEqual(steps[6]["apply_fn"], dev.ai_env.apply)
        self.assertEqual(steps[7]["apply_fn"], dev.hosts.apply)


if __name__ == "__main__":
    unittest.main()
