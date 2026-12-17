// 诊断：记录前端运行时错误并回报给后端（冒烟测试 / 调试时可查看）
import { apiProxy } from "./api.js";

window.__winprepErrors = [];
window.__winprepStage = "boot";

export function setStage(stage) {
  window.__winprepStage = stage;
}

export const reportDiag = (extra) => {
  try {
    apiProxy
      .frontend_ready(
        Object.assign({ stage: window.__winprepStage, errors: window.__winprepErrors.slice() }, extra || {})
      )
      .catch(() => {});
  } catch (e) {
    /* ignore */
  }
};

window.addEventListener("error", (e) => {
  window.__winprepErrors.push(String((e && e.message) || e));
  reportDiag();
});
window.addEventListener("unhandledrejection", (e) => {
  window.__winprepErrors.push("unhandledrejection: " + String((e && e.reason) || e));
  reportDiag();
});
