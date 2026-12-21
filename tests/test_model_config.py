import tempfile
import unittest
from pathlib import Path

from winprep import model_config
from winprep.model_config import DEFAULTS, ModelConfig, mask_key, validate


class TestModelConfig(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.mc = ModelConfig(Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def test_defaults(self):
        self.assertEqual(DEFAULTS["base_url"], "https://api.ai.sohuno.com")
        self.assertEqual(DEFAULTS["api_key"], "U7ncj4WxO9R7JbHO")
        self.assertEqual(DEFAULTS["api_name"], "deepseek-flash")
        view = self.mc.load()
        self.assertEqual(view, DEFAULTS)

    def test_mask_key(self):
        self.assertEqual(mask_key("U7ncj4WxO9R7JbHO"), "U7nc••••••••••HO")
        self.assertEqual(mask_key("abc"), "•••")
        self.assertEqual(mask_key(""), "")

    def test_save_and_load(self):
        res = self.mc.save("https://api.ai.sohuno.com/", " sk-test-123 ", "deepseek-chat")
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["config"]["base_url"], "https://api.ai.sohuno.com")
        self.assertEqual(res["config"]["api_key"], "sk-test-123")
        self.assertEqual(res["config"]["api_name"], "deepseek-chat")
        self.assertTrue((Path(self.tmp.name) / "model_config.json").exists())
        self.assertEqual(self.mc.load()["api_name"], "deepseek-chat")

    def test_save_validation(self):
        res = self.mc.save("ftp://bad", "", "   ")
        self.assertFalse(res["ok"])
        self.assertEqual(len(res["errors"]), 3)
        self.assertEqual(self.mc.load(), DEFAULTS)  # 校验失败不写入

    def test_reset(self):
        self.mc.save("https://example.com", "key-xxx", "other-model")
        cfg = self.mc.reset()
        self.assertEqual(cfg["base_url"], DEFAULTS["base_url"])
        self.assertEqual(cfg["api_key"], DEFAULTS["api_key"])
        self.assertEqual(cfg["api_name"], DEFAULTS["api_name"])
        self.assertEqual(self.mc.load(), DEFAULTS)

    def test_test_connection_validation(self):
        res = model_config.test_connection("", "", "")
        self.assertFalse(res["ok"])
        self.assertIn("Base URL", res["message"])

    def test_candidate_urls(self):
        self.assertEqual(
            model_config.candidate_urls("https://api.ai.sohuno.com"),
            ["https://api.ai.sohuno.com/v1/chat/completions", "https://api.ai.sohuno.com/chat/completions"],
        )
        self.assertEqual(
            model_config.candidate_urls("https://api.ai.sohuno.com/v1/"),
            ["https://api.ai.sohuno.com/v1/chat/completions"],
        )

    def test_validate(self):
        self.assertEqual(validate("https://a.com", "k", "m"), [])
        self.assertTrue(validate("a.com", "k", "m"))
        self.assertTrue(validate("https://a.com", "", "m"))
        self.assertTrue(validate("https://a.com", "k", " "))

    def test_mark_tested_and_pi_base_url(self):
        view = self.mc.mark_tested("https://api.ai.sohuno.com/v1/chat/completions")
        self.assertTrue(view["tested_ok"])
        self.assertEqual(view["endpoint"], "https://api.ai.sohuno.com/v1/chat/completions")
        self.assertEqual(view["pi_base_url"], "https://api.ai.sohuno.com/v1")
        self.assertTrue(view["tested_at"])
        self.assertEqual(self.mc.load(), DEFAULTS)  # 连接参数没变

    def test_pi_base_url_without_test(self):
        self.assertEqual(self.mc.pi_base_url(), "https://api.ai.sohuno.com/v1")

    def test_save_keeps_test_status_when_unchanged(self):
        self.mc.mark_tested("https://api.ai.sohuno.com/v1/chat/completions")
        res = self.mc.save(DEFAULTS["base_url"], DEFAULTS["api_key"], DEFAULTS["api_name"])
        self.assertTrue(res["config"]["tested_ok"])

    def test_save_clears_test_status_when_changed(self):
        self.mc.mark_tested("https://api.ai.sohuno.com/v1/chat/completions")
        res = self.mc.save("https://api.deepseek.com", "sk-user", "deepseek-flash")
        self.assertFalse(res["config"]["tested_ok"])
        self.assertEqual(res["config"]["endpoint"], "")
        self.assertEqual(res["config"]["pi_base_url"], "https://api.deepseek.com/v1")

    def test_reset_clears_test_status(self):
        self.mc.mark_tested("https://api.ai.sohuno.com/v1/chat/completions")
        cfg = self.mc.reset()
        self.assertFalse(cfg["tested_ok"])
        self.assertEqual(cfg["endpoint"], "")


if __name__ == "__main__":
    unittest.main()
