// 视图导航：切换 .view 显隐、侧栏高亮、面包屑与视图生命周期（enter / leave）
import { $, $$ } from "./ui.js";
import { state } from "./state.js";
import { NAV_TITLES } from "./constants.js";

const views = {};

/** 注册视图的生命周期：{ enter(), leave() }（均可省略）。 */
export function registerView(name, handlers) {
  views[name] = handlers || {};
}

export function navigate(view, opts) {
  const previous = views[state.view];
  if (previous && previous.leave) previous.leave();

  if (view === "aitasks") {
    state.aiTab = (opts && opts.aiTab) || "tasks";
  }
  state.view = view;
  $$(".view").forEach((el) => (el.hidden = el.id !== "view-" + view));
  $$(".nav-item").forEach((el) => el.classList.toggle("active", el.dataset.view === view));
  $("#crumb").textContent = NAV_TITLES[view] || "";

  const current = views[view];
  if (current && current.enter) current.enter();
}
