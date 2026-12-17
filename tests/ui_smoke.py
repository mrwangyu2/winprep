"""可选的前端冒烟脚本（需要桌面环境，会短暂打开窗口后自动关闭）。

用法：
    python tests/ui_smoke.py
"""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
from pathlib import Path

import webview

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import create_server  # noqa: E402
from winprep.api import Api  # noqa: E402
from winprep.history import HistoryStore  # noqa: E402

GOAL = "按清单清理预装应用与卸载残留，按本机已装软件安装常用应用，配置开发环境并优化系统。"


def js_eval(window, code: str):
    try:
        res = window.evaluate_js(code)
        return res
    except Exception as exc:
        return f"EVAL_ERROR: {exc}"


def seed_history(data_dir: Path) -> None:
    """写入两条历史记录（一条含驳回、一条已完成），供列表与详情检查使用。"""
    store = HistoryStore(data_dir)
    store.save(
        {
            "id": "20261216162033000000",
            "started_at": "2026-12-16 16:20:33",
            "finished_at": "2026-12-16 16:24:43",
            "duration_ms": 250000,
            "goal": GOAL,
            "status": "done",
            "result": "rejected",
            "counts": {"categories": 3, "tasks": 28},
            "categories": [
                {"title": "卸载清理", "count_checked": 8, "count_total": 8, "state": "done", "meta": "已完成"},
                {"title": "常用应用及配置", "count_checked": 9, "count_total": 10, "state": "skipped", "meta": "已驳回 · 已跳过"},
                {"title": "系统优化", "count_checked": 11, "count_total": 12, "state": "done", "meta": "已完成"},
            ],
            "events": [
                {"time": "16:20:33", "kind": "plan", "text": "解析目标：卸载清理 / 常用应用及配置 / 系统优化，共 3 类"},
                {"time": "16:20:38", "kind": "ask", "text": "需要确认：卸载 27 个预装应用，是否允许？"},
                {"time": "16:23:10", "kind": "info", "text": "已驳回：跳过「常用应用及配置」"},
            ],
        }
    )
    store.save(
        {
            "id": "20261217103102000000",
            "started_at": "2026-12-17 10:31:02",
            "finished_at": "2026-12-17 10:37:53",
            "duration_ms": 411000,
            "goal": GOAL,
            "status": "done",
            "result": "completed",
            "counts": {"categories": 3, "tasks": 28},
            "categories": [
                {"title": "卸载清理", "count_checked": 8, "count_total": 8, "state": "done", "meta": "已完成"},
                {"title": "常用应用及配置", "count_checked": 9, "count_total": 10, "state": "done", "meta": "已完成"},
                {"title": "系统优化", "count_checked": 11, "count_total": 12, "state": "done", "meta": "已完成"},
            ],
            "events": [
                {"time": "10:31:02", "kind": "plan", "text": "解析目标：卸载清理 / 常用应用及配置 / 系统优化，共 3 类"},
                {"time": "10:37:53", "kind": "ok", "text": "全部任务已处理完毕 · 结果已记录"},
            ],
        }
    )


