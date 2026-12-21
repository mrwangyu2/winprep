// DOM 相关的 UI 基元：选择器、toast、modal、按钮忙碌态
import { esc } from "./html.js";
import { ICONS } from "./icons.js";

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

export function toast(message, kind = "") {
  const root = $("#toast-root");
  const el = document.createElement("div");
  el.className = "toast " + kind;
  el.textContent = message;
  root.appendChild(el);
  setTimeout(() => {
    el.style.transition = "opacity .3s";
    el.style.opacity = "0";
    setTimeout(() => el.remove(), 320);
  }, 3200);
}

export function showModal(title, bodyHtml, actionsHtml = "") {
  const root = $("#modal-root");
  root.innerHTML =
    '<div class="modal-mask" data-close="mask">' +
    '<div class="modal" role="dialog">' +
    '<div class="modal-head"><div class="modal-title">' + esc(title) + "</div>" +
    '<button class="modal-close" data-close="btn">' + ICONS.x + "</button></div>" +
    '<div class="modal-body">' + bodyHtml + "</div>" +
    '<div class="modal-actions">' + (actionsHtml || '<button class="btn secondary sm" data-close="btn">关闭</button>') + "</div>" +
    "</div></div>";
}

export function closeModal() {
  $("#modal-root").innerHTML = "";
}

export async function withBusy(sel, busyText, fn) {
  const btn = $(sel);
  if (!btn) return fn();
  const html = btn.innerHTML;
  const wasDisabled = btn.disabled;
  btn.disabled = true;
  btn.innerHTML = busyText ? esc(busyText) : html;
  try {
    return await fn();
  } finally {
    if (document.body.contains(btn)) {
      btn.innerHTML = html;
      btn.disabled = wasDisabled;
    }
  }
}

/** 字符串指纹（FNV-1a + 长度），用来判断一段 HTML 是否变了。 */
export function sigOf(text) {
  let h = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return (h >>> 0).toString(36) + "." + text.length;
}

/** 只有内容变了才重绘（轮询时按钮不会在鼠标下被重建）。返回是否重绘。 */
export function patch(el, html) {
  if (!el) return false;
  const sig = sigOf(html);
  if (el.dataset.sig === sig) return false;
  el.dataset.sig = sig;
  el.innerHTML = html;
  return true;
}
