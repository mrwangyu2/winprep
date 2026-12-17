import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from winprep.basic import ai_env_step, cli_tools_step, hosts_step, node_step, python_step
from winprep.basic.ai_env_step import AiEnvStep
from winprep.basic.cli_tools_step import CliToolsStep
from winprep.basic.hosts_step import HostsStep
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


class TestHostsStep(unittest.TestCase):
    ENTRIES = (("10.0.0.1", "ai.example.com"), ("10.0.0.2", "api.ai.example.com"))

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "hosts"
        self.backup = self.path.with_name("hosts.winprep.bak")

    def tearDown(self):
        self.tmp.cleanup()

    def _step(self):
        return HostsStep(self.ENTRIES, self.path)

    def test_probe_missing_file(self):
        ok, detail = self._step().probe()
        self.assertFalse(ok)
        self.assertIn("无法读取 hosts 文件", detail)

    def test_probe_missing_entries(self):
        self.path.write_text("# comment\r\n127.0.0.1 localhost\r\n", encoding="utf-8")
        ok, detail = self._step().probe()
        self.assertFalse(ok)
        self.assertIn("缺少绑定", detail)
        self.assertIn("ai.example.com → 10.0.0.1", detail)
        self.assertIn("api.ai.example.com → 10.0.0.2", detail)

    def test_probe_ok_ignores_comments_and_case(self):
        self.path.write_text(
            "10.0.0.1 AI.Example.com   # 大写 + 行尾注释\r\n10.0.0.2 api.ai.example.com\r\n", encoding="utf-8"
        )
        ok, detail = self._step().probe()
        self.assertTrue(ok)
        self.assertIn("ai.example.com=10.0.0.1", detail)

    def test_probe_mismatch(self):
        self.path.write_text("10.0.0.9 ai.example.com\r\n10.0.0.2 api.ai.example.com\r\n", encoding="utf-8")
        ok, detail = self._step().probe()
        self.assertFalse(ok)
        self.assertIn("绑定不一致", detail)
        self.assertIn("当前为 10.0.0.9", detail)

    def test_apply_appends_missing_and_backs_up(self):
        original = b"\xef\xbb\xbf# hosts\r\n127.0.0.1 localhost\r\n"
        self.path.write_bytes(original)
        ok, msg = self._step().apply()
        self.assertTrue(ok)
        self.assertIn("已写入 hosts", msg)
        data = self.path.read_bytes()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))  # BOM 保留
        self.assertIn(b"127.0.0.1 localhost\r\n", data)  # 原有内容与 CRLF 保留
        self.assertIn(b"10.0.0.1 ai.example.com\r\n", data)
        self.assertIn(b"10.0.0.2 api.ai.example.com\r\n", data)
        self.assertEqual(self.backup.read_bytes(), original)

    def test_apply_is_idempotent(self):
        self.path.write_text("10.0.0.1 ai.example.com\r\n10.0.0.2 api.ai.example.com\r\n", encoding="utf-8")
        before = self.path.read_bytes()
        ok, _ = self._step().apply()
        self.assertTrue(ok)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse(self.backup.exists())  # 没改就不备份

    def test_apply_comments_out_conflicting_line(self):
        self.path.write_text("10.0.0.9 ai.example.com\r\n10.0.0.2 api.ai.example.com\r\n", encoding="utf-8")
        ok, _ = self._step().apply()
        self.assertTrue(ok)
        text = self.path.read_text(encoding="utf-8")
        self.assertIn("# WinPrep 改绑：10.0.0.9 ai.example.com", text)
        self.assertIn("10.0.0.1 ai.example.com", text)

    def test_apply_keeps_other_hosts_on_conflicting_line(self):
        self.path.write_text("10.0.0.9 ai.example.com other.example.com  # note\r\n", encoding="utf-8")
        ok, _ = self._step().apply()
        self.assertTrue(ok)
        text = self.path.read_text(encoding="utf-8")
        self.assertIn("10.0.0.9 other.example.com # note", text)
        self.assertIn("10.0.0.1 ai.example.com", text)
        self.assertIn("10.0.0.2 api.ai.example.com", text)

    def test_apply_without_permission_leaves_file_untouched(self):
        self.path.write_text("127.0.0.1 localhost\r\n", encoding="utf-8")
        before = self.path.read_bytes()
        real_write = Path.write_bytes

        def fake_write(path, data):
            if path == self.path:
                raise PermissionError("denied")
            return real_write(path, data)

        with mock.patch.object(hosts_step.Path, "write_bytes", fake_write):
            ok, msg = self._step().apply()
        self.assertFalse(ok)
        self.assertIn("需要管理员权限", msg)
        self.assertEqual(self.path.read_bytes(), before)

    def test_default_entries_are_the_sohuno_ai_domains(self):
        from winprep.basic.constants import HOSTS_ENTRIES

        self.assertEqual(
            HOSTS_ENTRIES,
            (("10.32.73.66", "ai.sohuno.com"), ("10.32.73.46", "api.ai.sohuno.com")),
        )


if __name__ == "__main__":
    unittest.main()
