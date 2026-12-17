// Markdown 单行语法高亮（编辑器覆盖层用）
import { esc } from "./html.js";

export function highlightLine(line) {
  if (/^#\s/.test(line)) return '<span class="hl-h1">' + esc(line) + "</span>";
  if (/^##\s/.test(line)) return '<span class="hl-h2">' + esc(line) + "</span>";
  if (/^>\s?/.test(line)) return '<span class="hl-quote">' + esc(line) + "</span>";
  const m = line.match(/^(\s*)[-*]\s+\[([ xX])\]\s?(.*)$/);
  if (m) {
    const checked = m[2].toLowerCase() === "x";
    const tag = checked ? '<span class="hl-check">- [x]</span>' : '<span class="hl-uncheck">- [ ]</span>';
    return m[1] + tag + " " + (checked ? '<span class="hl-task">' : '<span class="hl-off">') + esc(m[3]) + "</span>";
  }
  if (/^\s+[-*]\s+/.test(line)) return '<span class="hl-sub">' + esc(line) + "</span>";
  if (/^\s*[-*]\s+/.test(line)) return '<span class="hl-key">' + esc(line) + "</span>";
  return esc(line);
}
