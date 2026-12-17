// AI 任务清单 Markdown 的前端预览解析（语法与后端 winprep/task_parser.py 保持一致，
// 由 tests/test_markdown_parity.py 用同一组用例校验）
import { esc } from "./html.js";

export function parseMarkdownJS(content) {
  const errors = [];
  const categories = [];
  let current = null;
  let policyMode = false;
  let lastTask = null;
  const lines = content.replace(/\r\n?/g, "\n").split("\n");
  lines.forEach((raw, idx) => {
    const line = raw.replace(/\s+$/, "");
    const stripped = line.trim();
    const ln = idx + 1;
    if (!stripped) return;
    if (!line.startsWith(" ") && stripped.startsWith("# ")) return;
    if (stripped.startsWith("## ")) {
      const title = stripped.slice(3).trim();
      if (!title) {
        errors.push("第 " + ln + " 行：## 后面需要类别名称");
        current = null;
        policyMode = false;
        return;
      }
      if (title === "确认策略") {
        current = null;
        policyMode = true;
        lastTask = null;
        return;
      }
      policyMode = false;
      current = { title, tasks: [] };
      categories.push(current);
      lastTask = null;
      return;
    }
    if (stripped.startsWith(">")) return;
    const m = line.match(/^(\s*)[-*]\s+\[([ xX])\]\s*(.*)$/);
    if (m) {
      const name = m[3].trim();
      if (!name) {
        errors.push("第 " + ln + " 行：复选框后面需要任务名称");
        return;
      }
      if (policyMode) {
        errors.push("第 " + ln + " 行：确认策略下应写普通条目，而不是复选框任务");
        return;
      }
      if (!current) {
        errors.push("第 " + ln + " 行：任务必须写在 ## 类别 之下");
        return;
      }
      lastTask = { checked: m[2].toLowerCase() === "x", name, sub: [] };
      current.tasks.push(lastTask);
      return;
    }
    if (/^\s*[-*]\s*\[/.test(line)) {
      errors.push("第 " + ln + " 行：复选框格式应为 - [x] 或 - [ ]");
      return;
    }
    if (/^\s+[-*]\s+/.test(line) && current && lastTask) {
      lastTask.sub.push(line.replace(/^\s+[-*]\s+/, ""));
      return;
    }
    if (/^\s*[-*]\s+/.test(line)) {
      return; // 确认策略或其它普通条目
    }
  });
  if (!content.trim()) errors.push("清单内容为空，请至少保留一个 ## 类别");
  else if (!categories.length) errors.push("至少需要一个 ## 类别（例如 ## 卸载清理）");
  let selected = 0,
    excluded = 0,
    firstExcluded = "";
  for (const c of categories) {
    for (const t of c.tasks) {
      if (t.checked) selected += 1;
      else {
        excluded += 1;
        if (!firstExcluded) firstExcluded = t.name;
      }
    }
  }
  return {
    errors,
    categories,
    stats: { categories: categories.length, selected, excluded },
    firstExcluded,
  };
}
