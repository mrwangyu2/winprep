// 跨视图动作：一句话启动 pi Agent（首页输入框 / 任务清单保存后共用）
import { apiProxy } from "./api.js";
import { state } from "./state.js";
import { $, toast } from "./ui.js";
import { navigate } from "./router.js";

export async function startAgent(goal) {
  const g = (goal || "").trim() || ($("#home-prompt").value || "").trim() || state.defaultGoal;
  state.lastGoal = g;
  const sendBtn = $("#home-send");
  if (sendBtn) sendBtn.disabled = true;
  try {
    const snap = await apiProxy.agent_start(g);
    state.agent = snap;
    state.agentEventsSeen = -1;
    state.agentTab = "run";
    navigate("agent");
  } catch (e) {
    toast("启动失败：" + e.message, "bad");
  } finally {
    if (sendBtn) sendBtn.disabled = false;
  }
}
