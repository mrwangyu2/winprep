// 应用入口：启动流程、视图注册与启动诊断
import { apiProxy, waitBackend } from "./api.js";
import { reportDiag, setStage } from "./diag.js";
import { $ } from "./ui.js";
import { state } from "./state.js";
import { navigate, registerView } from "./router.js";
import { applyMachineInfo, applyPiStatus, bindShellEvents, showFatalError } from "./views/shell.js";
import { enterSetup, leaveSetup, bindSetupEvents } from "./views/setup.js";
import { bindAiEvents, enterAi, leaveAi } from "./views/ai.js";
import { bindEditorEvents } from "./views/editor.js";
import { bindRunEvents } from "./views/run.js";
import { bindNetEvents } from "./views/net-prep.js";
import { bindHistoryEvents } from "./views/history.js";

function registerViews() {
  registerView("setup", { enter: enterSetup, leave: leaveSetup });
  registerView("ai", { enter: enterAi, leave: leaveAi, reenter: enterAi });
}

export async function init() {
  try {
    setStage("waitBackend");
    await waitBackend();
  } catch (e) {
    window.__winprepErrors.push("waitBackend: " + e.message);
    reportDiag({ fatal: "waitBackend: " + e.message });
    showFatalError(e.message);
    return;
  }

  try {
    setStage("get_boot");
    const boot = await apiProxy.get_boot();
    setStage("apply_boot");
    state.machine = boot.machine;
    state.setup = boot.setup;
    state.model = boot.model;
    state.net = boot.net;
    state.tasksPath = boot.tasks_path || "";
    applyMachineInfo(state.machine);
    applyPiStatus(state.setup);
    // 标题与版本号都由后端拼好（winprep.app_title / version_label），前端不重复维护
    if (boot.version_label) {
      const verEl = $("#wb-ver");
      if (verEl) verEl.textContent = boot.version_label;
    }
    if (boot.title) document.title = boot.title;

    setStage("bind");
    registerViews();
    bindShellEvents();
    bindSetupEvents();
    bindAiEvents();
    bindEditorEvents();
    bindRunEvents();
    bindNetEvents();
    bindHistoryEvents();
    navigate("setup"); // 没有首页，打开即「基础配置」
    setStage("ready");

    // 回报启动状态（诊断 / 冒烟测试用）
    reportDiag({
      crumb: ($("#crumb") || {}).textContent || "",
      nav: document.querySelectorAll(".nav-item").length,
      steps: document.querySelectorAll("#setup-stepper .ss").length,
      view: state.view,
    });
  } catch (e) {
    window.__winprepErrors.push("init(" + window.__winprepStage + "): " + String((e && e.stack) || e));
    reportDiag({ fatal: String((e && e.message) || e) });
  }
}
