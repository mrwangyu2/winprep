"""前端冒烟脚本（需要桌面环境，会短暂打开窗口后自动关闭）。

注入假 pi 与假网络准备项：不启动任何 pi 进程，不改动系统。
用法：
    python tests/ui_smoke.py             # 驱动真实窗口走一遍 v2 主流程并断言
    python tests/ui_smoke.py --serve 90  # 只启动本地服务并打印 URL，保持 N 秒（截图脚本用）
"""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import create_server  # noqa: E402
from winprep import __version__  # noqa: E402
from winprep.api import Api  # noqa: E402

TASKS_MD = """# 冒烟清单

## 甲类
- [x] 任务一
  - 卸载：东西一
  - 验收：东西一不存在
- [x] 任务二
  - 验收：东西二不存在

## 乙类
- [x] 任务三
  - 卸载：东西三
  - 验收：东西三不存在
- [x] 任务四
  - 验收：东西四不存在
- [ ] 不执行的任务
"""


def done(summary="已经完成"):
    return {
        "ok": True,
        "parsed": True,
        "verdict": {
            "verdict": "done", "summary": summary, "evidence": ["证据"], "check_text": "",
            "plan": [], "writes": False, "confirm_summary": "",
        },
        "error": "",
        "aborted": False,
    }


def todo(summary="还没做"):
    return {
        "ok": True,
        "parsed": True,
        "verdict": {
            "verdict": "not_done", "summary": summary, "evidence": ["证据"], "check_text": "东西三不存在",
            "plan": [{"text": "卸载：东西三", "tag": "需要管理员"}],
            "writes": True, "confirm_summary": "卸载 1 个东西",
        },
        "error": "",
        "aborted": False,
    }


def exec_ok(summary="已卸载并复检"):
    return {"ok": True, "result": {"result": "ok", "summary": summary, "reason": ""}, "error": "", "aborted": False}


def exec_failed(reason="拒绝访问，需要管理员权限"):
    return {"ok": False, "result": {"result": "failed", "summary": "", "reason": reason}, "error": reason, "aborted": False}


class FakeAgentDir:
    def write(self, base_url, api_name):
        return {"dir": "<fake>", "base_url": base_url, "api_name": api_name}


class FakePi:
    """按脚本返回结果的假 pi（不启动任何进程）。"""

    def __init__(self, checks, executes, delay=0.3):
        self.checks = list(checks)
        self.executes = list(executes)
        self.delay = delay
        self.agent_dir = FakeAgentDir()
        self.cancelled = 0

    def available(self):
        return {"ok": True, "version": "1.7.0", "path": "C:\\fake\\pi.cmd", "node": "v24.18.1", "error": ""}

    def verify(self, on_line=None):
        if on_line:
            on_line("ok", "你好，我是 pi Agent（冒烟测试）")
        return {"ok": True, "reply": "你好，我是 pi Agent（冒烟测试）。", "error": ""}

    def check(self, task, policy, on_line=None):
        time.sleep(self.delay)
        if on_line:
            on_line("tool", "只读检查 " + task.name)
        return self.checks.pop(0)

    def execute(self, task, plan, policy, on_line=None):
        for i in range(5):
            time.sleep(self.delay)
            if on_line:
                on_line("tool", "执行 " + task.name + " · 第 " + str(i + 1) + " 步")
        return self.executes.pop(0)

    def cancel(self, reason="user"):
        self.cancelled += 1


class FakeNet:
    """假的翻墙准备项（不探测网络）。"""

    ROWS = [
        {"text": "检查 BoostNet 或 Ninja Desktop 是否已经安装", "tag": "只读"},
        {"text": "没有安装时，运行 data\\software_packages 里的安装包", "tag": "需要联网"},
        {"text": "验证海外站点能不能访问", "tag": "自动复检"},
    ]

    def state(self, refresh=True):
        return {
            "checked": True,
            "ok": True,
            "label": "海外站点可以访问",
            "detail": "www.google.com 可以访问",
            "clients": {
                "boostnet": {"ok": True, "detail": "BoostNet 1.0"},
                "ninja": {"ok": False, "detail": "未检测到 Ninja Desktop"},
                "conn": {"ok": True, "detail": "www.google.com 可以访问"},
            },
            "rows": list(self.ROWS),
            "result": None,
            "busy": None,
            "admin": True,
        }

    def run(self):
        return {"ok": True, "started": True, "state": self.state()}


