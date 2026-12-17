// 执行页的三个 hero（本次执行 / 历史列表 / 运行详情）切换
import { $ } from "../ui.js";

export function showExecHero(kind) {
  $("#agent-hero-run").hidden = kind !== "run";
  $("#agent-hero-list").hidden = kind !== "list";
  $("#agent-hero-detail").hidden = kind !== "detail";
}
