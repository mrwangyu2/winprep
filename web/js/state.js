// 全局界面状态与订阅
export const state = {
  view: "", // 当前视图（setup / ai）；空表示还没进入任何视图
  machine: null,
  tasksPath: "",

  // 基础配置（3 步向导）
  setup: null,

  // AI 执行
  aiTab: "config", // config 任务配置 / exec 任务执行
  aiPage: "main", // main / history 历史记录 / detail 运行详情

  // 任务配置（Markdown 清单）
  mdSaved: "",
  mdDirty: false,
  mdLoaded: false,

  // 模型连接（步骤 02 的当前配置，用于任务执行页的准备条）
  model: null,

  // 翻墙准备项
  net: null,
  netOpen: false,

  // 任务执行
  run: null,

  // 历史记录
  history: null,
  historyDetail: null,
};

const listeners = {};

export function on(topic, fn) {
  (listeners[topic] = listeners[topic] || []).push(fn);
}

export function emit(topic, payload) {
  (listeners[topic] || []).forEach((fn) => fn(payload));
}
