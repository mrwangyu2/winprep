// 外壳：侧栏与顶栏的本机信息、pi Agent 状态、导航、窗口按钮、弹窗关闭与致命错误页
import { apiProxy } from "../api.js";
import { $, closeModal, toast } from "../ui.js";
import { esc } from "../html.js";
import { navigate } from "../router.js";
import { state } from "../state.js";

export function applyMachineInfo(machine) {
  $("#sb-hostname").textContent = machine.hostname || "PC";
  $("#sb-os").textContent = machine.os || "";
  $("#sb-os").title = machine.os || "";
  const adminTag = $("#sb-admin");
  if (!machine.admin) {
    adminTag.innerHTML = adminTag.innerHTML.replace("管理员", "标准用户");
  }
  $("#sb-arch").textContent = machine.arch || "x64";
  const tbAdmin = $("#tb-admin");
  tbAdmin.classList.toggle("ok", !!machine.admin);
  tbAdmin.classList.toggle("warn", !machine.admin);
  $("#tb-admin-text").textContent = machine.admin_label || (machine.admin ? "管理员已授权" : "标准用户");
}

/** 侧栏底部的 pi Agent 状态：配置中 · n / N / 已就绪 / 执行中 / 有 n 项未通过。 */
export function applyPiStatus(setup, run) {
  const el = $("#sb-pi");
  const label = $("#sb-pi-label");
  if (!el || !setup) return;
  const pi = setup.pi || {};
  const status = run && run.status;
  const running = status === "checking" || status === "ready" || status === "confirming" || status === "executing";
  let stateName = "active";
  let text = "配置中 · " + setup.ready + " / " + setup.total;
  if (running) {
    stateName = "ok";
    text = "执行中";
  } else if (status === "paused") {
    stateName = "ok";
    text = "已暂停";
  } else if (status === "failed") {
    stateName = "ok";
    text = "有 " + ((run.counts && run.counts.failed) || 1) + " 项未通过";
  } else if (setup.all_done) {
    stateName = "ok";
    text = "已就绪";
  }
  el.dataset.state = stateName;
  label.textContent = text;
  label.title = pi.path || pi.error || "";
}

/** 按当前向导与运行状态刷新侧栏（向导页与任务执行页在重绘时调用）。 */
export function refreshPiStatus() {
  applyPiStatus(state.setup, state.run);
}

/** 以管理员身份重启 WinPrep（会先结束进行中的运行），随后关闭当前窗口。 */
export async function relaunchAsAdmin() {
  try {
    const res = await apiProxy.relaunch_admin();
    if (!res.ok) {
      toast(res.message || "无法以管理员身份重启", "bad");
      return;
    }
    toast("正在以管理员身份重启…", "ok");
    setTimeout(() => {
      Promise.resolve(apiProxy.window_control("close")).catch(() => {});
    }, 900);
  } catch (e) {
    toast("重启失败：" + e.message, "bad");
  }
}

export function bindShellEvents() {
  // 侧栏导航
  $("#nav").addEventListener("click", (e) => {
    const btn = e.target.closest(".nav-item");
    if (btn) navigate(btn.dataset.view);
  });

  // 窗口按钮
  const windowAction = (action) => {
    try {
      Promise.resolve(apiProxy.window_control(action)).catch(() => {});
    } catch (e) {
      /* ignore */
    }
  };
  $("#win-min").addEventListener("click", () => windowAction("minimize"));
  $("#win-max").addEventListener("click", () => windowAction("maximize"));
  $("#win-close").addEventListener("click", () => windowAction("close"));
  $(".wb-left").addEventListener("dblclick", () => windowAction("maximize"));

  // 弹窗
  $("#modal-root").addEventListener("click", (e) => {
    const closer = e.target.closest("[data-close]");
    if (!closer) return;
    if (closer.dataset.close === "mask" && e.target !== closer) return;
    closeModal();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeModal();
  });
}

export function showFatalError(message) {
  document.body.innerHTML =
    '<div style="height:100vh;display:flex;align-items:center;justify-content:center;background:#101514;color:#EFE9D8;font-family:Microsoft YaHei,Segoe UI,sans-serif">' +
    '<div style="max-width:560px;padding:28px 32px;background:#171E1C;border:1px solid #3E4E49;border-radius:12px;line-height:1.7">' +
    '<div style="font-size:18px;font-weight:600;margin-bottom:8px">工欲 WinPrep · 无法连接后端</div>' +
    '<div style="font-size:13px;color:#B5BEB6;white-space:pre-wrap">' + esc(message) + "</div>" +
    '<div style="margin-top:16px"><button onclick="location.reload()" style="height:34px;padding:0 14px;border-radius:8px;border:0;background:#F2B544;color:#1A1304;font-weight:600;cursor:pointer">重试</button></div>' +
    "</div></div>";
}
