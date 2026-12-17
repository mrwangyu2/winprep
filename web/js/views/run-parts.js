// 执行页共用渲染片段：时间线行、任务队列行与用时格式（本次执行与历史详情共用）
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

/** 任务队列行：items 为 [{state, title, meta}]，state 对应 .qi[data-state]。 */
export function queueHtml(items) {
  return (items || [])
    .map(
      (c) =>
        '<li class="qi" data-state="' + esc(c.state || "pending") + '"><span class="qi-lamp"></span>' +
        '<span class="qi-body"><span class="qi-title">' + esc(c.title) + '</span><span class="qi-meta">' +
        esc(c.meta || "") + "</span></span></li>"
    )
    .join("");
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
