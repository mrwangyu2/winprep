// 执行历史视图：记录列表（筛选）、运行详情与空状态
import { apiProxy } from "../api.js";
import { state, emit } from "../state.js";
import { $, closeModal, showModal, toast } from "../ui.js";
import { esc } from "../html.js";
import { ICONS } from "../icons.js";
import { navigate } from "../router.js";
import { startAgent } from "../actions.js";
import { downloadText } from "../download.js";
import { categoryLamp, formatDuration, queueHtml, timelineHtml } from "./run-parts.js";
import { showExecHero } from "./exec-shell.js";

const FILTERS = [
  { key: "all", label: "全部" },
  { key: "completed", label: "已完成" },
  { key: "rejected", label: "含驳回" },
  { key: "stopped", label: "已终止" },
];

const RESULTS = {
  completed: { cls: "ok", label: "已完成" },
  rejected: { cls: "skipped", label: "含驳回" },
  stopped: { cls: "fault", label: "已终止" },
};

const EMPTY_HISTORY = {
  items: [],
  total: 0,
  counts: { all: 0, completed: 0, rejected: 0, stopped: 0 },
  limit: 50,
};

/** "2026-12-16 16:20:33" → { date: "12-16", clock: "16:20:33" } */
function splitStarted(value) {
  const [date = "", clock = ""] = String(value || "").split(" ");
  return { date: date.slice(5), clock };
}

function resultInfo(result) {
  return RESULTS[result] || RESULTS.stopped;
}

function retention() {
  return (state.history && state.history.limit) || 50;
}

/** 拉取历史列表并刷新标签上的数量；正在看列表时同步重绘。 */
export async function loadHistory() {
  try {
    state.history = await apiProxy.history_list();
  } catch (e) {
    state.history = EMPTY_HISTORY;
    if (state.agentTab === "history") toast("读取执行历史失败：" + e.message, "bad");
  }
  $("#agent-history-count").textContent = state.history.total + " 次";
  if (state.agentTab === "history" && !state.historyDetail) showList();
}

export function enterHistory() {
  if (state.historyDetail) showDetail();
  else showList();
}

export function leaveHistory() {
  state.historyDetail = null;
}

/* ------------------------------------------------------------- 列表 */
function rowHtml(item) {
  const { date, clock } = splitStarted(item.started_at);
  const result = resultInfo(item.result);
  const cats = (item.categories || [])
    .map((c) => '<span class="cc" data-state="' + esc(categoryLamp(c.state)) + '"><i></i>' + esc(c.title) + "</span>")
    .join("");
  return (
    '<button class="rr" data-id="' + esc(item.id) + '">' +
    '<span class="rr-time"><b>' + esc(date) + "</b><span>" + esc(clock) + "</span></span>" +
    '<span class="rr-body"><span class="rr-goal">' + esc(item.goal) + "</span>" +
    '<span class="rr-meta"><span class="rr-cats">' + cats + '</span><i class="rr-dot"></i><span>' +
    esc(item.event_count) + ' 条事件</span><i class="rr-dot"></i><span>' + esc(formatDuration(item.duration_ms)) +
    "</span></span></span>" +
    '<span class="rr-state"><span class="pill ' + result.cls + '">' + result.label + "</span></span>" +
    '<span class="rr-go">' + ICONS.chevron + "</span></button>"
  );
}

function renderList(data) {
  const counts = data.counts || {};
  $("#history-filters").innerHTML = FILTERS.map(
    (f) =>
      '<button class="filter' + (state.historyFilter === f.key ? " active" : "") + '" data-filter="' + f.key + '">' +
      esc(f.label) + "<b>" + (counts[f.key] || 0) + "</b></button>"
  ).join("");
  const items = data.items.filter((it) => state.historyFilter === "all" || it.result === state.historyFilter);
  $("#history-meta").textContent = "共 " + items.length + " 条";
  $("#history-rows").innerHTML = items.length
    ? items.map(rowHtml).join("")
    : '<div class="runs-none">没有符合条件的记录</div>';
}

function showList() {
  state.historyDetail = null;
  showExecHero("list");
  const data = state.history || EMPTY_HISTORY;
  const empty = data.total === 0;
  $("#history-list").hidden = empty;
  $("#history-detail").hidden = true;
  $("#history-empty").hidden = !empty;
  if (!empty) renderList(data);
  renderFoot(empty ? "empty" : "list");
}

/* ------------------------------------------------------------- 详情 */
function infoRows(record) {
  return [
    ["记录 ID", record.id],
    ["开始", record.started_at],
    ["结束", record.finished_at],
    ["用时", formatDuration(record.duration_ms)],
    ["事件", record.events.length + " 条"],
  ]
    .map(([k, v]) => '<div class="p-row"><span>' + k + "</span><b>" + esc(v) + "</b></div>")
    .join("");
}

