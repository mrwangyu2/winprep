// AI 执行 · 任务执行：pi Agent 按清单逐项执行
// 每一项：先只读检查 → 已完成则跳过；未完成则等用户点「执行这一步」→ 需要时确认 → 执行。
import { apiProxy } from "../api.js";
import { state, emit, on } from "../state.js";
import { $, patch, toast } from "../ui.js";
import { esc } from "../html.js";
import { ICONS } from "../icons.js";
import { refreshPiStatus } from "./shell.js";
import { stepCardHtml, todoHtml, checkRowHtml, resultHtml, checksHtml } from "./step-card.js";
import { timelineHtml, lineText, taskRowState, runPill, progressText } from "./run-parts.js";
import { enterNet, leaveNet, renderNet } from "./net-prep.js";

const ACTIONS = {
  "run-start": "run_start",
  "run-execute": "run_execute",
  "run-confirm": "run_confirm",
  "run-skip": "run_skip",
  "run-retry": "run_retry",
  "run-pause": "run_pause",
  "run-resume": "run_resume",
  "run-stop": "run_stop",
};
const TERMINAL = new Set(["idle", "finished", "stopped"]);

const HERO_SUB = "pi Agent 一次只做一项任务：先检查这一项是否已经完成，没完成才执行。";
const NET_SUB = "网络还没连通。pi Agent 装软件时要访问海外站点，先把翻墙配好；也可以先跳过。";

/** 当前任务卡的说明行（按运行状态）。 */
const LEADS = {
  checking: "pi Agent 正在只读检查这一项是否已经完成。",
  ready: "先检查这一项是否已经完成，没完成才执行。",
  confirming: "pi Agent 已经检查完，动手之前需要你确认。",
  executing: "pi Agent 正在执行这一项，下面的执行信息会实时更新。",
  failed: "pi Agent 执行这一项时没有成功，可以重试或跳过。",
  paused: "已暂停。继续时会从头重跑这一步。",
};

/** 页面底部提示（按运行状态）。 */
const FOOT = {
  confirming: "驳回后这一项记为已跳过，pi Agent 继续下一项",
  failed: "未通过的任务在重新执行时会再次检查；跳过后记为已跳过",
  running: "可以随时暂停或重新执行 · 已完成的任务会先检查再跳过",
  default: "可以随时重新执行 · 已完成的任务会先检查再跳过",
  net: "跳过也可以 · pi Agent 执行到需要联网的步骤时会停下来提醒你",
};

let pollTimer = null;
let polling = false;
let preview = { loaded: false, total: 0, cats: 0, errors: [], categories: [], tasks: [] };
let logState = { key: "", count: 0, lastSig: "" };

const lineSig = (line) => (line ? line.time + "|" + line.kind + "|" + line.text : "");

function finishedClock(snap) {
  const started = new Date(String(snap.started_at || "").replace(" ", "T"));
  if (isNaN(started.getTime())) return "";
  const end = new Date(started.getTime() + (snap.elapsed_ms || 0));
  const pad = (n) => String(n).padStart(2, "0");
  return pad(end.getHours()) + ":" + pad(end.getMinutes()) + ":" + pad(end.getSeconds());
}

/* ------------------------------------------------------------- 左侧任务列表 */
function taskRowHtml(task) {
  return (
    '<div class="et" data-state="' + esc(taskRowState(task.state)) + '"><span class="et-dot"></span>' +
    '<span class="et-title">' + esc(task.name) + '</span><span class="et-label"></span></div>'
  );
}

