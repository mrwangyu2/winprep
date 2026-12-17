// 解析结果面板：格式检查、统计与各类别计数（实时预览）
import { $ } from "../ui.js";
import { esc } from "../html.js";
import { parseMarkdownJS } from "../markdown-parse.js";

export function renderParse() {
  const input = $("#ed-input");
  if (!input) return;
  const parsed = parseMarkdownJS(input.value);
  const valid = parsed.errors.length === 0;
  const check = $("#ps-check");
  check.textContent = valid ? "格式有效" : "格式有误（" + parsed.errors.length + "）";
  check.className = valid ? "ok" : "bad";
  $("#ps-cat").textContent = parsed.stats.categories + " 个";
  $("#ps-sel").textContent = parsed.stats.selected + " 项";
  const excEl = $("#ps-exc");
  excEl.textContent =
    parsed.stats.excluded > 0
      ? parsed.stats.excluded + " 项 · " + parsed.firstExcluded
      : "0 项";
  let catsHtml = parsed.categories
    .map((c) => {
      const sel = c.tasks.filter((t) => t.checked).length;
      const total = c.tasks.length;
      const right = sel === total ? total + " 项" : sel + " / " + total + " 项";
      return '<div class="cat-line"><span>' + esc(c.title) + "</span><span>" + esc(right) + "</span></div>";
    })
    .join("");
  if (parsed.errors.length) {
    catsHtml =
      '<div class="cat-line" style="color:var(--color-fault);align-items:flex-start"><span>' +
      parsed.errors.map(esc).join("<br>") +
      "</span></div>" +
      catsHtml;
  }
  $("#ps-cats").innerHTML = catsHtml;

  const lineCount = input.value.replace(/\r\n?/g, "\n").split("\n").length;
  $("#ai-file-meta").textContent = "UTF-8 · Markdown · " + lineCount + " 行";
  $("#ai-file-stats").textContent =
    "解析：" + parsed.stats.categories + " 个类别 · " + parsed.stats.selected + " 项任务 · " + parsed.stats.excluded + " 项排除";
}
