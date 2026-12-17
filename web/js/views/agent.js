// 本次执行视图：pi Agent 执行状态、时间线、任务队列、确认卡片与轮询
import { apiProxy } from "../api.js";
import { state, emit } from "../state.js";
import { $, toast } from "../ui.js";
import { esc } from "../html.js";
import { ICONS } from "../icons.js";
import { navigate } from "../router.js";
import { queueHtml, timelineHtml } from "./run-parts.js";

const AGENT_STATUS = {
  running: { cls: "active", label: "执行中" },
  waiting_confirm: { cls: "active", label: "执行中 · 等待确认" },
  paused: { cls: "active", label: "已暂停" },
  done: { cls: "ok", label: "已完成" },
  stopped: { cls: "skipped", label: "已终止" },
  idle: { cls: "pending", label: "待开始" },
};

const TERMINAL = ["done", "stopped"];

let pollTimer = null;
let runActive = false;

export function agentTitle(goal) {
  if (!goal) return "执行 AI 任务";
  if (goal.includes("清理") && (goal.includes("安装") || goal.includes("应用"))) return "执行系统清理与应用安装";
  if (goal.includes("卸载") || goal.includes("清理")) return "执行系统清理";
  if (goal.includes("安装")) return "安装并配置常用应用";
  if (goal.includes("优化")) return "执行系统优化";
  return "执行 AI 任务";
}

function renderGoal(snap) {
  const idle = snap.status === "idle";
  $("#agent-goal-meta").textContent = idle ? "尚未开始" : "来自你的输入 · " + (snap.started_at || "--:--:--");
  $("#agent-goal-text").textContent = idle
    ? "还没有运行 · 在首页写下目标并点「交给 pi Agent」开始"
    : snap.goal || "—";
  const catsCount = (snap.counts && snap.counts.categories) || 0;
  const tasksCount = (snap.counts && snap.counts.tasks) || 0;
  const totalCount = snap.totals && snap.totals.tasks != null ? snap.totals.tasks : tasksCount;
  $("#agent-goal-sub").innerHTML = idle
    ? ""
    : "<span><i></i>" + catsCount + " 个类别</span><span><i></i>" + tasksCount + " / " + totalCount +
      " 项待执行</span><span><i></i>自动规划</span>";
  $("#agent-start-meta").textContent = idle ? "pi Agent · 尚未开始" : "pi Agent · " + (snap.started_at || "--:--:--") + " 开始";
}

function renderTimeline(snap, status) {
  const events = snap.events || [];
  const feed = $("#agent-feed");
  let tail = "";
  if (status === "waiting_confirm") {
    tail = '<div class="waiting"><i></i><span>等待你的确认后继续执行 …</span></div>';
  } else if (status === "running") {
    tail = '<div class="waiting"><i></i><span>执行中 …</span></div>';
  } else if (status === "paused") {
    tail = '<div class="waiting paused"><i></i><span>已暂停 · 点击「继续执行」恢复</span></div>';
  } else if (status === "done") {
    tail = '<div class="waiting done"><i></i><span>全部任务已处理完毕</span></div>';
  } else if (status === "stopped") {
    tail = '<div class="waiting paused"><i></i><span>任务已终止</span></div>';
  } else if (status === "idle") {
    tail = '<div class="waiting paused"><i></i><span>还没有运行 · 回首页下达目标后开始</span></div>';
  }
  const feedHtml = timelineHtml(events) + tail;
  // 只在内容变化时重绘，避免滚动位置抖动
  if (feed.dataset.sig !== feedHtml) {
    feed.innerHTML = feedHtml;
    feed.dataset.sig = feedHtml;
    if (events.length > state.agentEventsSeen) feed.scrollTop = feed.scrollHeight;
  }
  state.agentEventsSeen = events.length;
}

function renderTaskList(snap) {
  const cats = snap.categories || [];
  const tasksEl = $("#agent-tasks");
  if (!cats.length) {
    tasksEl.innerHTML = snap.status === "idle"
      ? '<li class="cf-empty">开始运行后，这里显示任务队列。</li>'
      : '<li class="cf-empty">任务清单里还没有已勾选的任务，先去「AI 任务」勾选吧。</li>';
    return;
  }
  tasksEl.innerHTML = queueHtml(
    cats.map((c) => ({
      state: c.lamp || "pending",
      title: c.title,
      meta: c.meta + (c.count_checked ? " · " + c.count_checked + " 项" : ""),
    }))
  );
}