function taskListHtml(snap, focus = false) {
  const idle = snap.status === "idle";
  const cats = idle ? preview.categories : snap.categories || [];
  const tasks = idle ? preview.tasks : snap.tasks || [];
  if (!cats.length) {
    let text = "这次运行没有任务";
    if (idle) text = preview.loaded ? "任务清单里还没有勾选的任务" : "正在读取任务清单…";
    return '<div class="tasks-empty">' + esc(text) + "</div>";
  }
  let html = "";
  if (focus) {
    html +=
      '<div class="tasks-head"><div class="panel-head"><span class="panel-title">任务进度</span>' +
      '<span class="panel-meta">' + esc(progressText(snap.counts)) + "</span></div></div>";
  }
  let offset = 0;
  cats.forEach((cat, ci) => {
    // 当前类别展开；全部完成后保留第一个类别展开，方便回看每项的结果
    const expanded = cat.state === "active" || (snap.status === "finished" && ci === 0);
    html +=
      '<div class="ec" data-state="' + esc(expanded ? "active" : cat.state) + '"><span class="ec-chev"></span>' +
      '<span class="ec-title">' + esc(cat.title) + '</span><span class="ec-count">' + (cat.done || 0) +
      " / " + cat.total + "</span></div>";
    if (expanded) {
      html += '<div class="tasklist">' + tasks.slice(offset, offset + cat.total).map(taskRowHtml).join("") + "</div>";
    }
    offset += cat.total;
  });
  return html;
}

/* ------------------------------------------------------------- 右侧卡片：非运行中 */
function idleCardHtml() {
  const bad = preview.errors.length > 0;
  const result = bad
    ? resultHtml("任务清单格式有误，请先到「任务配置」修正：" + preview.errors[0], "fault")
    : resultHtml(
        preview.loaded
          ? "任务清单 " + preview.total + " 项 · " + preview.cats + " 个类别"
          : "正在读取任务清单…",
        ""
      );
  return stepCardHtml({
    step: "准备",
    total: "共 " + preview.total + " 项",
    title: "按任务清单逐项执行",
    lead: "pi Agent 先检查每一项是否已经完成：已完成的直接跳过，停在第一项没完成的任务上，等你点「执行这一步」。",
    detail: todoHtml(
      [
        { text: "逐项检查，已完成的标为「已完成 · 跳过」，不重复执行", tag: "幂等" },
        { text: "没完成的停下来等你；会改动系统时，执行前再确认一次", tag: "一步一步" },
        { text: "可以随时重新执行、暂停或终止，每次运行都留一条记录", tag: "可重复" },
      ],
      "执行方式"
    ),
    result,
    actions:
      '<button class="btn primary" data-act="run-start"' + (bad || !preview.total ? " disabled" : "") + ">" +
      ICONS.play + "开始执行</button>" +
      '<button class="btn ghost" data-act="go-config">编辑任务清单</button>',
  });
}

function doneCardHtml(snap) {
  const c = snap.counts || {};
  const total = c.total || 0;
  const failed = c.failed || 0;
  const skipped = c.skipped || 0;
  const allSkipped = total > 0 && c.executed === 0 && c.done === total;
  const at = finishedClock(snap);
  const detail = checksHtml(
    (snap.categories || []).map((cat) => [
      cat.title,
      cat.done + " / " + cat.total,
      cat.state === "done" ? "已完成" : "含跳过",
    ])
  );
  const retried = c.retried || 0;
  const retryNote = retried ? " · 重试后完成 " + retried + " 项" : "";
  let result;
  if (failed) result = resultHtml("最近一次执行 " + at + " · " + failed + " 项未通过" + retryNote, "fault");
  else if (skipped) result = resultHtml("最近一次执行 " + at + " · " + skipped + " 项被跳过或驳回" + retryNote);
  else result = resultHtml("最近一次执行 " + at + " · 没有失败项" + retryNote, "ok");
  return stepCardHtml({
    step: "完成",
    total: "共 " + total + " 项",
    title: allSkipped ? total + " 项任务都已完成 · 本次全部跳过" : total + " 项任务全部完成",
    lead: "每一项都先检查再执行，结果已经记下来。",
    detail,
    result,
    actions:
      '<button class="btn primary" data-act="run-start">' + ICONS.refresh + "重新执行</button>" +
      '<button class="btn ghost" data-act="open-history">历史记录</button>',
  });
}

function stoppedCardHtml(snap) {
  const c = snap.counts || {};
  return stepCardHtml({
    step: "已终止",
    total: "共 " + (c.total || 0) + " 项",
    title: "运行已终止",
    lead: "这次运行被终止了。已经处理的任务和执行信息都记在历史记录里，可以随时重新执行。",
    result: resultHtml("已终止 · 记录已保存"),
    actions:
      '<button class="btn primary" data-act="run-start">' + ICONS.refresh + "重新执行</button>" +
      '<button class="btn ghost" data-act="open-history">历史记录</button>',
  });
}