def build_api(base: Path) -> Api:
    data = base / "data"
    data.mkdir(parents=True, exist_ok=True)
    (data / "winprep-agent-tasks.md").write_text(TASKS_MD, encoding="utf-8")
    api = Api(base, pi=FakePi([done(), done(), todo(), done()], [exec_ok()]))
    api.net = FakeNet()
    return api


# ---------------------------------------------------------------- 窗口驱动
def js(window, code):
    try:
        return window.evaluate_js(code)
    except Exception as exc:
        return "EVAL_ERROR: " + str(exc)


def snapshot(window, expr):
    raw = js(window, "(function(){return JSON.stringify(" + expr + ");})()")
    try:
        return json.loads(raw)
    except Exception:
        return {"_raw": raw}


def wait_for(window, cond, timeout=10.0, interval=0.15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if js(window, "!!(" + cond + ")"):
            return True
        time.sleep(interval)
    return False


def text(window, selector):
    return js(window, "(document.querySelector(" + json.dumps(selector) + ")||{}).textContent||''")


def click(window, selector):
    js(
        window,
        "(function(){var el=document.querySelector(" + json.dumps(selector) + ");if(el){el.click();return true;}return false;})()",
    )


class Report:
    def __init__(self):
        self.failures = []
        self.data = {}

    def check(self, name, ok, detail=None):
        self.data[name] = {"ok": bool(ok), "detail": detail}
        if not ok:
            self.failures.append(name)
            print("UI_SMOKE_FAIL:", name, json.dumps(detail, ensure_ascii=True), flush=True)

    def skip(self, name, reason):
        self.data[name] = {"ok": True, "detail": {"skipped": reason}}
        print("UI_SMOKE_SKIP:", name, reason, flush=True)


def focus_window(title: str) -> None:
    """把窗口提到前台并取得焦点（剪贴板 API 要求文档有焦点）。"""
    try:
        import ctypes

        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, title)
        if hwnd:
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
    except Exception:
        pass


