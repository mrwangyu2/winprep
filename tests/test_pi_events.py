import unittest

from winprep.pi.events import (
    EventMapper,
    extract_json,
    looks_mutating,
    parse_result,
    parse_verdict,
    verdict_from_text,
)

VERDICT_JSON = """这是我的结论：
```json
{"verdict":"not_done","summary":"还有 8 个预装应用没卸载","evidence":["Get-AppxPackage 返回 8 个包"],
 "check_text":"这 27 个应用是不是都已经卸载","plan":[{"text":"卸载剩下的 8 个应用","tag":"需要管理员"},{"text":"复检","tag":"自动复检"}],
 "writes":true,"confirm_summary":"卸载 8 个预装应用"}
```
"""


def ev(**kwargs):
    return kwargs


class TestEventMapper(unittest.TestCase):
    def test_agent_start_emits_one_plan_line(self):
        mapper = EventMapper("check")
        self.assertEqual(mapper.feed(ev(type="agent_start")), [{"kind": "plan", "text": "pi Agent 开始只读检查"}])
        self.assertEqual(mapper.feed(ev(type="agent_start")), [])

    def test_tool_lines(self):
        mapper = EventMapper("check")
        lines = mapper.feed(
            ev(type="tool_execution_start", toolName="powershell", args={"command": "Get-AppxPackage | Select Name"})
        )
        self.assertEqual(lines[0]["kind"], "tool")
        self.assertIn("只读检查：Get-AppxPackage", lines[0]["text"])
        lines = mapper.feed(
            ev(
                type="tool_execution_end",
                toolName="powershell",
                result={"content": [{"type": "text", "text": "Microsoft.BingWeather\nMicrosoft.GetHelp"}]},
                isError=False,
                durationMs=812,
            )
        )
        self.assertEqual(lines[0]["kind"], "ok")
        self.assertIn("812 ms", lines[0]["text"])
        self.assertIn("Microsoft.BingWeather", lines[0]["text"])

    def test_tool_error_line(self):
        mapper = EventMapper("execute")
        lines = mapper.feed(
            ev(
                type="tool_execution_end",
                toolName="powershell",
                result={"content": [{"type": "text", "text": "拒绝访问"}]},
                isError=True,
            )
        )
        self.assertEqual(lines[0]["kind"], "info")
        self.assertIn("拒绝访问", lines[0]["text"])

    def test_mutating_tool_in_check_is_flagged(self):
        mapper = EventMapper("check")
        lines = mapper.feed(
            ev(type="tool_execution_start", toolName="powershell", args={"command": "Remove-AppxPackage Microsoft.BingWeather"})
        )
        self.assertEqual(lines[0]["kind"], "info")
        self.assertIn("已中止", lines[0]["text"])
        self.assertIn("Remove-AppxPackage", mapper.mutating)

    def test_same_command_is_allowed_in_execute(self):
        mapper = EventMapper("execute")
        lines = mapper.feed(
            ev(type="tool_execution_start", toolName="powershell", args={"command": "Remove-AppxPackage Microsoft.BingWeather"})
        )
        self.assertEqual(lines[0]["kind"], "tool")
        self.assertIsNone(mapper.mutating)

    def test_final_text_only_from_plain_assistant_message(self):
        mapper = EventMapper("verify")
        mapper.feed(ev(type="message_end", message={"role": "assistant", "content": [{"type": "toolCall", "name": "x"}]}))
        self.assertEqual(mapper.final_text, "")
        mapper.feed(ev(type="message_end", message={"role": "assistant", "content": [{"type": "text", "text": "你好"}]}))
        self.assertEqual(mapper.final_text, "你好")
        mapper.feed(ev(type="message_end", message={"role": "user", "content": "hi"}))
        self.assertEqual(mapper.final_text, "你好")

    def test_model_error(self):
        mapper = EventMapper("check")
        lines = mapper.feed(
            ev(type="message_end", message={"role": "assistant", "content": [], "stopReason": "error", "errorMessage": "401"})
        )
        self.assertEqual(lines[0]["kind"], "info")
        self.assertEqual(mapper.error, "401")
        mapper.feed(ev(type="agent_settled", aborted=False))
        self.assertFalse(mapper.succeeded)

    def test_retry_and_abort(self):
        mapper = EventMapper("execute")
        self.assertEqual(mapper.feed(ev(type="auto_retry_start", attempt=1, maxAttempts=2, errorMessage="529"))[0]["kind"], "info")
        mapper.feed(ev(type="auto_retry_end", success=False, finalError="overloaded"))
        self.assertTrue(mapper.retried_out)
        self.assertEqual(mapper.error, "overloaded")
        mapper.feed(ev(type="agent_settled", aborted=True))
        self.assertTrue(mapper.aborted)
        self.assertFalse(mapper.succeeded)

    def test_success_requires_settled(self):
        mapper = EventMapper("check")
        self.assertFalse(mapper.succeeded)
        mapper.feed(ev(type="agent_settled", aborted=False))
        self.assertTrue(mapper.succeeded)

    def test_unknown_events_are_ignored(self):
        mapper = EventMapper("check")
        self.assertEqual(mapper.feed(ev(type="queue_update", steering=[], followUp=[])), [])
        self.assertEqual(mapper.feed("not a dict"), [])