/* ------------------------------------------------------------- 右侧卡片：当前任务 */
function skeletonHtml(cur, total, rerun) {
  return (
    '<section class="sc">' +
    '<div class="sc-body">' +
    '<div class="sc-head"><span class="sc-step">' +
    esc(rerun && cur.skipped_before ? "重新执行" : "第 " + cur.index + " 项") +
    '</span><span class="sc-total">共 ' + total + " 项 · " + esc(cur.category) + "</span></div>" +
    '<div class="sc-title">' + esc(cur.name) + "</div>" +
    '<div class="sc-lead" id="tc-lead"></div>' +
    '<div class="sc-detail">' +
    '<div id="tc-skip"></div><div id="tc-check"></div><div id="tc-plan"></div>' +
    '<div class="xl" id="tc-log" hidden>' +
    '<div class="xl-head"><span class="xl-title">pi Agent 执行信息</span>' +
    '<span class="xl-right"><button class="xl-copy" id="tc-copy" data-act="copy-log" ' +
    'title="复制全部执行信息">复制</button>' +
    '<span class="xl-live" id="tc-live"><span class="xl-dot"></span><span id="tc-live-text"></span></span></span></div>' +
    '<div class="xl-lines" id="tc-lines"></div>' +
    "</div></div>" +
    '<div class="sc-result" id="tc-result"></div>' +
    "</div>" +
    '<div class="xl-foot" id="tc-foot"></div>' +
    '<div class="sc-actions" id="tc-actions"></div>' +
    "</section>"
  );
}

function checkRowHtmlFor(cur) {
  const c = cur.check || {};
  const text = c.text || "—";
  if (c.state === "running") return checkRowHtml({ tag: "先检查", text, res: "正在检查…", cls: "running" });
  if (!c.parsed) return checkRowHtml({ tag: "先检查", text, res: "结果无法解析", cls: "fault" });
  return checkRowHtml({ tag: "先检查", text, res: c.detail ? "未完成 · " + c.detail : "未完成", cls: "fault" });
}

function confirmBarHtml(confirm) {
  return (
    '<div class="cfbar"><span class="cf-ic">' + ICONS.warn + "</span>" +
    '<div class="cf-text"><b>需要你的确认</b><span>' + esc(confirm.summary) + "</span></div>" +
    '<button class="btn primary sm" data-act="run-confirm" data-arg="1">允许继续</button>' +
    '<button class="btn secondary sm" data-act="run-confirm" data-arg="0">驳回</button></div>'
  );
}

function actionsHtmlFor(status) {
  if (status === "ready") {
    return (
      '<button class="btn primary" data-act="run-execute">' + ICONS.play + "执行这一步</button>" +
      '<button class="btn ghost" data-act="run-skip">跳过这一步</button>'
    );
  }
  if (status === "failed") {
    return (
      '<button class="btn primary" data-act="run-retry">' + ICONS.refresh + "重试这一步</button>" +
      '<button class="btn ghost" data-act="run-skip">跳过这一步</button>'
    );
  }
  if (status === "paused") {
    return (
      '<button class="btn primary" data-act="run-resume">' + ICONS.play + "继续</button>" +
      '<button class="btn ghost" data-act="run-skip">跳过这一步</button>' +
      '<button class="btn danger" data-act="run-stop">' + ICONS.stop + "终止本次运行</button>"
    );
  }
  return "";
}

function resultHtmlFor(status, cur) {
  if (status === "ready") return resultHtml("还没有执行 · pi Agent 只在你点「执行这一步」后才动手");
  if (status === "failed") {
    const reason = cur.failure || "执行失败";
    let hint = "";
    if (/长时间没有输出|超时|timed out/.test(reason)) {
      hint += " · 命令可能还在后台运行，稍等片刻后重试";
    }
    if (/管理员/.test(reason)) {
      hint += " · 以管理员身份运行 WinPrep 后可以重试";
    }
    return resultHtml("未通过：" + reason + hint, "fault");
  }
  if (status === "paused") return resultHtml("已暂停 · 继续时会从头重跑这一步");
  return "";
}

