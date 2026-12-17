// 执行页控制器：本次执行 / 历史记录 两个标签的切换与子视图生命周期
import { state, on } from "../state.js";
import { $ } from "../ui.js";
import { showExecHero } from "./exec-shell.js";
import { enterRun, leaveRun } from "./agent.js";
import { enterHistory, leaveHistory, loadHistory } from "./history.js";

export function switchAgentTab(tab) {
  const run = tab !== "history";
  state.agentTab = run ? "run" : "history";
  $("#agent-tab-run").classList.toggle("active", run);
  $("#agent-tab-history").classList.toggle("active", !run);
  $("#pane-run").hidden = !run;
  $("#pane-history").hidden = run;
  if (run) {
    leaveHistory();
    showExecHero("run");
    enterRun();
  } else {
    leaveRun();
    enterHistory();
  }
}

export async function enterExec() {
  await loadHistory();
  switchAgentTab(state.agentTab);
}

export function leaveExec() {
  leaveRun();
  leaveHistory();
}

export function bindExecEvents() {
  $("#agent-tab-run").addEventListener("click", () => switchAgentTab("run"));
  $("#agent-tab-history").addEventListener("click", () => switchAgentTab("history"));
  on("execTab", (tab) => switchAgentTab(tab));
  on("agentFinished", () => loadHistory());
}
