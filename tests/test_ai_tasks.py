import re
import tempfile
import unittest
from pathlib import Path

from winprep import ai_tasks
from winprep.ai_tasks import DEFAULT_TASKS_MD, parse_markdown, save_and_parse, selected_categories


class TestAiTasksParse(unittest.TestCase):
    def test_default_tasks(self):
        parsed = parse_markdown(DEFAULT_TASKS_MD)
        self.assertTrue(parsed["ok"], parsed["errors"])
        self.assertEqual(parsed["warnings"], [])
        self.assertEqual(parsed["title"], "AI 任务清单")
        self.assertEqual([c["title"] for c in parsed["categories"]], ["卸载清理", "常用应用及配置", "系统优化"])
        self.assertEqual(parsed["stats"], {"categories": 3, "selected": 36, "excluded": 3, "total": 39})
        self.assertEqual(len(parsed["confirm_policy"]), 4)
        self.assertIn("基线", parsed["notes"])
        self.assertIn("执行：", parsed["notes"])
        self.assertIn("win10-optimize", parsed["notes"])
        self.assertEqual(
            [(c["title"], len(c["tasks"]), sum(1 for t in c["tasks"] if t["checked"])) for c in parsed["categories"]],
            [("卸载清理", 8, 8), ("常用应用及配置", 19, 17), ("系统优化", 12, 11)],
        )

        excluded = [t["name"] for c in parsed["categories"] for t in c["tasks"] if not t["checked"]]
        self.assertEqual(
            excluded,
            [
                "安装 VoiceHub（本机已装 0.7.0；下载地址待确认）",
                "安装企业微信（本机未安装，按需勾选）",
                "将 Windows Update 改为自动（当前为手动）",
            ],
        )

        cleanup = parsed["categories"][0]["tasks"]
        first = cleanup[0]
        self.assertEqual(first["name"], "卸载预装应用（27 项；不存在则跳过）")
        uninstall_lines = [s for s in first["sub"] if s.startswith("卸载：")]
        self.assertEqual(len(uninstall_lines), 27)
        self.assertEqual(uninstall_lines[0], "卸载：小娜 Cortana（Microsoft.549981C3F5F10）")
        self.assertEqual(uninstall_lines[-1], "卸载：电影和电视（Microsoft.ZuneVideo）")
        self.assertTrue(any(s.startswith("验收：") for s in first["sub"]))
        # 三组卸载清单共 27 + 9 + 3 个包
        pkg_lines = [
            s
            for t in cleanup[:3]
            for s in t["sub"]
            if s.startswith("卸载：") and "（Microsoft." in s or s.startswith("卸载：邮件和日历")
        ]
        self.assertEqual(len(pkg_lines), 39)
        # BCU 日志失败项保留在清单中
        retry = cleanup[3]
        self.assertEqual(retry["name"], "重试 BCUninstaller 日志中的失败项")
        self.assertTrue(any("jq 1.8.2" in s for s in retry["sub"]))
        self.assertTrue(any("AWSCLIV2" in s for s in retry["sub"]))

        apps = parsed["categories"][1]["tasks"]
        self.assertNotIn("滴答清单", DEFAULT_TASKS_MD)
        self.assertNotIn("TickTick", DEFAULT_TASKS_MD)
        winget_lines = [s for t in apps for s in t["sub"] if "winget:" in s or "https://" in s or "GitHub:" in s]
        self.assertGreaterEqual(len(winget_lines), 25)
        self.assertTrue(any("Microsoft.WindowsTerminal" in s for s in winget_lines))
        self.assertTrue(any("Tencent.WeChat" in s for s in winget_lines))

        # 新增的两组安装任务，以及清单点名软件的下载地址
        app_names = [t["name"] for t in apps]
        self.assertIn("安装 AI 编程与终端增强：Claude Code CLI、OpenSSH、psmux", app_names)
        self.assertIn("安装阅读、监控与跨机协作：ReadAny、XMeters、Mouse without Borders", app_names)
        self.assertIn("安装水杉输入法（水杉 IME）", app_names)
        self.assertTrue(any("metasequoiaime/msime-windows/releases" in s for s in winget_lines))
        for pkg in ("Anthropic.ClaudeCode", "marlocarlo.psmux", "Microsoft.MouseWithoutBorders", "WireGuard.WireGuard"):
            self.assertTrue(any(pkg in s for s in winget_lines), pkg)
        for repo in (
            "anthropics/claude-code",
            "psmux/psmux",
            "codedogQBY/ReadAny",
            "rustdesk/rustdesk",
            "XiaoYouChR/Ghost-Downloader-3",
            "microsoft/PowerToys",
        ):
            self.assertTrue(any(repo in s for s in winget_lines), repo)
        self.assertTrue(any("XMetersSetup.exe" in s for s in winget_lines))
        self.assertTrue(any("wireguard.com/install" in s for s in winget_lines))
        app_sub = [s for t in apps for s in t["sub"]]
        self.assertTrue(any("OpenSSH.Client~~~~0.0.1.0" in s for s in app_sub))
        self.assertTrue(any("OpenSSH.Server~~~~0.0.1.0" in s for s in app_sub))
        # RustDesk 已从 winget 社区仓库下架，只能从 GitHub Releases 安装
        self.assertFalse(any("winget: RustDesk.RustDesk" in s for s in winget_lines))

        # 终端与 AI 代理配置（按本机现状）
        self.assertIn("配置 Windows Terminal：快捷键与标签栏颜色（按本机现状）", app_names)
        self.assertIn("安装并配置 pi Agent（CLI 与模型连接）", app_names)
        self.assertIn("安装 psmux 主题并配置当前主题", app_names)
        self.assertIn("为 Claude Code 安装 Doop MCP", app_names)
        wt = next(t for t in apps if t["name"].startswith("配置 Windows Terminal"))
        for key in ("Terminal.OpenNewTab=alt+c", "Terminal.SplitPaneRight=alt+v", "theme=dark-dim", "tabRow.background=#101010FF"):
            self.assertTrue(any(key in s for s in wt["sub"]), key)
        self.assertTrue(any("pi-coding-agent" in s for s in app_sub))
        self.assertTrue(any("psmux-theme-warm-burnout" in s for s in app_sub))
        self.assertTrue(any("claude mcp add --scope user --transport http doop" in s for s in app_sub))
        self.assertTrue(any("doop.design/mcp" in s for s in app_sub))

        # 补充安装：MobaXterm、自研应用 Pulse / Four Symbols、VoiceHub（下载地址待确认）
        self.assertTrue(any("Mobatek.MobaXterm" in s for s in winget_lines))
        self.assertIn("安装自研桌面应用：Pulse、Four Symbols", app_names)
        self.assertIn("安装 VoiceHub（本机已装 0.7.0；下载地址待确认）", app_names)
        self.assertTrue(any("mrwangyu2/pulse-monitor" in s for s in winget_lines))
        self.assertTrue(any("Pulse-*-win64.zip" in s for s in app_sub))
        self.assertTrue(any("four_symbols" in s for s in app_sub))

        # 安装项不指定版本：默认安装最新版
        install_lines = [s for t in apps for s in t["sub"] if s.startswith("安装：")]
        for s in install_lines:
            name = s.split("（")[0]
            self.assertIsNone(re.search(r"\d+\.\d+", name), s)
            self.assertIsNone(re.search(r"(微信|Node\.js|Python|PowerShell|MobaXterm|Ubuntu)\s+\d", name), s)
        self.assertTrue(any("Python.Python.3" in s for s in winget_lines))
        self.assertFalse(any("Canonical.Ubuntu.2404" in s for s in app_sub))
        self.assertFalse(any("Pulse-v" in s for s in app_sub))

        optimize = parsed["categories"][2]["tasks"]
        self.assertTrue(
            all(any(s.split("：")[0] in ("设置", "停用", "方式") for s in t["sub"]) for t in optimize)
        )
        self.assertTrue(all(any(s.startswith("验收：") or s.startswith("说明：") for s in t["sub"]) for t in optimize))
        opt_names = [t["name"] for t in optimize]
        self.assertIn("禁用不必要的后台服务（8 项；参考 win10-optimize）", opt_names)
        self.assertIn("禁用兼容性遥测评估（参考 win10-optimize）", opt_names)
        self.assertIn("放宽 Windows 更新暂停上限（参考 win10-optimize）", opt_names)
        self.assertIn("网络优化：解除 QoS 保留带宽并调整 TCP 自动调优（参考 win10-optimize）", opt_names)
        svc = next(t for t in optimize if "后台服务" in t["name"])
        self.assertEqual(len([s for s in svc["sub"] if s.startswith("停用：")]), 8)
        self.assertTrue(any("sc config" in s for s in svc["sub"]))
        tele = next(t for t in optimize if "兼容性遥测" in t["name"])
        self.assertTrue(any("AITEnable=0" in s for s in tele["sub"]))
        self.assertTrue(any("DisableInventory=1" in s for s in tele["sub"]))
        upd = next(t for t in optimize if "暂停上限" in t["name"])
        self.assertTrue(any("FlightSettingsMaxPauseDays=36542" in s for s in upd["sub"]))
        net = next(t for t in optimize if "网络优化" in t["name"])
        self.assertTrue(any("NonBestEffortLimit=0" in s for s in net["sub"]))
        self.assertTrue(any("autotuninglevel=experimental" in s for s in net["sub"]))

        sel = selected_categories(parsed)
        self.assertEqual([c["title"] for c in sel], ["卸载清理", "常用应用及配置", "系统优化"])
        self.assertEqual(sum(len(c["tasks"]) for c in sel), 36)

    def test_malformed_checkbox_reports_error(self):
        bad = "# 标题\n\n## 清理\n- [?] 错误写法\n- [x] 正常任务\n"
        parsed = parse_markdown(bad)
        self.assertFalse(parsed["ok"])
        self.assertEqual(len(parsed["errors"]), 1)
        self.assertIn("第 4 行", parsed["errors"][0])
        self.assertEqual(parsed["stats"]["selected"], 1)

    def test_task_outside_category_reports_error(self):
        bad = "- [x] 孤立的\n## 清理\n- [x] 正常\n"
        parsed = parse_markdown(bad)
        self.assertFalse(parsed["ok"])
        self.assertIn("## 类别", parsed["errors"][0])

    def test_empty_content_errors(self):
        parsed = parse_markdown("   \n")
        self.assertFalse(parsed["ok"])
        self.assertTrue(parsed["errors"])

    def test_no_category_errors(self):
        parsed = parse_markdown("# 只写标题\n> 说明\n")
        self.assertFalse(parsed["ok"])
        self.assertIn("## 类别", parsed["errors"][0])

    def test_save_and_parse(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / ai_tasks.TASKS_FILENAME
            res = save_and_parse(path, DEFAULT_TASKS_MD)
            self.assertTrue(res["ok"])
            self.assertTrue(path.exists())
            self.assertIn("## 卸载清理", path.read_text(encoding="utf-8"))

            bad = save_and_parse(path, "## 清理\n- [?] 坏行\n")
            self.assertFalse(bad["ok"])
            # 未通过校验时不应覆盖原文件
            self.assertIn("## 卸载清理", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