function liveText(status, cur, total) {
  switch (status) {
    case "checking":
      return "正在检查 · " + cur.elapsed;
    case "ready":
      return "检查完成 · " + cur.elapsed;
    case "confirming":
      return "等待确认 · " + cur.elapsed;
    case "executing":
      return "正在执行 · 第 " + cur.index + " / " + total + " 个 · " + cur.elapsed;
    case "paused":
      return "已暂停";
    case "failed":
      return "未通过";
    default:
      return "";
  }
}

function renderLog(cur) {
  const box = $("#tc-lines");
  if (!box) return;
  const lines = cur.log || [];
  const stick = box.scrollHeight - box.scrollTop - box.clientHeight < 24;
  const same =
    logState.key === cur.key &&
    lines.length >= logState.count &&
    (logState.count === 0 || lineSig(lines[logState.count - 1]) === logState.lastSig);
  if (!same) {
    box.innerHTML = timelineHtml(lines);
    logState = { key: cur.key, count: lines.length, lastSig: lineSig(lines[lines.length - 1]) };
    box.scrollTop = box.scrollHeight;
    return;
  }
  if (lines.length > logState.count) {
    box.insertAdjacentHTML("beforeend", timelineHtml(lines.slice(logState.count)));
    logState.count = lines.length;
    logState.lastSig = lineSig(lines[lines.length - 1]);
    if (stick) box.scrollTop = box.scrollHeight;
  }
}

/** 「连续执行」开关（页头右侧与聚焦布局的卡片右上角共用）。 */
function autoSwitchHtml(checked) {
  return (
    '<label class="csw"><input type="checkbox" class="csw-box" role="switch"' + (checked ? " checked" : "") +
    '><span class="csw-text"><span class="csw-label">连续执行</span></span></label>'
  );
}

function runctlHtml(snap) {
  const canPause = ["checking", "confirming", "executing"].includes(snap.status);
  const canStop = !TERMINAL.has(snap.status);
  return (
    autoSwitchHtml(!!snap.continuous) +
    '<span class="runctl-sep"></span><span class="runctl-tag">本次执行</span>' +
    '<button class="btn ghost sm" data-act="run-pause"' + (canPause ? "" : " disabled") + ">" + ICONS.pause + "暂停</button>" +
    (canStop ? '<button class="btn danger sm" data-act="run-stop">' + ICONS.stop + "终止</button>" : "")
  );
}

function renderCurrentCard(snap) {
  const host = $("#task-card");
  const cur = snap.current;
  const total = (snap.counts && snap.counts.total) || 0;

  if (!cur) {
    const kind = snap.status === "finished" ? "done" : snap.status === "stopped" ? "stopped" : "idle";
    const sig =
      kind === "idle"
        ? "idle:" + preview.loaded + ":" + preview.total + ":" + preview.cats + ":" + (preview.errors[0] || "")
        : kind + ":" + snap.id;
    if (host.dataset.sig !== sig) {
      host.dataset.sig = sig;
      host.innerHTML =
        kind === "done" ? doneCardHtml(snap) : kind === "stopped" ? stoppedCardHtml(snap) : idleCardHtml();
    }
    return;
  }

  const sig = snap.id + "|" + cur.key;
  if (host.dataset.sig !== sig) {
    host.dataset.sig = sig;
    host.innerHTML = skeletonHtml(cur, total, snap.rerun);
    logState = { key: "", count: 0, lastSig: "" };
  }

  const status = snap.status;
  patch($("#tc-lead"), esc(LEADS[status] || ""));
  patch(
    $("#tc-skip"),
    cur.skipped_before
      ? '<div class="skip"><span class="skip-tag">已跳过</span><span class="skip-text">先检查了前 ' +
        cur.skipped_before + " 项，都已完成，没有重复执行</span></div>"
      : ""
  );
  patch($("#tc-check"), checkRowHtmlFor(cur));

  // 执行前显示「这一步会做」；点了「执行这一步」之后由「pi Agent 执行信息」面板接替
  const plan = $("#tc-plan");
  plan.hidden = status !== "ready";
  patch(plan, status === "ready" ? todoHtml(cur.plan || []) : "");

  const log = $("#tc-log");
  log.hidden = status === "ready";
  if (!log.hidden) {
    renderLog(cur);
    const live = $("#tc-live");
    live.className = "xl-live" + (status === "paused" ? " idle" : status === "failed" ? " fault" : "");
    $("#tc-live-text").textContent = liveText(status, cur, total);
  }
  patch($("#tc-foot"), status === "confirming" && cur.confirm ? confirmBarHtml(cur.confirm) : "");
  patch($("#tc-result"), resultHtmlFor(status, cur));
  patch($("#tc-actions"), actionsHtmlFor(status));
}

