// 全局界面状态与订阅
export const state = {
  view: "home",
  machine: null,
  basic: null,
  defaultGoal: "",
  lastGoal: "",
  tasksPath: "",
  // AI 任务编辑器
  mdSaved: "",
  mdDirty: false,
  mdLoaded: false,
  aiTab: "tasks",
  modelConfig: null,
  // pi Agent
  agent: null,
  agentEventsSeen: -1,
  // 执行页：当前标签（run 本次执行 / history 历史记录）
  agentTab: "run",
  // 执行历史
  history: null,
  historyFilter: "all",
  historyDetail: null,
};

const listeners = {};

export function on(topic, fn) {
  (listeners[topic] = listeners[topic] || []).push(fn);
}

export function emit(topic, payload) {
  (listeners[topic] || []).forEach((fn) => fn(payload));
}

/** 更新基本配置摘要并通知订阅者（首页 / 基本配置各自重绘，视图之间不互相调用）。 */
export function setBasic(summary) {
  state.basic = summary;
  emit("basic", summary);
}
