// 编辑器机制：行号、语法高亮覆盖层与滚动同步
import { $ } from "../ui.js";
import { highlightLine } from "../markdown-highlight.js";

export function syncEditorScroll() {
  const input = $("#ed-input");
  const hl = $("#ed-hl-inner");
  const gutter = $("#ed-gutter-inner");
  if (!input || !hl || !gutter) return;
  hl.style.transform = "translate(" + -input.scrollLeft + "px," + -input.scrollTop + "px)";
  gutter.style.transform = "translateY(" + -input.scrollTop + "px)";
}

export function renderEditor() {
  const input = $("#ed-input");
  if (!input) return;
  const value = input.value;
  const lines = value.replace(/\r\n?/g, "\n").split("\n");
  const before = value.slice(0, input.selectionStart || 0);
  const activeLine = before.split("\n").length - 1;
  const gutterHtml = lines
    .map((_, i) => '<div class="' + (i === activeLine ? "cur" : "") + '">' + (i + 1) + "</div>")
    .join("");
  const hlHtml = lines
    .map(
      (ln, i) =>
        '<div class="md-line' + (i === activeLine ? " active" : "") + '">' + (highlightLine(ln) || "") + "</div>"
    )
    .join("");
  $("#ed-gutter-inner").innerHTML = gutterHtml;
  $("#ed-hl-inner").innerHTML = hlHtml;
  syncEditorScroll();
}
