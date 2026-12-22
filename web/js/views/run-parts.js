// 执行页共用渲染片段：时间线行、状态映射与用时格式（任务执行与历史详情共用）
import { esc } from "../html.js";

const TAGS = { plan: "PLAN", tool: "TOOL", ask: "ASK", ok: "OK", info: "INFO" };

/** 时间线行：events 为 [{time, kind, text}]。 */
export function timelineHtml(events) {
  return (events || [])
    .map(
      (ev) =>
        '<div class="al" data-kind="' + esc(ev.kind) + '"><span class="al-t">' + esc(ev.time) +
        '</span><span class="al-tag">' + (TAGS[ev.kind] || "INFO") + '</span><span class="al-m">' +
        esc(ev.text) + "</span></div>"
    )
    .join("");
}

/** 一行时间线的纯文本（复制用）："10:07:07 PLAN 读取任务：任务三"。 */
export function lineText(ev) {
  return ev.time + " " + (TAGS[ev.kind] || "INFO") + " " + ev.text;
}

/** 250000 → "4 分 10 秒"。 */
export function formatDuration(ms) {
  const total = Math.max(0, Math.floor((Number(ms) || 0) / 1000));
  return Math.floor(total / 60) + " 分 " + (total % 60) + " 秒";
}

const CATEGORY_LAMPS = { done: "ok", skipped: "skipped" };

/** 记录里的类别状态（done / skipped / pending）→ 界面指示灯状态（ok / skipped / pending）。 */
export function categoryLamp(state) {
  return CATEGORY_LAMPS[state] || "pending";
}

const ACTIVE_TASK_STATES = new Set(["checking", "ready", "confirming", "executing"]);

/** 任务状态 → 左侧任务行的显示状态（当前阶段统一显示为 current）。 */
export function taskRowState(state) {
  if (ACTIVE_TASK_STATES.has(state)) return "current";
  return state || "pending";
}

/** "2 / 4 已完成"：已完成 / 总数（未开始时总数取任务清单预览的 idleTotal）。 */
export function progressText(counts, idleTotal) {
  const c = counts || {};
  return (c.done || 0) + " / " + (c.total || idleTotal || 0) + " 已完成";
}

/**
 * 运行级状态 → 页面右上角的状态胶囊 { cls, label, pause }。
 * idleTotal：未开始时用任务清单预览的总数（运行中用快照里的总数）。
 */
export function runPill(snap, idleTotal) {
  const counts = (snap && snap.counts) || {};
  const progress = progressText(counts, idleTotal);
  switch (snap && snap.status) {
    case "checking":
      return { cls: "active", label: "pi Agent 检查中 · " + progress, pause: true };
    case "ready":
      return snap.rerun && snap.current && snap.current.skipped_before
        ? { cls: "active", label: "重新执行 · " + progress, pause: false }
        : { cls: "pending", label: progress, pause: false };
    case "confirming":
      return { cls: "active", label: "等待你的确认 · " + progress, pause: true };
    case "executing":
      return { cls: "active", label: "pi Agent 执行中 · " + progress, pause: true };
    case "paused":
      return { cls: "pending", label: "已暂停 · " + progress, pause: false };
    case "failed":
      return { cls: "fault", label: (counts.failed || 1) + " 项未通过 · " + progress, pause: false };
    case "finished":
      return { cls: "ok", label: progress, pause: false };
    case "stopped":
      return { cls: "skipped", label: "已终止 · " + progress, pause: false };
    default:
      return { cls: "pending", label: progress, pause: false };
  }
}

/** 运行结果（记录里的 result）→ 胶囊 { cls, label }。 */
export function resultPill(result, failedCount) {
  const base =
    {
      completed: { cls: "ok", label: "已完成" },
      rejected: { cls: "skipped", label: "含驳回" },
      stopped: { cls: "fault", label: "已终止" },
    }[result] || { cls: "skipped", label: "已终止" };
  return failedCount ? { cls: "fault", label: base.label + " · 未通过 " + failedCount } : base;
}