/* ------------------------------------------------------------- 整页渲染 */
export function renderExecFoot() {
  const status = (state.run || {}).status;
  let text = FOOT.default;
  if (state.netOpen) text = FOOT.net;
  else if (status === "confirming") text = FOOT.confirming;
  else if (status === "failed") text = FOOT.failed;
  else if (status === "checking" || status === "executing" || status === "paused") text = FOOT.running;
  $("#exec-foot-text").textContent = text;
  $("#exec-history-link").hidden = !!state.netOpen;
}

export function renderRun() {
  const snap = state.run;
  if (!snap) return;
  refreshPiStatus();

  // 任务未通过时使用执行聚焦布局（隐藏侧栏、顶栏、页头、标签、准备条与页脚）
  const focus =
    snap.status === "failed" &&
    state.aiPage === "main" &&
    state.aiTab === "exec" &&
    !state.netOpen;
  const app = document.querySelector(".app");
  if (app) app.dataset.exec = focus ? "focus" : "";

  const base = runPill(snap, snap.status === "idle" ? preview.total : 0);
  let pill = base;
  let sub = HERO_SUB;
  if (state.netOpen) {
    const ready = !!(state.setup && state.setup.all_done);
    pill = { cls: ready ? "ok" : "pending", label: ready ? "pi Agent 已就绪" : "pi Agent 未就绪", pause: base.pause };
    sub =
      state.net && state.net.ok
        ? "网络已经连通。pi Agent 装软件时可以访问海外站点。"
        : NET_SUB;
  }
  patch($("#ai-exec-pill"), '<span class="pill ' + pill.cls + '">' + esc(pill.label) + "</span>");
  patch($("#ai-exec-csw"), autoSwitchHtml(!!snap.continuous));
  $("#ai-exec-pause").hidden = !pill.pause;
  $("#ai-exec-sub").textContent = sub;
  patch($("#task-list"), taskListHtml(snap, focus));
  const ctl = $("#exec-runctl");
  if (ctl) {
    ctl.hidden = !focus;
    patch(ctl, focus ? runctlHtml(snap) : "");
  }
  renderCurrentCard(snap);
  renderExecFoot();
}

/* ------------------------------------------------------------- 轮询与动作 */
function stopPolling() {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = null;
}

function ensurePolling() {
  const active = !!state.run && !TERMINAL.has(state.run.status);
  if (active && !pollTimer) pollTimer = setInterval(poll, 500);
  else if (!active) stopPolling();
}

function applySnapshot(snap) {
  const before = state.run;
  state.run = snap;
  renderRun();
  ensurePolling();
  if (before && before.id === snap.id && before.status !== snap.status && TERMINAL.has(snap.status) && snap.status !== "idle") {
    const c = snap.counts || {};
    toast(
      snap.status === "stopped"
        ? "运行已终止 · 记录已保存"
        : "本次运行结束 · 完成 " + (c.done || 0) + " · 跳过 " + (c.skipped || 0) + " · 记录已保存",
      "ok"
    );
    emit("run:finished", snap);
  }
}

async function poll() {
  if (polling) return;
  polling = true;
  try {
    applySnapshot(await apiProxy.run_state());
  } catch (e) {
    /* 本地服务偶发失败：下一轮再试 */
  } finally {
    polling = false;
  }
}

/** 调用一个运行接口并应用返回的快照；失败时提示，并按后端状态重绘（开关会弹回原状）。 */
async function call(method, label, arg) {
  try {
    // 不传多余的参数：接口按位置接收，多的 null 会被后端拒绝
    const res = arg === undefined ? await apiProxy[method]() : await apiProxy[method](arg);
    if (res && res.state) state.run = res.state;
    if (res && !res.ok && res.message) toast(res.message, "bad");
  } catch (e) {
    window.__winprepErrors.push("run:" + label + ": " + e.message);
    toast("操作失败：" + e.message, "bad");
  }
  renderRun();
  ensurePolling();
}