class TestParseVerdict(unittest.TestCase):
    def test_fenced_block(self):
        verdict = parse_verdict(VERDICT_JSON)
        self.assertEqual(verdict["verdict"], "not_done")
        self.assertEqual(verdict["summary"], "还有 8 个预装应用没卸载")
        self.assertEqual(verdict["evidence"], ["Get-AppxPackage 返回 8 个包"])
        self.assertEqual([row["tag"] for row in verdict["plan"]], ["需要管理员", "自动复检"])
        self.assertTrue(verdict["writes"])

    def test_bare_object_with_trailing_prose(self):
        text = '结论：{"verdict":"done","summary":"都已卸载","evidence":["包数为 0"]} 以上。'
        verdict = parse_verdict(text)
        self.assertEqual(verdict["verdict"], "done")
        self.assertEqual(verdict["plan"], [])

    def test_done_without_evidence_is_rejected(self):
        self.assertIsNone(parse_verdict('{"verdict":"done","summary":"好了"}'))

    def test_invalid_verdict_or_json(self):
        self.assertIsNone(parse_verdict('{"verdict":"maybe"}'))
        self.assertIsNone(parse_verdict("没有 JSON"))
        self.assertIsNone(parse_verdict(""))

    def test_unknown_tag_and_string_plan(self):
        verdict = parse_verdict('{"verdict":"not_done","plan":["删掉它",{"text":"复检","tag":"随便"}]}')
        self.assertEqual(verdict["plan"][0], {"text": "删掉它", "tag": "需要管理员"})
        self.assertEqual(verdict["plan"][1]["tag"], "需要管理员")
        self.assertTrue(verdict["writes"])  # not_done 默认会写入

    def test_last_json_block_wins(self):
        text = '```json\n{"verdict":"done","evidence":["a"]}\n```\n后来改口：\n```json\n{"verdict":"not_done","summary":"其实没完成"}\n```'
        self.assertEqual(parse_verdict(text)["verdict"], "not_done")


class TestParseResult(unittest.TestCase):
    def test_ok_and_failed(self):
        self.assertEqual(parse_result('```json\n{"result":"ok","summary":"已卸载 8 个"}\n```')["result"], "ok")
        failed = parse_result('{"result":"failed","reason":"拒绝访问"}')
        self.assertEqual((failed["result"], failed["reason"]), ("failed", "拒绝访问"))

    def test_invalid(self):
        self.assertIsNone(parse_result('{"result":"unknown"}'))
        self.assertIsNone(parse_result("done"))


