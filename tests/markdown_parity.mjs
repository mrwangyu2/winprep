// 用法：node tests/markdown_parity.mjs <markdown-parse.js> <fixture.md> <expected.json>
// 比较前端解析器（web/js/markdown-parse.js）与后端解析器的 errors / stats / categories 是否一致。
// expected.json 由 tests/test_markdown_parity.py 根据 winprep.task_parser.parse_markdown 生成。
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const [, , modulePath, fixturePath, expectedPath] = process.argv;
const { parseMarkdownJS } = await import(pathToFileURL(modulePath).href);
const parsed = parseMarkdownJS(readFileSync(fixturePath, "utf8"));
const actual = {
  errors: parsed.errors,
  stats: parsed.stats,
  categories: parsed.categories.map((c) => ({
    title: c.title,
    tasks: c.tasks.map((t) => ({ checked: t.checked, name: t.name, sub: t.sub })),
  })),
};
const expected = JSON.parse(readFileSync(expectedPath, "utf8"));
process.stdout.write(
  JSON.stringify(actual) === JSON.stringify(expected) ? "MATCH" : "DIFF\n" + JSON.stringify(actual, null, 2)
);