function act(name, arg) {
  const method = ACTIONS[name];
  if (method) call(method, name, arg);
}

function buildPreview(parsed) {
  const categories = [];
  const tasks = [];
  let index = 0;
  (parsed.categories || []).forEach((cat, ci) => {
    const rows = [];
    (cat.tasks || []).forEach((task, ti) => {
      if (!task.checked) return;
      index += 1;
      const key = "c" + ci + "t" + ti;
      rows.push(key);
      tasks.push({ key, index, category: cat.title, name: task.name, state: "pending" });
    });
    if (rows.length) {
      categories.push({
        title: cat.title,
        total: rows.length,
        done: 0,
        state: categories.length === 0 ? "active" : "pending",
      });
    }
  });
  return { loaded: true, total: tasks.length, cats: categories.length, errors: parsed.errors || [], categories, tasks };
}

function loadPreview() {
  apiProxy
    .get_tasks_md()
    .then((res) => apiProxy.parse_tasks(res.content))
    .then((parsed) => {
      preview = buildPreview(parsed);
      if (state.run && state.run.status === "idle") renderRun();
    })
    .catch((e) => {
      preview = { loaded: true, total: 0, cats: 0, errors: ["读取任务清单失败：" + e.message], categories: [], tasks: [] };
      if (state.run && state.run.status === "idle") renderRun();
    });
}

/** 把当前任务的执行信息（整段时间线）复制到剪贴板。 */
async function copyLog() {
  const cur = (state.run && state.run.current) || null;
  const lines = (cur && cur.log) || [];
  const text = lines.map(lineText).join("\n");
  if (!text) {
    toast("还没有可复制的执行信息");
    return;
  }
  let ok = false;
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
      ok = true;
    }
  } catch (e) {
    /* 退回到选区复制 */
  }
  if (!ok) {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.cssText = "position:fixed;left:-9999px;top:0;opacity:0";
    document.body.appendChild(area);
    area.select();
    try {
      ok = document.execCommand("copy");
    } catch (e) {
      ok = false;
    }
    area.remove();
  }
  if (!ok) {
    toast("复制失败 · 请用鼠标选中文字后按 Ctrl+C", "bad");
    return;
  }
  toast("已复制 " + lines.length + " 行执行信息", "ok");
  const btn = $("#tc-copy");
  if (btn) {
    btn.textContent = "已复制";
    setTimeout(() => {
      if (document.body.contains(btn)) btn.textContent = "复制";
    }, 1200);
  }
}

export function bindRunEvents() {
  const onClick = (e) => {
    const btn = e.target.closest("[data-act]");
    if (!btn) return;
    const name = btn.dataset.act;
    if (name === "open-history") emit("history:open");
    else if (name === "go-config") emit("ai:config");
    else if (name === "copy-log") copyLog();
    else if (name === "run-confirm") act(name, btn.dataset.arg === "1");
    else act(name);
  };
  $("#task-card").addEventListener("click", onClick);
  $("#ai-exec-status").addEventListener("click", onClick); // 页面右上角的「暂停」
  $("#exec-runctl").addEventListener("click", onClick); // 聚焦布局卡片右上角的操作
  const onChange = (e) => {
    if (e.target && e.target.classList && e.target.classList.contains("csw-box")) {
      call("run_continuous", "continuous", !!e.target.checked);
    }
  };
  $("#ai-exec-status").addEventListener("change", onChange);
  $("#exec-runctl").addEventListener("change", onChange);
  on("net:changed", renderExecFoot);
}

/** 进入任务执行页：读取运行状态、任务清单预览与准备项。 */
export function enterExec() {
  renderRun();
  renderNet();
  enterNet();
  loadPreview();
  apiProxy
    .run_state()
    .then((snap) => {
      state.run = snap;
      renderRun();
      ensurePolling();
    })
    .catch((e) => toast("读取运行状态失败：" + e.message, "bad"));
  ensurePolling();
}

export function leaveExec() {
  const app = document.querySelector(".app");
  if (app) app.dataset.exec = "";
  const ctl = $("#exec-runctl");
  if (ctl) {
    ctl.hidden = true;
    patch(ctl, "");
  }
  leaveNet();
}