def main() -> None:
    tmp = tempfile.TemporaryDirectory()
    api = Api(Path(tmp.name))
    seed_history(Path(tmp.name) / "data")  # Api 的数据目录是 <base>/data
    server = create_server(Path(tmp.name), web_dir=ROOT / "web", api=api)
    api, httpd, url = server.api, server.httpd, server.url
    window = webview.create_window(
        "WinPrep UI Smoke",
        url=url,
        width=1280,
        height=800,
        frameless=True,
        easy_drag=False,
        background_color="#101514",
    )
    server.window_controller.window = window

    def runner():
        deadline = time.time() + 12
        while time.time() < deadline and server.diagnostics.info is None:
            time.sleep(0.2)
        report = {"boot": server.diagnostics.info}

        # 0) 标题与作者信息
        report["title"] = js_eval(
            window,
            "(function(){var a=document.querySelector('.wb-author');if(!a)return 'no .wb-author';"
            "var r=a.getBoundingClientRect(),w=document.querySelector('.wb-right').getBoundingClientRect();"
            "return JSON.stringify({doc:document.title,author:a.textContent,left:Math.round(r.left),"
            "right:Math.round(r.right),gapToButtons:Math.round(w.left-r.right),"
            "subWidth:Math.round(document.querySelector('.wb-sub').getBoundingClientRect().width)});})()",
        )

        # 1) 基本配置
        js_eval(window, "document.querySelector('.nav-item[data-view=\"basic\"]').click()")
        time.sleep(2.5)
        report["basic"] = js_eval(
            window,
            "(function(){return JSON.stringify({hidden:document.getElementById('view-basic').hidden,"
            "rows:document.querySelectorAll('#view-basic .cr').length,"
            "netCount:document.getElementById('net-count').textContent,"
            "aiCount:document.getElementById('ai-count').textContent,"
            "errors:window.__winprepErrors||[]});})()",
        )

        # 2) AI 任务（Markdown 编辑器）
        js_eval(window, "document.querySelector('.nav-item[data-view=\"aitasks\"]').click()")
        time.sleep(1.2)
        report["aitasks"] = js_eval(
            window,
            "(function(){return JSON.stringify({hidden:document.getElementById('view-aitasks').hidden,"
            "mdLen:(document.getElementById('ed-input').value||'').length,"
            "gutter:document.getElementById('ed-gutter-inner').children.length,"
            "hlLines:document.getElementById('ed-hl-inner').children.length,"
            "stat:document.getElementById('ps-cat').textContent+'|'+document.getElementById('ps-sel').textContent+'|'+document.getElementById('ps-exc').textContent,"
            "errors:window.__winprepErrors||[]});})()",
        )

        # 2b) AI 任务 → 模型连接标签
        js_eval(window, "document.getElementById('ai-tab-model').click()")
        time.sleep(0.6)
        report["model_tab"] = js_eval(
            window,
            "(function(){var k=document.getElementById('model-api-key');return JSON.stringify({paneModelHidden:document.getElementById('pane-model').hidden,"
            "paneTasksHidden:document.getElementById('pane-tasks').hidden,"
            "heroModelHidden:document.getElementById('ai-hero-model').hidden,"
            "heroTasksHidden:document.getElementById('ai-hero-tasks').hidden,"
            "heroTitle:document.querySelector('#ai-hero-model h1').textContent,"
            "baseUrl:document.getElementById('model-base-url').value,"
            "apiName:document.getElementById('model-api-name').value,"
            "keyType:k.type,keyReadOnly:k.readOnly,keyShown:k.value,"
            "connPillHidden:document.getElementById('model-conn-pill').hidden,"
            "previewMasked:document.getElementById('pv-api-key').textContent,"
            "errors:window.__winprepErrors||[]});})()",
        )
        # 2c) API Key：点眼睛显示真实 Key → 改成新值并保存 → 回到掩码（保存的是新 Key，不是掩码）
        js_eval(window, "document.getElementById('model-eye').click()")
        time.sleep(0.2)
        report["model_eye"] = js_eval(
            window,
            "(function(){var k=document.getElementById('model-api-key');return JSON.stringify({type:k.type,readOnly:k.readOnly,"
            "len:k.value.length,preview:document.getElementById('pv-api-key').textContent});})()",
        )
        # 再点一次眼睛应当隐藏：模拟真实点击顺序（按下 → 输入框失焦 → click）
        report["model_eye_hide"] = js_eval(
            window,
            "(function(){var eye=document.getElementById('model-eye'),k=document.getElementById('model-api-key');"
            "eye.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}));k.blur();eye.click();"
            "return JSON.stringify({readOnly:k.readOnly,shown:k.value,focused:document.activeElement===k});})()",
        )
        js_eval(window, "document.getElementById('model-eye').click()")
        time.sleep(0.2)
        js_eval(
            window,
            "(function(){var k=document.getElementById('model-api-key');k.value='ABCD1234567890XYZ';"
            "k.dispatchEvent(new Event('input',{bubbles:true}));document.getElementById('model-save-btn').click();})()",
        )
        time.sleep(0.8)
        report["model_saved"] = js_eval(
            window,
            "(function(){var k=document.getElementById('model-api-key');return JSON.stringify({readOnly:k.readOnly,shown:k.value,"
            "preview:document.getElementById('pv-api-key').textContent,testTitle:document.getElementById('model-test-title').textContent,"
            "errors:window.__winprepErrors||[]});})()",
        )
        js_eval(window, "document.getElementById('ai-tab-tasks').click()")
        time.sleep(0.3)

        # 3) pi Agent 执行：打开执行页不会自动开跑（待开始）
        js_eval(window, "document.querySelector('.nav-item[data-view=\"agent\"]').click()")
        time.sleep(1.0)
        report["agent_idle"] = js_eval(
            window,
            "(function(){return JSON.stringify({status:document.getElementById('agent-status-pill').textContent,"
            "goal:document.getElementById('agent-goal-text').textContent,"
            "events:document.querySelectorAll('#agent-feed .al').length,"
            "tasks:document.querySelectorAll('#agent-tasks .qi').length,"
            "confirmTitle:(document.querySelector('#agent-confirm-slot .cf-title')||{}).textContent||null,"
            "errors:window.__winprepErrors||[]});})()",
        )
        # 从首页「交给 pi Agent」开始一次运行
        js_eval(window, "document.querySelector('.nav-item[data-view=\"home\"]').click()")
        time.sleep(0.5)
        js_eval(window, "document.getElementById('home-send').click()")
        time.sleep(3.2)
        report["agent_waiting"] = js_eval(
            window,
            "(function(){return JSON.stringify({hidden:document.getElementById('view-agent').hidden,"
            "status:document.getElementById('agent-status-pill').textContent,"
            "events:document.querySelectorAll('#agent-feed .al').length,"
            "tasks:document.querySelectorAll('#agent-tasks .qi').length,"
            "confirmTitle:(document.querySelector('#agent-confirm-slot .cf-title')||{}).textContent||null,"
            "goalSub:document.getElementById('agent-goal-sub').textContent,"
            "errors:window.__winprepErrors||[]});})()",
        )
        # 点击「允许继续」
        js_eval(window, "window.__cfBtn = document.querySelector('[data-confirm=\"allow\"]')")
        time.sleep(1.2)  # 跨过两次轮询：确认卡片不应被重建
        report["agent_confirm_stable"] = js_eval(
            window,
            "(function(){var b=document.querySelector('[data-confirm=\"allow\"]');"
            "return JSON.stringify({same:!!b && b===window.__cfBtn,disabled:b?b.disabled:null});})()",
        )
        js_eval(window, "(document.querySelector('[data-confirm=\"allow\"]')||{click:function(){}}).click()")
        time.sleep(1.0)
        report["agent_after_allow"] = js_eval(
            window,
            "(function(){return JSON.stringify({status:document.getElementById('agent-status-pill').textContent,"
            "events:document.querySelectorAll('#agent-feed .al').length,"
            "errors:window.__winprepErrors||[]});})()",
        )

        # 4) 执行 · 历史记录（列表 → 筛选 → 详情 → 返回）
        js_eval(window, "document.getElementById('agent-tab-history').click()")
        time.sleep(0.8)
        report["history_list"] = js_eval(
            window,
            "(function(){return JSON.stringify({tabActive:document.getElementById('agent-tab-history').classList.contains('active'),"
            "paneRunHidden:document.getElementById('pane-run').hidden,"
            "paneHistoryHidden:document.getElementById('pane-history').hidden,"
            "heroListHidden:document.getElementById('agent-hero-list').hidden,"
            "rows:document.querySelectorAll('#history-rows .rr').length,"
            "filters:document.querySelectorAll('#history-filters .filter').length,"
            "firstDate:(document.querySelector('#history-rows .rr .rr-time b')||{}).textContent||null,"
            "firstPill:(document.querySelector('#history-rows .rr .pill')||{}).textContent||null,"
            "firstChips:Array.from(document.querySelectorAll('#history-rows .rr:first-child .cc')).map(function(e){return e.dataset.state;}),"
            "count:document.getElementById('agent-history-count').textContent,"
            "footButtons:document.querySelectorAll('#history-foot-actions button').length,"
            "errors:window.__winprepErrors||[]});})()",
        )
        js_eval(window, "(document.querySelector('#history-filters [data-filter=\"rejected\"]')||{click:function(){}}).click()")
        time.sleep(0.3)
        report["history_filtered"] = js_eval(
            window,
            "(function(){return JSON.stringify({rows:document.querySelectorAll('#history-rows .rr').length,"
            "meta:document.getElementById('history-meta').textContent,"
            "errors:window.__winprepErrors||[]});})()",
        )
        js_eval(window, "document.getElementById('history-filters').querySelector('[data-filter=\"all\"]').click()")
        time.sleep(0.2)
        js_eval(window, "(document.querySelector('#history-rows .rr')||{click:function(){}}).click()")
        time.sleep(0.8)
        report["history_detail"] = js_eval(
            window,
            "(function(){return JSON.stringify({detailHidden:document.getElementById('history-detail').hidden,"
            "listHidden:document.getElementById('history-list').hidden,"
            "heroDetailHidden:document.getElementById('agent-hero-detail').hidden,"
            "title:document.getElementById('history-detail-title').textContent,"
            "pill:document.getElementById('history-detail-pill').textContent,"
            "events:document.querySelectorAll('#history-feed .al').length,"
            "tasks:document.querySelectorAll('#history-tasks .qi').length,"
            "infoRows:document.querySelectorAll('#history-info .p-row').length,"
            "footButtons:document.querySelectorAll('#history-foot-actions button').length,"
            "errors:window.__winprepErrors||[]});})()",
        )
        js_eval(window, "document.getElementById('history-back-link').click()")
        time.sleep(0.3)
        report["history_back"] = js_eval(
            window,
            "(function(){return JSON.stringify({detailHidden:document.getElementById('history-detail').hidden,"
            "listHidden:document.getElementById('history-list').hidden,"
            "rows:document.querySelectorAll('#history-rows .rr').length,"
            "errors:window.__winprepErrors||[]});})()",
        )

        print("UI_SMOKE:", json.dumps(report, ensure_ascii=True), flush=True)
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
            httpd.shutdown()
            httpd.server_close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