function showDetail() {
  const record = state.historyDetail;
  if (!record) {
    showList();
    return;
  }
  showExecHero("detail");
  const started = splitStarted(record.started_at);
  const result = resultInfo(record.result);

  $("#history-detail-title").textContent = started.date + " " + started.clock.slice(0, 5) + " 的运行";
  $("#history-detail-goal").textContent = record.goal || "—";
  const pill = $("#history-detail-pill");
  pill.className = "pill " + result.cls;
  pill.textContent = result.label;

  $("#history-timeline-meta").textContent =
    record.events.length + " 条 · " + started.clock + " → " + splitStarted(record.finished_at).clock +
    " · " + formatDuration(record.duration_ms);
  $("#history-feed").innerHTML = timelineHtml(record.events);
  $("#history-tasks-meta").textContent = record.counts.categories + " 类 · " + record.counts.tasks + " 项";
  $("#history-tasks").innerHTML = queueHtml(
    record.categories.map((c) => ({
      state: categoryLamp(c.state),
      title: c.title,
      meta: c.meta + (c.count_checked ? " · " + c.count_checked + " 项" : ""),
    }))
  );
  $("#history-info").innerHTML = infoRows(record);

  $("#history-list").hidden = true;
  $("#history-empty").hidden = true;
  $("#history-detail").hidden = false;
  renderFoot("detail");
}

async function openDetail(id) {
  try {
    const record = await apiProxy.history_get(id);
    if (!record) {
      toast("这条记录已不存在", "bad");
      await loadHistory();
      return;
    }
    state.historyDetail = record;
    showDetail();
  } catch (e) {
    toast("读取记录失败：" + e.message, "bad");
  }
}

/* ------------------------------------------------------------- 页脚与操作 */
function renderFoot(kind) {
  const note = $("#history-foot-note");
  const actions = $("#history-foot-actions");
  if (kind === "detail") {
    note.innerHTML = ICONS.shield + "<span><b>历史记录只读</b> · 回看不会重新执行；需要重跑请点「再次执行」</span>";
    actions.innerHTML =
      '<button class="btn ghost md" id="history-delete-btn">删除记录</button>' +
      '<button class="btn secondary md" id="history-export-btn">导出 Markdown</button>' +
      '<button class="btn primary md" id="history-rerun-btn">再次执行</button>';
  } else if (kind === "list") {
    note.innerHTML =
      ICONS.shield + "<span><b>仅保存在本机</b> · 按开始时间倒序排列，保留最近 " + retention() + " 次；删除后无法恢复</span>";
    actions.innerHTML =
      '<button class="btn ghost md" id="history-clear-btn">清空记录</button>' +
      '<button class="btn secondary md" id="history-back-run-btn">回到本次执行</button>';
  } else {
    note.innerHTML = ICONS.shield + "<span><b>仅保存在本机</b> · 保留最近 " + retention() + " 次；删除后无法恢复</span>";
    actions.innerHTML = "";
  }
}

function confirmAction(title, message, okLabel, onOk) {
  showModal(
    title,
    "<p>" + esc(message) + "</p>",
    '<button class="btn ghost sm" data-close="btn">取消</button>' +
      '<button class="btn danger sm" id="modal-confirm-ok">' + esc(okLabel) + "</button>"
  );
  const ok = $("#modal-confirm-ok");
  if (ok) {
    ok.addEventListener("click", async () => {
      closeModal();
      await onOk();
    });
  }
}

function confirmDelete() {
  const record = state.historyDetail;
  if (!record) return;
  const started = splitStarted(record.started_at);
  confirmAction(
    "删除这条记录？",
    started.date + " " + started.clock + " 的运行记录会被删除，且无法恢复。",
    "删除记录",
    async () => {
      const res = await apiProxy.history_delete(record.id);
      if (!res || !res.ok) {
        toast("删除失败：记录已不存在", "bad");
      } else {
        toast("已删除记录", "ok");
      }
      state.historyDetail = null;
      await loadHistory();
    }
  );
}

function confirmClear() {
  const total = state.history ? state.history.total : 0;
  confirmAction(
    "清空全部执行记录？",
    "共 " + total + " 条记录会被删除，且无法恢复。",
    "清空记录",
    async () => {
      await apiProxy.history_clear();
      toast("已清空执行记录", "ok");
      await loadHistory();
    }
  );
}

async function exportRecord() {
  const record = state.historyDetail;
  if (!record) return;
  try {
    const res = await apiProxy.history_export(record.id);
    if (!res) {
      toast("记录已不存在", "bad");
      return;
    }
    downloadText(res.filename, res.content);
    toast("已导出 " + res.filename, "ok");
  } catch (e) {
    toast("导出失败：" + e.message, "bad");
  }
}

export function bindHistoryEvents() {
  $("#history-filters").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-filter]");
    if (!btn) return;
    state.historyFilter = btn.dataset.filter;
    if (state.history) renderList(state.history);
  });
  $("#history-rows").addEventListener("click", (e) => {
    const row = e.target.closest(".rr");
    if (row) openDetail(row.dataset.id);
  });
  $("#history-back-link").addEventListener("click", showList);
  $("#history-go-home").addEventListener("click", () => navigate("home"));
  $("#history-go-run").addEventListener("click", () => emit("execTab", "run"));
  $("#history-foot-actions").addEventListener("click", (e) => {
    const btn = e.target.closest("button");
    if (!btn) return;
    if (btn.id === "history-clear-btn") confirmClear();
    else if (btn.id === "history-back-run-btn") emit("execTab", "run");
    else if (btn.id === "history-delete-btn") confirmDelete();
    else if (btn.id === "history-export-btn") exportRecord();
    else if (btn.id === "history-rerun-btn" && state.historyDetail) startAgent(state.historyDetail.goal);
  });
}
