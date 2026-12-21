// AI 执行 · 历史记录：运行记录列表、运行详情与空状态（都是 AI 页的页面状态，不是独立视图）
import { apiProxy } from "../api.js";
import { state, on } from "../state.js";
import { $, closeModal, showModal, toast } from "../ui.js";
import { esc } from "../html.js";
import { ICONS } from "../icons.js";
import { openDetail, openHistory, switchTab } from "./ai.js";
import { downloadText } from "../download.js";
import { categoryLamp, formatDuration, resultPill, timelineHtml } from "./run-parts.js";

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

function retention() {
  return (state.history && state.history.limit) || 50;
}

/* ------------------------------------------------------------- 列表 */
function rowHtml(item) {
  const { date, clock } = splitStarted(item.started_at);
  const pill = resultPill(item.result, item.failed_count);
  const cats = (item.categories || [])
    .map(
      (c) =>
        '<span class="cc" data-state="' + esc(categoryLamp(c.state)) + '"><i></i>' + esc(c.title) + "</span>"
    )
    .join("");
  return (
    '<button class="rr" data-id="' + esc(item.id) + '">' +
    '<span class="rr-time"><b>' + esc(date) + "</b><span>" + esc(clock) + "</span></span>" +
    '<span class="rr-body"><span class="rr-goal">' + esc(item.summary || item.goal) + "</span>" +
    '<span class="rr-meta"><span class="rr-cats">' + cats + '</span><i class="rr-dot"></i><span>' +
    esc(item.event_count) + ' 条事件</span><i class="rr-dot"></i><span>' + esc(formatDuration(item.duration_ms)) +
    "</span></span></span>" +
    '<span class="rr-state"><span class="pill ' + pill.cls + '">' + esc(pill.label) + "</span></span>" +
    '<span class="rr-go">' + ICONS.chevron + "</span></button>"
  );
}

function renderList(data) {
  $("#history-meta").textContent = "共 " + data.total + " 次";
  $("#history-rows").innerHTML = data.items.map(rowHtml).join("");
}

async function showList() {
  try {
    state.history = (await apiProxy.history_list()) || EMPTY_HISTORY;
  } catch (e) {
    state.history = EMPTY_HISTORY;
    toast("读取历史记录失败：" + e.message, "bad");
  }
  const data = state.history;
  const empty = data.total === 0;
  $("#history-list").hidden = empty;
  $("#history-detail").hidden = true;
  $("#history-empty").hidden = !empty;
  $("#history-back-exec").textContent = empty ? "返回任务执行" : "返回 AI 执行";
  if (!empty) renderList(data);
  renderFoot(empty ? "empty" : "list");
}

/* ------------------------------------------------------------- 详情 */
function categoryMeta(cat) {
  if (cat.meta) return cat.meta;
  return "完成 " + (cat.done || 0) + " · 跳过 " + (cat.skipped || 0);
}

function infoRows(record) {
  return [
    ["记录 ID", record.id],
    ["开始", record.started_at],
    ["结束", record.finished_at],
    ["用时", formatDuration(record.duration_ms)],
    ["事件", (record.events || []).length + " 条"],
  ]
    .map(([k, v]) => '<div class="kv"><span>' + esc(k) + "</span><b>" + esc(v) + "</b></div>")
    .join("");
}

function showDetail(record) {
  const started = splitStarted(record.started_at);
  const pill = resultPill(record.result, record.failed_count);
  const counts = record.counts || {};
  const events = record.events || [];

  const taskTotal = counts.tasks != null ? counts.tasks : (record.tasks || []).length;
  const catCount = counts.categories != null ? counts.categories : (record.categories || []).length;
  $("#detail-title").textContent = started.date + " " + started.clock + " 的执行";
  $("#detail-summary").textContent =
    "任务清单 " + taskTotal + " 项 · " + catCount + " 个类别。这一页只读，回看不会重新执行。";
  $("#detail-status").innerHTML = '<span class="pill ' + pill.cls + '">' + esc(pill.label) + "</span>";

  $("#detail-events-meta").textContent = events.length + " 条事件";
  $("#detail-feed").innerHTML = timelineHtml(events);
  $("#detail-tasks-meta").textContent =
    typeof counts.done === "number" ? counts.done + " / " + taskTotal : catCount + " 类 · " + taskTotal + " 项";
  $("#detail-cats").innerHTML = (record.categories || [])
    .map(
      (cat) =>
        '<div class="ec" data-state="' + esc(cat.state || "pending") + '"><span class="ec-chev"></span>' +
        '<span class="ec-title">' + esc(cat.title) + '</span><span class="ec-count">' +
        esc(categoryMeta(cat)) + "</span></div>"
    )
    .join("");
  $("#detail-info").innerHTML = infoRows(record);

  $("#history-list").hidden = true;
  $("#history-empty").hidden = true;
  $("#history-detail").hidden = false;
  renderFoot("detail");
}

async function loadDetail(id) {
  try {
    const record = await apiProxy.history_get(id);
    if (!record) {
      toast("这条记录已不存在", "bad");
      openHistory();
      return;
    }
    state.historyDetail = record;
    showDetail(record);
  } catch (e) {
    toast("读取记录失败：" + e.message, "bad");
  }
}

/* ------------------------------------------------------------- 页脚与操作 */
function renderFoot(kind) {
  const note = $("#history-foot-note");
  const actions = $("#history-foot-actions");
  if (kind === "detail") {
    note.innerHTML = ICONS.shield + "<span><b>历史只读</b> · 记录仅保存在本机</span>";
    actions.innerHTML =
      '<button class="btn ghost sm" id="history-delete-btn">删除记录</button>' +
      '<button class="btn secondary sm" id="history-export-btn">导出 Markdown</button>' +
      '<button class="btn secondary sm" id="history-back-btn">返回历史记录</button>';
  } else if (kind === "list") {
    note.innerHTML =
      ICONS.shield + "<span><b>仅保存在本机</b> · 按开始时间倒序排列，保留最近 " + retention() + " 次</span>";
    actions.innerHTML = '<button class="btn ghost sm" id="history-clear-btn">清空记录</button>';
  } else {
    note.innerHTML = "<span>记录仅保存在本机 · 保留最近 " + retention() + " 次</span>";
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
      try {
        const res = await apiProxy.history_delete(record.id);
        toast(res && res.ok ? "已删除记录" : "删除失败：记录已不存在", res && res.ok ? "ok" : "bad");
      } catch (e) {
        toast("删除失败：" + e.message, "bad");
      }
      openHistory();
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
      try {
        await apiProxy.history_clear();
        toast("已清空执行记录", "ok");
      } catch (e) {
        toast("清空失败：" + e.message, "bad");
      }
      await showList();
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
  on("history:show", showList);
  on("history:detail", loadDetail);
  on("run:finished", () => {
    if (state.aiPage === "history") showList();
  });
  $("#history-back-exec").addEventListener("click", () => switchTab("exec"));
  $("#history-go-exec").addEventListener("click", () => switchTab("exec"));
  $("#exec-history-link").addEventListener("click", () => openHistory());
  $("#history-rows").addEventListener("click", (e) => {
    const row = e.target.closest(".rr");
    if (row) openDetail(row.dataset.id);
  });
  $("#history-foot-actions").addEventListener("click", (e) => {
    const btn = e.target.closest("button");
    if (!btn) return;
    if (btn.id === "history-clear-btn") confirmClear();
    else if (btn.id === "history-delete-btn") confirmDelete();
    else if (btn.id === "history-export-btn") exportRecord();
    else if (btn.id === "history-back-btn") openHistory();
  });
}
