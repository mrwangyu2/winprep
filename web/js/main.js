// 应用入口：启动流程、视图注册、跨视图工作流与启动诊断
import { apiProxy, waitBackend } from "./api.js";
import { reportDiag, setStage } from "./diag.js";
import { $, toast, withBusy } from "./ui.js";
import { state, setBasic } from "./state.js";
import { navigate, registerView } from "./router.js";
import { startAgent } from "./actions.js";
import { applyMachineInfo, bindShellEvents, showFatalError } from "./views/shell.js";
import { renderHome, refreshHomeBasic, bindHomeEvents } from "./views/home.js";
import { renderBasic, refreshBasicProbe, bindBasicEvents } from "./views/basic.js";
import { enterAiTasks, loadTasksMd, saveTasksMd, bindEditorEvents } from "./views/editor.js";
import { bindModelEvents, renderModelConfig } from "./views/model.js";
import { switchAiTab, bindAiTabEvents } from "./views/aitabs.js";
import { bindAgentEvents } from "./views/agent.js";
import { enterExec, leaveExec, bindExecEvents } from "./views/exec.js";
import { bindHistoryEvents } from "./views/history.js";

function registerViews() {
  registerView("home", { enter: renderHome });
  registerView("basic", {
    enter: () => {
      renderBasic();
      refreshBasicProbe();
    },
  });
  registerView("aitasks", {
    enter: () => {
      switchAiTab(state.aiTab || "tasks");
      enterAiTasks();
    },
  });
  registerView("agent", { enter: enterExec, leave: leaveExec });
}

/** AI 任务页的跨视图工作流：保存并重新规划 / 取消并回到执行。 */
function bindWorkflowEvents() {
  $("#ai-save-btn").addEventListener("click", () =>
    withBusy("#ai-save-btn", "保存中…", async () => {
      try {
        if (await saveTasksMd()) await startAgent();
      } catch (e) {
        toast("保存失败：" + e.message, "bad");
      }
    })
  );
  $("#ai-cancel-btn").addEventListener("click", async () => {
    try {
      await loadTasksMd();
    } catch (e) {
      /* ignore */
    }
    navigate("agent");
  });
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
    setBasic(boot.basic);
    state.defaultGoal = boot.default_goal || "";
    state.tasksPath = boot.tasks_path || "";
    if (boot.model) renderModelConfig(boot.model);
    applyMachineInfo(state.machine);

    // 首页默认任务目标
    const prompt = $("#home-prompt");
    prompt.value = state.defaultGoal || "";
    state.lastGoal = state.defaultGoal || "";

    setStage("bind");
    registerViews();
    bindShellEvents();
    bindHomeEvents();
    bindBasicEvents();
    bindAiTabEvents();
    bindEditorEvents();
    bindModelEvents();
    bindAgentEvents();
    bindExecEvents();
    bindHistoryEvents();
    bindWorkflowEvents();
    navigate("home");
    setStage("ready");

    // 后台静默刷新一次基础配置（保证「最近一次运行」为最新）
    refreshHomeBasic();

    // 回报启动状态（诊断 / 冒烟测试用）
    reportDiag({
      crumb: ($("#crumb") || {}).textContent || "",
      mods: document.querySelectorAll("#home-mods .mod").length,
      nav: document.querySelectorAll(".nav-item").length,
      prompt: ($("#home-prompt") || {}).value || "",
    });
  } catch (e) {
    window.__winprepErrors.push("init(" + window.__winprepStage + "): " + String((e && e.stack) || e));
    reportDiag({ fatal: String((e && e.message) || e) });
  }
}
