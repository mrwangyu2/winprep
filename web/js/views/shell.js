// 外壳：侧栏与顶栏的本机信息、导航、窗口按钮、弹窗关闭与致命错误页
import { apiProxy } from "../api.js";
import { $, closeModal } from "../ui.js";
import { esc } from "../html.js";
import { navigate } from "../router.js";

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
