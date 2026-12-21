import json
import os
import tempfile
import unittest
from pathlib import Path

from winprep.pi.agent_dir import API_KEY_ENV, PROVIDER_ID, PiAgentDir


class TestPiAgentDir(unittest.TestCase):
    SECRET = "sk-do-not-write-me"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.agent_dir = PiAgentDir(Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, base_url="https://api.ai.sohuno.com/v1", api_name="deepseek-flash"):
        return self.agent_dir.write(base_url, api_name)

    def test_write_creates_all_files(self):
        paths = self._write()
        self.assertTrue(paths["models"].exists())
        self.assertTrue(paths["settings"].exists())
        self.assertTrue(paths["work"].is_dir())
        for name in ("check", "execute", "verify"):
            self.assertTrue(paths["prompts"][name].exists(), name)
        self.assertIn("只读检查", paths["prompts"]["check"].read_text(encoding="utf-8"))

    def test_models_json_fields(self):
        paths = self._write()
        models = json.loads(paths["models"].read_text(encoding="utf-8"))
        provider = models["providers"][PROVIDER_ID]
        self.assertEqual(provider["baseUrl"], "https://api.ai.sohuno.com/v1")
        self.assertEqual(provider["api"], "openai-completions")
        self.assertTrue(provider["authHeader"])
        self.assertEqual(provider["apiKey"], "$" + API_KEY_ENV)
        self.assertEqual([m["id"] for m in provider["models"]], ["deepseek-flash"])

    def test_settings_json_fields(self):
        paths = self._write()
        settings = json.loads(paths["settings"].read_text(encoding="utf-8"))
        self.assertEqual(settings["defaultProvider"], PROVIDER_ID)
        self.assertEqual(settings["defaultModel"], "deepseek-flash")
        self.assertEqual(settings["defaultProjectTrust"], "never")
        self.assertEqual(settings["retry"]["provider"]["timeoutMs"], 120000)
        self.assertEqual(settings["retry"]["maxRetries"], 1)

    def test_api_key_is_never_written_to_disk(self):
        paths = self._write()
        env = self.agent_dir.env(self.SECRET)
        self.assertEqual(env[API_KEY_ENV], self.SECRET)
        for path in paths["dir"].rglob("*"):
            if path.is_file():
                text = path.read_text(encoding="utf-8")
                self.assertNotIn(self.SECRET, text, f"密钥出现在 {path.name}")

    def test_rewrite_replaces_model(self):
        self._write()
        paths = self._write("https://api.deepseek.com", "deepseek-flash")
        models = json.loads(paths["models"].read_text(encoding="utf-8"))
        provider = models["providers"][PROVIDER_ID]
        self.assertEqual(provider["baseUrl"], "https://api.deepseek.com")
        settings = json.loads(paths["settings"].read_text(encoding="utf-8"))
        self.assertEqual(settings["defaultModel"], "deepseek-flash")

    def test_env_has_offline_and_path(self):
        env = self.agent_dir.env("k", extra_paths=[r"C:\fake\node", r"C:\fake\npm"])
        self.assertEqual(env["PI_OFFLINE"], "1")
        self.assertEqual(env["NO_COLOR"], "1")
        parts = env["PATH"].split(os.pathsep)
        self.assertIn(r"C:\fake\node", parts)
        self.assertIn(r"C:\fake\npm", parts)


if __name__ == "__main__":
    unittest.main()