class TestHelpers(unittest.TestCase):
    def test_truncate_strips_control_characters(self):
        from winprep.pi.events import truncate

        self.assertEqual(truncate("B\x00C\x00U\x00-\x00console"), "BCU-console")
        self.assertEqual(truncate("ok\x1b[0m\r\nnext"), "ok[0m next")

    def test_extract_json_handles_braces_in_strings(self):
        obj = extract_json('前缀 {"summary":"包含 } 的大括号","ok":true} 后缀')
        self.assertEqual(obj["summary"], "包含 } 的大括号")

    def test_verdict_from_text(self):
        self.assertEqual(verdict_from_text('结论是 "verdict": "done"，完毕'), "done")
        self.assertIsNone(verdict_from_text("没有结论"))

    def test_read_only_commands_pass(self):
        for command in (
            "Get-AppxPackage | Select-Object Name",
            "sc.exe query DiagTrack",
            "reg query HKLM\\SOFTWARE\\Policies\\Microsoft\\Windows\\AppCompat",
            "Get-Service | Where-Object { $_.StartType -eq 'Disabled' }",
            "Get-Content C:\\Windows\\System32\\drivers\\etc\\hosts",
            "Get-ScheduledTask | Where-Object TaskPath -like '\\Microsoft*'",
            "Test-Path $env:ProgramFiles\\BoostNet",
            "Get-ItemProperty 'HKCU:\\Environment' | Select-Object AI_API_KEY",
            "Get-ChildItem -Path C:\\ -Filter *.tmp -Recurse | Measure-Object",
            "Get-Location",
            # 引号里的搜索词 / 文字不是命令本身
            "npm ls -g --depth=0 2>&1 | Select-String -Pattern \"pi-coding-agent\"",
            "Get-ChildItem | Select-String -Pattern 'Remove-Item|Set-Content'",
            "Write-Output 'rm foo.txt; del bar'",
            "reg query HKLM\\SOFTWARE /f \"install-x\" /s",
        ):
            self.assertIsNone(looks_mutating("powershell", {"command": command}), command)

    def test_mutating_commands_are_caught(self):
        for command in (
            "Get-AppxPackage Microsoft.BingWeather | Remove-AppxPackage",
            "sc.exe config DiagTrack start= disabled",
            "reg add HKLM\\SOFTWARE\\Policies /v AITEnable /t REG_DWORD /d 0",
            "del C:\\temp\\x.txt",
            "Set-Content -Path a.txt -Value b",
            "winget uninstall --id Foo.Bar",
            "npm install -g pnpm",
            "Stop-Service Spooler",
            "msiexec /x foo.msi /qn",
            "schtasks /Change /TN '\\Microsoft\\EdgeUpdate' /Disable",
            "Set-ItemProperty -Path HKLM:\\SOFTWARE -Name X -Value 1",
            "New-Item -ItemType Directory C:\\x",
            "curl https://x -o y.zip",
        ):
            self.assertIsNotNone(looks_mutating("powershell", {"command": command}), command)

    def test_quoted_command_names_still_caught_when_executed(self):
        self.assertIsNotNone(looks_mutating("powershell", {"command": 'Remove-Item "C:\\temp\\x.txt"'}))
        self.assertIsNotNone(looks_mutating("powershell", {"command": "rm 'x.txt'"}))
        self.assertIsNotNone(looks_mutating("powershell", {"command": "echo 'hi'; npm install -g pnpm"}))

    def test_write_commands_hidden_in_quotes_are_still_caught(self):
        for command in (
            'cmd /c "del C:\\temp\\x.txt"',
            'bash -c "rm -rf /tmp/x"',
            'powershell -Command "Remove-Item x"',
            '& "Remove-Item" x',
            'cmd /c "reg add HKCU\\Software /v X /d 1 /f"',
        ):
            self.assertIsNotNone(looks_mutating("powershell", {"command": command}), command)

    def test_write_tools_are_always_mutating(self):
        self.assertIsNotNone(looks_mutating("write", {"path": "a.txt", "content": "x"}))
        self.assertIsNotNone(looks_mutating("edit", {"path": "a.txt"}))
        self.assertIsNone(looks_mutating("read", {"path": "a.txt"}))
        self.assertIsNone(looks_mutating("ls", {"path": "."}))


if __name__ == "__main__":
    unittest.main()
