// 步骤卡（StepCard）：基础配置、翻墙配置、当前任务共用同一套外壳与行样式
import { esc } from "../html.js";

/** 步骤卡外壳。detail / result / actions 为空时自动隐藏。 */
export function stepCardHtml({ step, total, title, lead, detail = "", result = "", actions = "", extra = "" }) {
  return (
    '<section class="sc">' +
    '<div class="sc-body">' +
    '<div class="sc-head"><span class="sc-step">' + esc(step) + '</span><span class="sc-total">' + esc(total) + "</span></div>" +
    '<div class="sc-title">' + esc(title) + "</div>" +
    '<div class="sc-lead">' + esc(lead) + "</div>" +
    '<div class="sc-detail">' + detail + "</div>" +
    '<div class="sc-result">' + result + "</div>" +
    "</div>" +
    '<div class="sc-actions">' + actions + "</div>" +
    extra +
    "</section>"
  );
}

/** 「这一步会做」清单：rows 为 [{text, tag}]。 */
export function todoHtml(rows, heading = "这一步会做") {
  return (
    '<div class="todo-h">' + esc(heading) + "</div>" +
    '<ul class="todo">' +
    (rows || [])
      .map(
        (row) =>
          "<li>" + esc(row.text) + (row.tag ? '<span class="todo-tag">' + esc(row.tag) + "</span>" : "") + "</li>"
      )
      .join("") +
    "</ul>"
  );
}

/** 一行检查结果：左侧标签 + 说明 + 右侧结论。cls: ok / fault / running / 空。 */
export function checkRowHtml({ tag, text, res, cls = "" }) {
  return (
    '<div class="chk"><span class="chk-tag">' + esc(tag) + '</span><span class="chk-text">' + esc(text) +
    '</span><span class="chk-res ' + cls + '">' + esc(res) + "</span></div>"
  );
}

/** 默认模型行：标签 + 地址 + 模型名 + 右侧状态。state: ok / fault / 空。 */
export function defRowHtml({ tag, url, model, state = "", label }) {
  return (
    '<div class="def"><span class="def-tag">' + esc(tag) + '</span><span class="def-url">' + esc(url) +
    '</span><span class="def-model">' + esc(model) + '</span><span class="def-state ' + state + '">' +
    esc(label) + "</span></div>"
  );
}

/** 一条结果说明。kind: ok / fault / busy / 空。 */
export function resultHtml(text, kind = "") {
  return '<div class="res ' + kind + '"><span class="res-dot"></span><span>' + esc(text) + "</span></div>";
}

/** 正在执行：标题 + 最新日志。 */
export function busyHtml(text, lines) {
  const log = (lines || []).slice(-6);
  return (
    '<div class="res busy"><span class="res-dot"></span><span>' + esc(text) + "</span></div>" +
    (log.length
      ? '<div class="busy-log">' + log.map((line) => "<div>" + esc(line) + "</div>").join("") + "</div>"
      : "")
  );
}

/** 一组已完成项的核对清单：items 为 [[标签, 值, 备注]]。 */
export function checksHtml(items) {
  return (
    '<ul class="checks">' +
    (items || [])
      .map(([label, value, note]) => "<li><b>" + esc(label) + "</b>" + esc(value) + "<span>" + esc(note || "") + "</span></li>")
      .join("") +
    "</ul>"
  );
}