def drive(window, server, report: Report) -> None:
    deadline = time.time() + 15
    while time.time() < deadline and server.diagnostics.info is None:
        time.sleep(0.2)
    info = server.diagnostics.info or {}
    report.check("boot", info and not info.get("fatal"), info)

    # 1) 基础配置：3 步向导
    wait_for(window, "document.querySelectorAll('#setup-stepper .ss').length === 3")
    setup = snapshot(
        window,
        "{crumb:document.getElementById('crumb').textContent,"
        "nav:document.querySelectorAll('.nav-item').length,"
        "steps:document.querySelectorAll('#setup-stepper .ss').length,"
        "card:!!document.querySelector('#setup-card .sc'),"
        "pill:document.getElementById('setup-pill').textContent,"
        "ver:document.getElementById('wb-ver').textContent,"
        "pi:document.getElementById('sb-pi-label').textContent,"
        "head:document.querySelector('#setup-card .sc-step').textContent+'|'+document.querySelector('#setup-card .sc-total').textContent,"
        "note:document.getElementById('setup-note').textContent,"
        "foot:document.getElementById('setup-foot').textContent,"
        "errors:window.__winprepErrors||[]}",
    )
    report.check(
        "setup",
        setup.get("crumb") == "基础配置" and setup.get("nav") == 2 and setup.get("steps") == 3
        and setup.get("card") and not setup.get("errors")
        and setup.get("ver") == "v" + __version__
        and setup.get("head", "").endswith("共 3 步")
        and setup.get("note", "").startswith("可以放心重复执行")
        and setup.get("foot", "").startswith("全程先检查再动手"),
        setup,
    )

    # 2) AI 执行 · 任务配置
    click(window, '.nav-item[data-view="ai"]')
    wait_for(window, "(document.getElementById('ed-input').value||'').length > 0")
    config = snapshot(
        window,
        "{paneHidden:document.getElementById('pane-config').hidden,"
        "mdLen:(document.getElementById('ed-input').value||'').length,"
        "gutter:document.getElementById('ed-gutter-inner').children.length,"
        "hlLines:document.getElementById('ed-hl-inner').children.length,"
        "stat:document.getElementById('ps-cat').textContent+'|'+document.getElementById('ps-sel').textContent+'|'+document.getElementById('ps-exc').textContent,"
        "saveLabel:document.getElementById('ai-save-btn').textContent.trim(),"
        "errors:window.__winprepErrors||[]}",
    )
    report.check(
        "config",
        not config.get("paneHidden") and config.get("mdLen", 0) > 50 and config.get("gutter", 0) > 5
        and config.get("hlLines", 0) > 5 and config.get("stat", "").startswith("2 个|4 项|1 项")
        and config.get("saveLabel") == "保存" and not config.get("errors"),
        config,
    )
    # 脏状态：改一个字符 → 出现「有未保存修改」；取消 → 消失
    js(
        window,
        "(function(){var i=document.getElementById('ed-input');i.value=i.value+' ';i.dispatchEvent(new Event('input',{bubbles:true}));})()",
    )
    time.sleep(0.3)
    dirty = snapshot(window, "{pill:!document.getElementById('ai-dirty-pill').hidden,state:document.getElementById('ai-file-state').textContent}")
    click(window, "#ai-cancel-btn")
    time.sleep(0.6)
    clean = snapshot(window, "{pill:!document.getElementById('ai-dirty-pill').hidden,state:document.getElementById('ai-file-state').textContent}")
    report.check("config_dirty", dirty.get("pill") and not clean.get("pill"), {"dirty": dirty, "clean": clean})

    # 3) AI 执行 · 任务执行（待开始）
    click(window, "#ai-tab-exec")
    wait_for(window, "document.querySelector('#task-card [data-act=\"run-start\"]')")
    idle = snapshot(
        window,
        "{title:document.querySelector('#task-card .sc-title').textContent,"
        "rows:document.querySelectorAll('#task-list .et').length,"
        "cats:document.querySelectorAll('#task-list .ec').length,"
        "strip:!!document.querySelector('#prep-strip .ps-name'),"
        "net:document.getElementById('prep-strip').dataset.net,"
        "pill:document.querySelector('#ai-exec-status .pill').textContent,"
        "errors:window.__winprepErrors||[]}",
    )
    report.check(
        "exec_idle",
        idle.get("title") == "按任务清单逐项执行" and idle.get("cats") == 2 and idle.get("rows") == 2
        and idle.get("strip") and idle.get("net") == "ok" and not idle.get("errors")
        and idle.get("pill") == "0 / 4 已完成",
        idle,
    )

    # 4) 开始执行：前两项检查后已完成 → 跳过；停在第三项
    click(window, '#task-card [data-act="run-start"]')
    ok = wait_for(window, "document.querySelector('#task-card [data-act=\"run-execute\"]')")
    ready = snapshot(
        window,
        "{title:document.querySelector('#task-card .sc-title').textContent,"
        "check:document.querySelector('#tc-check .chk-res').textContent,"
        "head:document.querySelector('#task-card .sc-step').textContent+'|'+document.querySelector('#task-card .sc-total').textContent,"
        "lead:document.getElementById('tc-lead').textContent,"
        "result:document.querySelector('#tc-result .res').textContent,"
        "pauseHidden:document.getElementById('ai-exec-pause').hidden,"
        "selectable:getComputedStyle(document.getElementById('tc-check')).userSelect,"
        "plan:document.querySelectorAll('#tc-plan .todo li').length,"
        "skip:document.querySelector('#tc-skip .skip-text').textContent,"
        "states:Array.from(document.querySelectorAll('#task-list .et')).map(function(e){return e.dataset.state;}),"
        "counts:Array.from(document.querySelectorAll('#task-list .ec-count')).map(function(e){return e.textContent;}),"
        "pill:document.querySelector('#ai-exec-status .pill').textContent,"
        "errors:window.__winprepErrors||[]}",
    )
    report.check(
        "exec_ready",
        ok and ready.get("title") == "任务三" and ready.get("check") == "未完成 · 还没做" and ready.get("plan") == 1
        and ready.get("head") == "第 3 项|共 4 项 · 乙类" and ready.get("pill") == "2 / 4 已完成"
        and ready.get("lead") == "先检查这一项是否已经完成，没完成才执行。"
        and ready.get("result") == "还没有执行 · pi Agent 只在你点「执行这一步」后才动手"
        and ready.get("pauseHidden") and ready.get("selectable") == "text"
        and "先检查了前 2 项" in ready.get("skip", "") and ready.get("states") == ["current", "pending"]
        and ready.get("counts") == ["2 / 2", "0 / 2"] and not ready.get("errors"),
        ready,
    )

    # 4b) 长文案：「先检查」行的说明与结论都很长时，说明文字不能被挤成一竖排
    long_text = snapshot(
        window,
        "(function(){var t=document.querySelector('#tc-check .chk-text'),r=document.querySelector('#tc-check .chk-res');"
        "t.textContent='这 27 个预装应用是不是都已经从当前用户下卸载干净，包括小娜、天气、画图、计算器等全部包名';"
        "r.textContent='未完成 · 当前用户下仍有 8 个包存在，需要逐个卸载并清理注册表与安装目录残留';"
        "var w=t.getBoundingClientRect().width,h=document.querySelector('#tc-check .chk').getBoundingClientRect().height;"
        "return {textWidth:Math.round(w),rowHeight:Math.round(h)};})()",
    )
    report.check(
        "exec_long_text",
        long_text.get("textWidth", 0) >= 120 and long_text.get("rowHeight", 999) <= 120,
        long_text,
    )

    # 5) 执行这一步 → 等待确认（确认条在两次轮询之间不被重建）
    click(window, '#task-card [data-act="run-execute"]')
    ok = wait_for(window, "document.querySelector('#tc-foot .cfbar')")
    js(window, "window.__cfBtn = document.querySelector('#tc-foot [data-act=\"run-confirm\"][data-arg=\"1\"]')")
    time.sleep(1.3)
    confirm = snapshot(
        window,
        "{same:!!window.__cfBtn && window.__cfBtn===document.querySelector('#tc-foot [data-act=\"run-confirm\"][data-arg=\"1\"]'),"
        "summary:document.querySelector('#tc-foot .cf-text span').textContent,"
        "logHidden:document.getElementById('tc-log').hidden,"
        "lines:document.querySelectorAll('#tc-lines .al').length,"
        "live:document.getElementById('tc-live-text').textContent,"
        "copy:!!document.getElementById('tc-copy'),"
        "innerHeight:window.innerHeight,"
        "inView:(function(){var r=document.querySelector('#tc-foot [data-arg=\"1\"]').getBoundingClientRect();"
        "return r.bottom<=window.innerHeight&&r.top>=0;})(),"
        "selectable:getComputedStyle(document.getElementById('tc-lines')).userSelect,"
        "pause:!document.getElementById('ai-exec-pause').hidden,"
        "buttons:Array.from(document.querySelectorAll('#tc-foot .cfbar button')).map(function(b){return b.textContent;}),"
        "pill:document.querySelector('#ai-exec-status .pill').textContent,"
        "execute:!!document.querySelector('#task-card [data-act=\"run-execute\"]')}",
    )
    report.check(
        "exec_confirm",
        ok and confirm.get("same") and confirm.get("summary") == "卸载 1 个东西"
        and not confirm.get("logHidden") and confirm.get("lines", 0) >= 3
        and confirm.get("live", "").startswith("等待确认") and confirm.get("pause") and not confirm.get("execute")
        and confirm.get("buttons") == ["允许继续", "驳回"]
        and confirm.get("copy") and confirm.get("selectable") == "text" and confirm.get("inView")
        and confirm.get("pill") == "等待你的确认 · 2 / 4 已完成",
        confirm,
    )

    # 5b) 复制执行信息：点「复制」后提示已复制，按钮短暂变成「已复制」
    focus_window("WinPrep UI Smoke")
    time.sleep(0.3)
    if not js(window, "document.hasFocus()"):
        report.skip("exec_copy", "窗口没有焦点，剪贴板不可用")
    else:
        click(window, "#tc-copy")
        time.sleep(0.8)
        copied = snapshot(
            window,
            "{toast:(document.querySelector('#toast-root .toast:last-child')||{}).textContent||'',"
            "btn:document.getElementById('tc-copy').textContent,"
            "errors:window.__winprepErrors||[]}",
        )
        report.check(
            "exec_copy",
            copied.get("toast", "").startswith("已复制") and copied.get("btn") == "已复制" and not copied.get("errors"),
            copied,
        )

    # 6) 允许继续 → 正在执行（执行信息可见）→ 全部完成
    click(window, '#tc-foot [data-act="run-confirm"][data-arg="1"]')
    ok = wait_for(window, "document.getElementById('tc-live-text').textContent.indexOf('正在执行') === 0", timeout=5)
    executing = snapshot(
        window,
        "{live:document.getElementById('tc-live-text').textContent,"
        "lines:document.querySelectorAll('#tc-lines .al').length,"
        "pause:!document.getElementById('ai-exec-pause').hidden,"
        "pill:document.querySelector('#ai-exec-status .pill').textContent,"
        "actions:document.querySelectorAll('#tc-actions button').length}",
    )
    report.check(
        "exec_running",
        ok and executing.get("lines", 0) >= 4 and executing.get("pause") and executing.get("actions") == 0
        and executing.get("pill") == "pi Agent 执行中 · 2 / 4 已完成",
        executing,
    )
    ok = wait_for(window, "document.querySelector('#task-card [data-act=\"run-start\"]')", timeout=10)
    finished = snapshot(
        window,
        "{title:document.querySelector('#task-card .sc-title').textContent,"
        "cats:Array.from(document.querySelectorAll('#task-list .ec')).map(function(e){return e.dataset.state;}),"
        "counts:Array.from(document.querySelectorAll('#task-list .ec-count')).map(function(e){return e.textContent;}),"
        "rows:Array.from(document.querySelectorAll('#task-list .et')).map(function(e){return e.dataset.state;}),"
        "pill:document.querySelector('#ai-exec-status .pill').textContent,"
        "checks:document.querySelectorAll('#task-card .checks li').length,"
        "result:document.querySelector('#task-card .res').textContent,"
        "errors:window.__winprepErrors||[]}",
    )
    report.check(
        "exec_finished",
        ok and finished.get("title") == "4 项任务全部完成" and finished.get("cats") == ["active", "done"]
        and finished.get("rows") == ["done_skipped", "done_skipped"]
        and finished.get("counts") == ["2 / 2", "2 / 2"] and finished.get("pill") == "4 / 4 已完成"
        and finished.get("checks") == 2 and finished.get("result", "").endswith("没有失败项")
        and not finished.get("errors"),
        finished,
    )

    # 7) 历史记录：列表 → 详情 → 返回
    click(window, '#task-card [data-act="open-history"]')
    ok = wait_for(window, "document.querySelectorAll('#history-rows .rr').length === 1")
    history = snapshot(
        window,
        "{listHidden:document.getElementById('history-list').hidden,"
        "rows:document.querySelectorAll('#history-rows .rr').length,"
        "goal:(document.querySelector('#history-rows .rr-goal')||{}).textContent||'',"
        "pill:(document.querySelector('#history-rows .rr .pill')||{}).textContent||'',"
        "chips:Array.from(document.querySelectorAll('#history-rows .rr .cc')).map(function(e){return e.dataset.state;}),"
        "meta:document.getElementById('history-meta').textContent,"
        "foot:document.querySelectorAll('#history-foot-actions button').length,"
        "errors:window.__winprepErrors||[]}",
    )
    report.check(
        "history_list",
        ok and not history.get("listHidden") and "任务清单 4 项" in history.get("goal", "")
        and history.get("pill") == "已完成" and history.get("chips") == ["ok", "ok"]
        and history.get("foot") == 1 and not history.get("errors"),
        history,
    )
    click(window, "#history-rows .rr")
    ok = wait_for(window, "!document.getElementById('history-detail').hidden")
    detail = snapshot(
        window,
        "{title:document.getElementById('detail-title').textContent,"
        "pill:document.querySelector('#detail-status .pill').textContent,"
        "events:document.querySelectorAll('#detail-feed .al').length,"
        "cats:document.querySelectorAll('#detail-cats .ec').length,"
        "info:document.querySelectorAll('#detail-info .kv').length,"
        "foot:Array.from(document.querySelectorAll('#history-foot-actions button')).map(function(b){return b.textContent.trim();}),"
        "errors:window.__winprepErrors||[]}",
    )
    report.check(
        "history_detail",
        ok and detail.get("title", "").endswith("的执行") and detail.get("pill") == "已完成"
        and detail.get("events", 0) >= 8 and detail.get("cats") == 2 and detail.get("info") == 5
        and detail.get("foot") == ["删除记录", "导出 Markdown", "返回历史记录"] and not detail.get("errors"),
        detail,
    )
    click(window, "#history-back-btn")
    wait_for(window, "!document.getElementById('history-list').hidden")

    # 8) 翻墙准备项：展开 / 收起
    click(window, "#history-back-exec")
    wait_for(window, "!document.getElementById('pane-exec').hidden")
    click(window, '#prep-strip [data-act="net-toggle"]')
    time.sleep(0.3)
    net = snapshot(
        window,
        "{open:!document.getElementById('net-card').hidden,"
        "title:(document.querySelector('#net-card .sc-title')||{}).textContent||'',"
        "rows:document.querySelectorAll('#net-card .todo li').length,"
        "total:(document.querySelector('#net-card .sc-total')||{}).textContent||'',"
        "stripButton:!!document.querySelector('#prep-strip [data-act=\"net-toggle\"]'),"
        "switch:!!document.querySelector('#ai-exec-csw .csw-box'),"
        "workHidden:document.querySelector('#pane-exec .work').hidden,"
        "actions:document.querySelectorAll('#net-card .sc-actions button').length}",
    )
    report.check(
        "net_card",
        net.get("open") and net.get("title") == "网络（翻墙）" and net.get("rows") == 3 and net.get("actions") == 2
        and net.get("total") == "AI 执行" and not net.get("stripButton") and net.get("workHidden")
        and net.get("switch"),
        net,
    )

    # 9) 连续执行开关：开启后检查到未完成 → 自动确认并执行；未通过时进入执行聚焦布局并停下
    click(window, '#net-card [data-act="net-toggle"]')
    wait_for(window, "!document.querySelector('#pane-exec .work').hidden")
    server.api.engine.pi = FakePi([done(), todo(), done(), done()], [exec_failed()])
    click(window, "#ai-exec-csw .csw-box")
    time.sleep(0.5)
    click(window, '#task-card [data-act="run-start"]')
    ok = wait_for(window, "document.querySelector('.app').dataset.exec === 'focus'", timeout=15)
    focus = snapshot(
        window,
        "{exec:document.querySelector('.app').dataset.exec,"
        "side:getComputedStyle(document.querySelector('.sidebar')).display,"
        "top:getComputedStyle(document.querySelector('.topbar')).display,"
        "hero:getComputedStyle(document.getElementById('ai-hero-exec')).display,"
        "tabs:getComputedStyle(document.querySelector('#view-ai > .tabs')).display,"
        "prep:getComputedStyle(document.getElementById('prep-strip')).display,"
        "foot:getComputedStyle(document.querySelector('#pane-exec > .footline')).display,"
        "cols:getComputedStyle(document.querySelector('#pane-exec .work')).gridTemplateColumns,"
        "border:getComputedStyle(document.getElementById('task-list')).borderTopColor,"
        "head:(document.querySelector('.tasks-head .panel-title')||{}).textContent||'',"
        "meta:(document.querySelector('.tasks-head .panel-meta')||{}).textContent||'',"
        "ctlHidden:document.getElementById('exec-runctl').hidden,"
        "ctlText:(document.getElementById('exec-runctl')||{}).textContent||'',"
        "auto:document.querySelector('#exec-runctl .csw-box').checked,"
        "ring:getComputedStyle(document.getElementById('tc-log')).boxShadow,"
        "pauseDisabled:document.querySelector('#exec-runctl [data-act=\"run-pause\"]').disabled,"
        "result:(document.querySelector('#tc-result .res')||{}).textContent||'',"
        "actions:Array.from(document.querySelectorAll('#tc-actions button')).map(function(b){return b.textContent;}),"
        "errors:window.__winprepErrors||[]}",
    )
    report.check(
        "exec_focus_failed",
        ok and focus.get("exec") == "focus"
        and focus.get("side") == "none" and focus.get("top") == "none" and focus.get("hero") == "none"
        and focus.get("tabs") == "none" and focus.get("prep") == "none" and focus.get("foot") == "none"
        and str(focus.get("cols", "")).startswith("400px")
        and focus.get("border") == "rgb(242, 181, 68)"
        and focus.get("head") == "任务进度" and focus.get("meta") == "1 / 4 已完成"
        and "rgb(242, 181, 68)" in focus.get("ring", "")
        and not focus.get("ctlHidden") and "连续执行" in focus.get("ctlText", "")
        and "本次执行" in focus.get("ctlText", "") and "暂停" in focus.get("ctlText", "")
        and "终止" in focus.get("ctlText", "") and focus.get("auto") and focus.get("pauseDisabled")
        and focus.get("result", "").startswith("未通过：拒绝访问")
        and focus.get("actions") == ["重试这一步", "跳过这一步"] and not focus.get("errors"),
        focus,
    )

    # 聚焦布局里关闭「连续执行」→ 跳过这一步 → 回到普通布局，开关同步为关闭
    click(window, "#exec-runctl .csw-box")
    time.sleep(0.5)
    click(window, '#task-card [data-act="run-skip"]')
    ok = wait_for(window, "document.querySelector('#task-card [data-act=\"run-start\"]')", timeout=10)
    after = snapshot(
        window,
        "{exec:document.querySelector('.app').dataset.exec||'',"
        "ctlHidden:document.getElementById('exec-runctl').hidden,"
        "auto:document.querySelector('#ai-exec-csw .csw-box').checked,"
        "errors:window.__winprepErrors||[]}",
    )
    report.check(
        "exec_focus_exit",
        ok and after.get("exec") == "" and after.get("ctlHidden") and not after.get("auto")
        and not after.get("errors"),
        after,
    )


