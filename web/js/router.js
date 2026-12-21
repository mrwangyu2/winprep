// 视图导航：切换 .view 显隐、侧栏高亮、面包屑与视图生命周期（enter / leave）
import { $, $$ } from "./ui.js";
import { state } from "./state.js";
import { NAV_TITLES } from "./constants.js";

const views = {};

/** 注册视图的生命周期：{ enter(), leave() }（均可省略）。 */
export function registerView(name, handlers) {
  views[name] = handlers || {};
}

export function navigate(view) {
  if (view === state.view) {
    // 再次点击当前导航项：回到这个视图的主页面（例如从历史记录回到任务执行）
    const again = views[view];
    if (again && again.reenter) again.reenter();
    return;
  }
  const previous = views[state.view];
  if (previous && previous.leave) previous.leave();

  state.view = view;
  $$(".view").forEach((el) => (el.hidden = el.id !== "view-" + view));
  $$(".nav-item").forEach((el) => el.classList.toggle("active", el.dataset.view === view));
  $("#crumb").textContent = NAV_TITLES[view] || "";

  const current = views[view];
  if (current && current.enter) current.enter();
}
