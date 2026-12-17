import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from winprep.basic import ai_env_step, cli_tools_step, node_step, python_step
from winprep.basic.ai_env_step import AiEnvStep
from winprep.basic.cli_tools_step import CliToolsStep
from winprep.basic.node_step import NodeStep
from winprep.basic.python_step import PythonStep
from winprep.basic.settings import SettingsStore


class FakeWinget:
    def __init__(self, result=(True, "winget ok")):
        self.result = result
        self.calls = []

    def install(self, package_id):
        self.calls.append(package_id)
        return self.result


class TestNodeStep(unittest.TestCase):
    def test_probe_missing(self):
        with mock.patch.object(node_step, "which", return_value=None):
            ok, detail = NodeStep(FakeWinget()).probe()
        self.assertFalse(ok)
        self.assertIn("未找到 node", detail)

    def test_probe_ok(self):
        with mock.patch.object(node_step, "which", return_value="C:/node.exe"), mock.patch.object(
            node_step, "run_cmd", return_value=(0, "v24.18.1", "")
        ):
            ok, detail = NodeStep(FakeWinget()).probe()
        self.assertTrue(ok)
        self.assertEqual(detail, "node v24.18.1")

    def test_apply_skips_winget_when_installed(self):
        winget = FakeWinget()
        with mock.patch.object(node_step, "which", return_value="C:/node.exe"), mock.patch.object(
            node_step, "run_cmd", return_value=(0, "v24.18.1", "")
        ):
            ok, _ = NodeStep(winget).apply()
        self.assertTrue(ok)
        self.assertEqual(winget.calls, [])

    def test_apply_uses_winget_when_missing(self):
        winget = FakeWinget()
        with mock.patch.object(node_step, "which", return_value=None):
            ok, msg = NodeStep(winget).apply()
        self.assertFalse(ok)  # 安装后复检仍未找到
        self.assertEqual(winget.calls, ["OpenJS.NodeJS.LTS"])
        self.assertIn("复检", msg)


class TestPythonStep(unittest.TestCase):
    def _probe(self, out, code=0):
        with mock.patch.object(python_step, "which", return_value="C:/python.exe"), mock.patch.object(
            python_step, "run_cmd", return_value=(code, out, "")
        ):
            return PythonStep(FakeWinget()).probe()

    def test_probe_ok(self):
        ok, detail = self._probe("Python 3.14.6")
        self.assertTrue(ok)
        self.assertEqual(detail, "Python 3.14.6")

    def test_probe_too_old(self):
        ok, detail = self._probe("Python 3.11.9")
        self.assertFalse(ok)
        self.assertIn("需要 3.12 及以上", detail)

    def test_probe_unparsable(self):
        ok, detail = self._probe("not python", code=1)
        self.assertFalse(ok)
        self.assertIn("无法读取 Python 版本", detail)

    def test_probe_missing(self):
        with mock.patch.object(python_step, "which", return_value=None):
            ok, detail = PythonStep(FakeWinget()).probe()
        self.assertFalse(ok)
        self.assertIn("未找到 python", detail)


class TestCliToolsStep(unittest.TestCase):
    def test_probe_all_present(self):
        with mock.patch.object(cli_tools_step, "which", side_effect=lambda n: f"C:/{n}.exe"), mock.patch.object(
            cli_tools_step, "run_cmd", return_value=(0, "v1", "")
        ):
            ok, detail = CliToolsStep(FakeWinget()).probe()
        self.assertTrue(ok)
        self.assertIn("git、gh、pnpm、uv", detail)

    def test_probe_reports_missing(self):
        with mock.patch.object(
            cli_tools_step, "which", side_effect=lambda n: None if n == "uv" else f"C:/{n}.exe"
        ), mock.patch.object(cli_tools_step, "run_cmd", return_value=(0, "v1", "")):
            ok, detail = CliToolsStep(FakeWinget()).probe()
        self.assertFalse(ok)
        self.assertIn("缺少：uv", detail)
        self.assertIn("已有：git、gh、pnpm", detail)

    def test_apply_installs_only_missing_winget_packages(self):
        winget = FakeWinget()
        present = {"git", "pnpm", "uv"}
        with mock.patch.object(
            cli_tools_step, "which", side_effect=lambda n: f"C:/{n}.exe" if n in present else None
        ), mock.patch.object(cli_tools_step, "run_cmd", return_value=(0, "", "")):
            ok, msg = CliToolsStep(winget).apply()
        self.assertFalse(ok)  # gh 仍缺
        self.assertEqual(winget.calls, ["GitHub.cli"])
        self.assertIn("gh：winget ok", msg)
        self.assertIn("pnpm 已存在", msg)
        self.assertIn("uv 已存在", msg)


class TestAiEnvStep(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.step = AiEnvStep(SettingsStore(Path(self.tmp.name)))

    def tearDown(self):
        self.tmp.cleanup()

    def test_probe_missing(self):
        with mock.patch.object(ai_env_step, "read_user_env", return_value=None):
            ok, detail = self.step.probe()
        self.assertFalse(ok)
        self.assertIn("未检测到 AI_API_KEY", detail)

    def test_probe_present_reports_length_only(self):
        with mock.patch.object(ai_env_step, "read_user_env", return_value="secret-key"):
            ok, detail = self.step.probe()
        self.assertTrue(ok)
        self.assertIn("长度 10", detail)
        self.assertNotIn("secret-key", detail)

    def test_apply_without_key(self):
        os.environ.pop("WINPREP_AI_API_KEY", None)
        ok, msg = self.step.apply()
        self.assertFalse(ok)
        self.assertIn("未提供 API 密钥", msg)

    def test_apply_writes_key_from_environment(self):
        with mock.patch.dict(os.environ, {"WINPREP_AI_API_KEY": " sk-test "}), mock.patch.object(
            ai_env_step, "write_user_env"
        ) as write, mock.patch.object(ai_env_step, "read_user_env", return_value="sk-test"):
            ok, _ = self.step.apply()
        self.assertTrue(ok)
        write.assert_called_once_with("AI_API_KEY", "sk-test")

    def test_apply_writes_key_from_settings(self):
        os.environ.pop("WINPREP_AI_API_KEY", None)
        (Path(self.tmp.name) / "settings.json").write_text('{"ai_api_key": "from-file"}', encoding="utf-8")
        with mock.patch.object(ai_env_step, "write_user_env") as write, mock.patch.object(
            ai_env_step, "read_user_env", return_value="from-file"
        ):
            ok, _ = self.step.apply()
        self.assertTrue(ok)
        write.assert_called_once_with("AI_API_KEY", "from-file")


if __name__ == "__main__":
    unittest.main()