def main() -> int:
    serve = None
    if "--serve" in sys.argv:
        serve = int(sys.argv[sys.argv.index("--serve") + 1])
    tmp = tempfile.TemporaryDirectory()
    base = Path(tmp.name)
    server = create_server(base, web_dir=ROOT / "web", api=build_api(base))

    if serve:
        print("UI_SMOKE_URL:", server.url, flush=True)
        try:
            time.sleep(serve)
        except KeyboardInterrupt:
            pass
        server.httpd.shutdown()
        server.httpd.server_close()
        return 0

    import webview

    window = webview.create_window(
        "WinPrep UI Smoke",
        url=server.url,
        width=1280,
        height=800,
        frameless=True,
        easy_drag=False,
        background_color="#101514",
    )
    server.window_controller.window = window
    report = Report()

    def runner():
        try:
            drive(window, server, report)
        except Exception as exc:  # 冒烟线程不能吞异常
            report.check("exception", False, str(exc))
        print("UI_SMOKE:", json.dumps(report.data, ensure_ascii=True), flush=True)
        print(
            "UI_SMOKE_RESULT:",
            "FAIL " + ",".join(report.failures) if report.failures else "PASS",
            flush=True,
        )
        time.sleep(0.2)
        try:
            window.destroy()
        except Exception:
            pass

    threading.Thread(target=runner, daemon=True).start()
    try:
        webview.start()
    finally:
        try:
            server.httpd.shutdown()
            server.httpd.server_close()
        except Exception:
            pass
    return 1 if report.failures else 0


if __name__ == "__main__":
    sys.exit(main())
