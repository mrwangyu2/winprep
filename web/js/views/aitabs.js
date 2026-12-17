// AI 任务页的两个标签：任务清单 / 模型连接
import { state } from "../state.js";
import { $ } from "../ui.js";
import { loadModelConfig } from "./model.js";

export function switchAiTab(tab) {
  state.aiTab = tab === "model" ? "model" : "tasks";
  const tasksTab = $("#ai-tab-tasks");
  const modelTab = $("#ai-tab-model");
  if (!tasksTab || !modelTab) return;
  tasksTab.classList.toggle("active", state.aiTab === "tasks");
  modelTab.classList.toggle("active", state.aiTab === "model");
  $("#pane-tasks").hidden = state.aiTab !== "tasks";
  $("#pane-model").hidden = state.aiTab !== "model";
  // 两个标签各有自己的标题区（任务清单 / 模型连接）
  const tasksHero = $("#ai-hero-tasks");
  const modelHero = $("#ai-hero-model");
  if (tasksHero) tasksHero.hidden = state.aiTab !== "tasks";
  if (modelHero) modelHero.hidden = state.aiTab !== "model";
  if (state.aiTab === "model" && !state.modelConfig) loadModelConfig();
}

export function bindAiTabEvents() {
  $("#ai-tab-tasks").addEventListener("click", () => switchAiTab("tasks"));
  $("#ai-tab-model").addEventListener("click", () => switchAiTab("model"));
}