function renderConfirm(snap, status) {
  const slot = $("#agent-confirm-slot");
  const meta = $("#agent-confirm-meta");
  const cf = snap.confirmation;
  let label;
  let html;
  if (cf && (status === "waiting_confirm" || status === "paused")) {
    label = "WAITING";
    html =
      '<div class="cf-box"><div class="cf-top"><span class="cf-warn">' + ICONS.warn + "</span>" +
      '<div class="cf-title">' + esc(cf.title) + "</div></div>" +
      '<p class="cf-desc">' + esc(cf.desc) + "</p>" +
      '<div class="cf-cmd">' + esc(cf.command) + "</div>" +
      '<div class="cf-note">' + esc(cf.impact) + "</div>" +
      '<div class="cf-actions"><button class="btn primary sm" data-confirm="allow">允许继续</button>' +
      '<button class="btn ghost sm" data-confirm="reject">驳回</button></div></div>';
  } else {
    label = status === "done" ? "DONE" : status === "stopped" ? "STOPPED" : "IDLE";
    let text;
    if (status === "done") text = "<b>任务已结束</b> · 所有需要确认的操作都已处理";
    else if (status === "stopped") text = "<b>任务已终止</b> · 可以重新下达目标";
    else if (status === "paused") text = "<b>已暂停</b> · 点击右上角「继续执行」恢复";
    else text = "<b>暂无待确认操作</b> · 需要你确认时会出现在这里";
    html = '<div class="cf-empty">' + text + "</div>";
  }
  // 只在内容变化时重绘：轮询每 500 ms 一次，重建按钮会让落在按下与松开之间的点击失效
  if (slot.dataset.sig !== html) {
    slot.innerHTML = html;
    slot.dataset.sig = html;
  }
  if (meta.textContent !== label) meta.textContent = label;
}

export function renderAgent() {
  const snap = state.agent;
  if (!snap) return;
  const status = snap.status || "idle";
  const statusInfo = AGENT_STATUS[status] || AGENT_STATUS.idle;

  $("#agent-title").textContent = agentTitle(snap.goal);
  const pill = $("#agent-status-pill");
  pill.className = "pill " + statusInfo.cls;
  pill.textContent = statusInfo.label;

  const pauseBtn = $("#agent-pause-btn");
  const paused = !!snap.paused || status === "paused";
  const canPause = ["running", "waiting_confirm", "paused"].includes(status);
  pauseBtn.disabled = !canPause;
  pauseBtn.innerHTML = (paused ? ICONS.play : ICONS.pause) + '<span id="agent-pause-label">' + (paused ? "继续执行" : "暂停执行") + "</span>";

  const live = $("#agent-live");
  live.style.display = status === "running" || status === "waiting_confirm" ? "" : "none";

  renderGoal(snap);
  renderTimeline(snap, status);
  renderTaskList(snap);
  renderConfirm(snap, status);
}

export async function refreshAgent() {
  try {
    const snap = await apiProxy.agent_state();
    const before = state.agent ? state.agent.status : null;
    state.agent = snap;
    if (state.view === "agent") renderAgent();
    // 运行刚结束（完成 / 终止）时通知执行页刷新历史记录数量
    if (before && before !== snap.status && TERMINAL.includes(snap.status)) emit("agentFinished");
  } catch (e) {
    /* ignore */
  }
}

/** 离开本次执行：停止轮询。 */
export function leaveRun() {
  runActive = false;
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
}

export async function enterRun() {
  runActive = true;
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
  try {
    // 只读取状态：没有会话时显示「待开始」，不会自动开跑（运行由首页「交给 pi Agent」或「再次执行」发起）
    state.agent = await apiProxy.agent_state();
    if (runActive) renderAgent();
  } catch (e) {
    toast("无法获取执行状态：" + e.message, "bad");
  }
  if (!runActive) return; // 等待状态期间已经离开本次执行，不再启动轮询
  pollTimer = setInterval(refreshAgent, 500);
  refreshAgent();
}

export function bindAgentEvents() {
  $("#agent-edit-link").addEventListener("click", () => navigate("aitasks", { aiTab: "tasks" }));
  $("#agent-model-btn").addEventListener("click", () => navigate("aitasks", { aiTab: "model" }));
  $("#agent-pause-btn").addEventListener("click", async () => {
    const paused = state.agent && (state.agent.paused || state.agent.status === "paused");
    try {
      state.agent = await apiProxy.agent_pause(!paused);
      renderAgent();
    } catch (e) {
      toast("操作失败：" + e.message, "bad");
    }
  });
  $("#agent-confirm-slot").addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-confirm]");
    if (!btn) return;
    btn.disabled = true;
    try {
      state.agent = await apiProxy.agent_confirm(btn.dataset.confirm === "allow");
      renderAgent();
    } catch (err) {
      if (btn.isConnected) btn.disabled = false; // 失败后恢复可点（确认卡片不再随轮询重建）
      toast("确认失败：" + err.message, "bad");
    }
  });
}
