import tempfile
import unittest
from pathlib import Path
from unittest import mock

from winprep.pi import command
from winprep.pi.command import build_argv, find_git_bash, resolve_pi

RESOLVED = {"argv_prefix": ["C:/node/node.exe", "C:/npm/cli.js"], "kind": "node", "path": "C:/npm/pi.cmd", "node": "C:/node/node.exe"}


class TestBuildArgv(unittest.TestCase):
    def _argv(self, **kwargs):
        return build_argv(
            RESOLVED,
            agent_dir=Path("D:/data/pi-agent"),
            prompt_ref="@../prompts/task-check.md",
            system_prompt=Path("D:/data/pi-agent/prompts/check.md"),
            model="deepseek-flash",
            **kwargs,
        )

    def test_check_argv(self):
        argv = self._argv(tools=["read", "ls", "powershell"])
        self.assertEqual(argv[:2], RESOLVED["argv_prefix"])
        self.assertIn("--mode", argv)
        self.assertEqual(argv[argv.index("--mode") + 1], "json")
        self.assertEqual(argv[argv.index("--agent-dir") + 1], str(Path("D:/data/pi-agent")))
        self.assertIn("--no-session", argv)
        self.assertEqual(argv[argv.index("--provider") + 1], "winprep")
        self.assertEqual(argv[argv.index("--model") + 1], "deepseek-flash")
        self.assertEqual(argv[argv.index("--thinking") + 1], "off")
        for flag in ("-p", "-ne", "--no-mcp", "-ns", "-np", "--no-themes", "-nc", "-na"):
            self.assertIn(flag, argv)
        self.assertEqual(argv[argv.index("--tools") + 1], "read,ls,powershell")
        self.assertNotIn("-nt", argv)
        # 提示词以 @文件 传入，且在 -- 之后
        self.assertEqual(argv[-2:], ["--", "@../prompts/task-check.md"])

    def test_verify_argv_has_no_tools(self):
        argv = self._argv(no_tools=True)
        self.assertIn("-nt", argv)
        self.assertNotIn("--tools", argv)

    def test_append_system_prompt_points_at_phase_file(self):
        argv = self._argv(tools=["read"])
        self.assertEqual(argv[argv.index("--append-system-prompt") + 1], str(Path("D:/data/pi-agent/prompts/check.md")))
        self.assertLess(argv.index("--append-system-prompt"), argv.index("--tools"))


class TestResolvePi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.npm = self.root / "npm"
        self.cli = self.npm / "node_modules" / "@earendil-works" / "pi-coding-agent" / "dist" / "bundle" / "cli.js"
        self.cli.parent.mkdir(parents=True)
        self.cli.write_text("// cli", encoding="utf-8")
        self.node = self.root / "node.exe"
        self.node.write_text("", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def _which(self, name):
        return str(self.node) if name in ("node", "node.exe") else None

    def test_cmd_shim_resolves_to_node_and_cli(self):
        shim = self.npm / "pi.cmd"
        shim.write_text("@node \"%~dp0\\node_modules\\@earendil-works\\pi-coding-agent\\dist\\bundle\\cli.js\" %*", encoding="utf-8")
        with mock.patch.object(command, "_shim_candidates", return_value=[shim]), mock.patch.object(
            command.proc, "which", side_effect=self._which
        ):
            resolved = resolve_pi()
        self.assertEqual(resolved["kind"], "node")
        self.assertEqual(resolved["argv_prefix"], [str(self.node), str(self.cli)])
        self.assertEqual(resolved["path"], str(shim))

    def test_exe_is_used_directly(self):
        exe = self.npm / "pi.exe"
        exe.write_text("", encoding="utf-8")
        with mock.patch.object(command, "_shim_candidates", return_value=[exe]), mock.patch.object(
            command.proc, "which", side_effect=self._which
        ):
            resolved = resolve_pi()
        self.assertEqual(resolved["kind"], "exe")
        self.assertEqual(resolved["argv_prefix"], [str(exe)])

    def test_shim_without_cli_falls_back_to_cmd(self):
        other = self.root / "other"
        other.mkdir()
        shim = other / "pi.cmd"
        shim.write_text("@echo off", encoding="utf-8")
        with mock.patch.object(command, "_shim_candidates", return_value=[shim]), mock.patch.object(
            command.proc, "which", side_effect=self._which
        ):
            resolved = resolve_pi()
        self.assertEqual(resolved["kind"], "shim")
        self.assertEqual(resolved["argv_prefix"][:3], ["cmd.exe", "/d", "/s"])

    def test_missing_candidates_return_none(self):
        with mock.patch.object(command, "_shim_candidates", return_value=[]):
            self.assertIsNone(resolve_pi())

    def test_candidates_include_appdata_npm(self):
        with mock.patch.dict("os.environ", {"APPDATA": str(self.root)}, clear=False), mock.patch.object(
            command.winenv, "read_user_env", return_value=""
        ), mock.patch.object(command.proc, "which", return_value=None):
            names = [p.name.lower() for p in command._shim_candidates()]
        self.assertIn("pi.cmd", names)


class TestFindGitBash(unittest.TestCase):
    def test_which_git_bash(self):
        with mock.patch.object(command.proc, "which", return_value=r"C:\Program Files\Git\bin\bash.exe"):
            self.assertEqual(find_git_bash(), r"C:\Program Files\Git\bin\bash.exe")

    def test_non_git_bash_is_rejected(self):
        with mock.patch.object(command.proc, "which", return_value=r"C:\Windows\System32\bash.exe"), mock.patch.object(
            Path, "exists", return_value=False
        ):
            self.assertIsNone(find_git_bash())


if __name__ == "__main__":
    unittest.main()
