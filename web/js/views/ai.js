// AI 执行页：标签切换（任务配置 / 任务执行）与页面状态（主页面 / 历史记录 / 运行详情）
import { state, emit, on } from "../state.js";
import { $ } from "../ui.js";
import { enterAiTasks } from "./editor.js";
import { enterExec, leaveExec } from "./run.js";

/** 按 state.aiTab / state.aiPage 显示对应的 hero 与面板。 */
export function showAiPage() {
  const main = state.aiPage === "main";
  const config = main && state.aiTab === "config";
  const exec = main && state.aiTab === "exec";
  $("#ai-hero-config").hidden = !config;
  $("#ai-hero-exec").hidden = !exec;
  $("#ai-hero-history").hidden = state.aiPage !== "history";
  $("#ai-hero-detail").hidden = state.aiPage !== "detail";
  $("#ai-tab-config").classList.toggle("active", config);
  $("#ai-tab-exec").classList.toggle("active", exec);
  $("#pane-config").hidden = !config;
  $("#pane-exec").hidden = !exec;
  $("#pane-history").hidden = main;
}

export function switchTab(tab) {
  if (state.aiTab !== tab) leaveExec();
  state.aiTab = tab;
  state.aiPage = "main";
  showAiPage();
  if (tab === "config") enterAiTasks();
  else enterExec();
}

/** 进入 AI 执行页：停在离开时的标签；从历史记录返回时回到主页面。 */
export function enterAi() {
  if (state.aiPage !== "main") state.aiPage = "main";
  switchTab(state.aiTab);
}

export function leaveAi() {
  leaveExec();
}

/** 打开历史记录列表（history.js 订阅 history:show）。 */
export function openHistory() {
  leaveExec();
  state.aiPage = "history";
  state.historyDetail = null;
  showAiPage();
  emit("history:show");
}

/** 打开一条运行详情（history.js 订阅 history:detail）。 */
export function openDetail(id) {
  leaveExec();
  state.aiPage = "detail";
  showAiPage();
  emit("history:detail", id);
}

export function bindAiEvents() {
  $("#ai-tab-config").addEventListener("click", () => switchTab("config"));
  $("#ai-tab-exec").addEventListener("click", () => switchTab("exec"));
  on("history:open", openHistory);
  on("ai:config", () => switchTab("config"));
}
