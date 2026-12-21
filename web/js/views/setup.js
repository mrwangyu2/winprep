// 基础配置：让 pi Agent 跑起来的 3 步向导
// 01 安装 pi Agent → 02 模型连接（含 hosts 绑定与 DeepSeek 官网兜底）→ 03 验证 pi Agent
import { apiProxy } from "../api.js";
import { state } from "../state.js";
import { $, patch, toast } from "../ui.js";
import { esc } from "../html.js";
import { ICONS } from "../icons.js";
import { navigate } from "../router.js";
import { refreshPiStatus, relaunchAsAdmin } from "./shell.js";
import {
  stepCardHtml,
  todoHtml,
  checkRowHtml,
  defRowHtml,
  resultHtml,
  busyHtml,
  checksHtml,
} from "./step-card.js";

let pollTimer = null;
let pollingStep = "";
let fallbackOpen = false;
const keyState = { real: "", revealed: false };

/** 还没执行时的结果行（按步骤）。 */
const IDLE_RESULT = {
  install_pi: "还没有执行 · 只有你点「执行这一步」才会改动系统",
  model: "还没有执行 · 只有你点「执行这一步」才会测试模型并写入 pi Agent 的配置",
  verify: "还没有执行 · 这一步只发一句话，不改动系统",
};

/** 卡片底部的说明（按步骤）。 */
const NOTES = {
  install_pi: "已经满足的步骤会自动跳过，不会重复安装，也不会改动系统",
  model: "hosts 已绑定时不会再改；缺少或绑错时先备份为 hosts.winprep.bak 再写入（需要管理员）",
  verify: "这一步只读，不会改动系统；以后随时可以回来重新验证",
  ready: "以后随时回到这里重新检查，已经满足的步骤不会重复执行",
};

const FOOT_DEFAULT = "全程先检查再动手 · 每一步的结果都会记下来";
const FOOT_MODEL = "全程先检查再动手 · hosts 已绑定时不会再改，缺少或绑错时先备份为 hosts.winprep.bak 再写入（需要管理员）";

/* ------------------------------------------------------------- 渲染 */
function stepperHtml(steps) {
  return steps
    .map(
      (s) =>
        '<div class="ss" data-state="' + esc(s.state) + '"><span class="ss-no">' + esc(s.no) +
        '</span><span class="ss-text"><div class="ss-title">' + esc(s.title) +
        '</div><div class="ss-desc">' + esc(s.desc) +
        '</div></span><span class="ss-label"></span></div>'
    )
    .join("");
}

/** 卡片当前展示的步骤：第一个未完成且未跳过的；否则第一个未完成的；全部完成则为空。 */
function focusStep(s) {
  return s.steps.find((x) => x.id === s.current) || s.steps.find((x) => x.state !== "done") || null;
}

function clock(value) {
  return String(value || "").split(" ")[1] || "";
}

function hostOf(url) {
  try {
    return new URL(url).host;
  } catch (e) {
    return String(url || "").replace(/^https?:\/\//, "").replace(/\/.*$/, "");
  }
}

/** 后端的 hosts 探测文本 → 「ai.sohuno.com → 10.32.73.66 · api.ai.sohuno.com → 10.32.73.46」。 */
function hostsText(detail) {
  const raw = String(detail || "");
  if (!raw.startsWith("hosts ")) return raw || "尚未检测";
  const body = raw.slice("hosts ".length);
  const cut = body.indexOf("：");
  const rest = cut >= 0 ? body.slice(cut + 1) : "";
  if (!rest) return raw;
  return rest.replace(/=/g, " → ").replace(/[、；]/g, " · ");
}

function readonlyField(label, id, value) {
  return (
    '<label class="field"><span class="field-label">' + esc(label) +
    '</span><input class="field-input mono" id="' + id + '" value="' + esc(value || "") +
    '" readonly tabindex="-1"></label>'
  );
}

function fallbackHtml(step) {
  const f = step.fallback || {};
  return (
    '<div class="fb">' +
    '<div class="fb-h">' + ICONS.warn + "<b>改用 DeepSeek 官网</b><span>同一个模型 " + esc(f.api_name || "") +
    "，填入你的 API Key 就能继续</span></div>" +
    '<div class="fb-grid">' +
    readonlyField("Base URL", "fb-base", f.base_url) +
    '<label class="field"><span class="field-label">API Key</span>' +
    '<span class="field-box"><input id="fb-key" type="password" placeholder="粘贴你的 DeepSeek API Key" ' +
    'autocomplete="off" spellcheck="false"><span class="field-eye" data-act="fb-eye" title="显示 / 隐藏">' +
    ICONS.eye + "</span></span></label>" +
    "</div>" +
    '<div class="fb-help">还没有 Key？到 <a href="' + esc(f.api_key_url) + '" target="_blank" rel="noreferrer">' +
    esc(hostOf(f.api_key_url)) + "</a> 申请 · Key 只保存在这台电脑上</div>" +
    "</div>"
  );
}

function modelDetailHtml(step) {
  const h = step.hosts || {};
  const d = step.default || {};
  const raw = String(h.detail || "");
  let html = defRowHtml({
    tag: "hosts",
    url: hostsText(raw),
    model: "",
    state: h.ok ? "ok" : "fault",
    label: h.ok ? "已绑定" : /不一致/.test(raw) ? "绑定不一致" : "缺少绑定",
  });
  html += defRowHtml({
    tag: d.is_fallback ? "当前" : "默认",
    url: d.base_url || "—",
    model: d.api_name || "",
    state: d.state === "wait" ? "" : d.state || "",
    label: { ok: "可连", fault: "连不上" }[d.state] || "未测试",
  });
  if (fallbackOpen) html += fallbackHtml(step);
  return html;
}

function verifyDetailHtml(step) {
  const failed = step.result && !step.result.ok;
  return (
    checkRowHtml({
      tag: "先检查",
      text: "pi Agent 能不能正常应答",
      res: failed ? "上次没有通过" : "还没有试过",
      cls: failed ? "fault" : "wait",
    }) + todoHtml(step.rows)
  );
}

function resultHtmlFor(step, s, busy) {
  if (busy) return busyHtml("正在执行这一步…", s.busy.log);
  if (step.id === "model" && fallbackOpen) {
    const h = step.hosts || {};
    const d = step.default || {};
    return resultHtml(
      (h.ok ? "hosts 已绑定" : "hosts 缺少绑定") + " · 默认模型连不上（" + (d.detail || "未知原因") +
      "）· 换成 DeepSeek 官网并测试通过，这一步才算完成",
      "fault"
    );
  }
  const r = step.result;
  if (r) return resultHtml(r.message || (r.ok ? "这一步已完成" : "这一步没有通过"), r.ok ? "ok" : "fault");
  if (step.state === "skipped") return resultHtml("已跳过这一步 · 随时可以回来执行");
  return resultHtml(IDLE_RESULT[step.id] || "");
}

function actionsHtml(step, s, busy, primary, admin) {
  if (busy) return '<button class="btn primary" disabled>执行中…</button>';
  const id = ' data-step="' + esc(step.id) + '"';
  let html = '<button class="btn primary" data-act="run"' + id + ">" + ICONS.play + esc(primary) + "</button>";
  if (step.state === "skipped") {
    html += '<button class="btn ghost" data-act="unskip"' + id + ">取消跳过</button>";
  } else {
    html += '<button class="btn ghost" data-act="skip"' + id + ">跳过这一步</button>";
  }
  if (admin) {
    html += '<button class="btn secondary" data-act="relaunch">' + ICONS.shield + "以管理员身份重启</button>";
  }
  return html;
}

function stepCardFor(s) {
  const step = focusStep(s);
  if (!step) return readyCardHtml(s);
  const busy = !!(s.busy && s.busy.step_id === step.id);
  const model = step.id === "model";
  const primary = model && fallbackOpen ? "测试并保存" : "执行这一步";
  const admin = model && !s.admin && (!step.hosts || !step.hosts.ok || step.needs_admin);
  let detail;
  if (model) detail = modelDetailHtml(step);
  else if (step.id === "verify") detail = verifyDetailHtml(step);
  else detail = todoHtml(step.rows);
  return stepCardHtml({
    step: "第 " + parseInt(step.no, 10) + " 步",
    total: "共 " + s.total + " 步",
    title: step.title,
    lead: step.lead,
    detail,
    result: resultHtmlFor(step, s, busy),
    actions: actionsHtml(step, s, busy, primary, admin),
  });
}

function readyCardHtml(s) {
  const pi = s.pi || {};
  const install = s.steps.find((x) => x.id === "install_pi") || {};
  const model = s.steps.find((x) => x.id === "model") || {};
  const verify = s.steps.find((x) => x.id === "verify") || {};
  const d = model.default || {};
  const h = model.hosts || {};
  const resultAt = (step) => clock(step.result && step.result.at);
  const detail = checksHtml([
    ["pi Agent", (pi.version || "") + " 已安装", resultAt(install)],
    ["模型", (d.api_name || "") + " · " + hostOf(d.base_url) + (h.ok ? "（hosts 已绑定）" : "（hosts 缺少绑定）"), resultAt(model)],
    ["验证", "pi Agent 正常应答", clock(verify.verified_at)],
  ]);
  return stepCardHtml({
    step: "完成",
    total: "共 " + s.total + " 步",
    title: "pi Agent 已就绪",
    lead: s.total + " 步全部完成，现在可以把任务交给它了。",
    detail,
    result: resultHtml("最近检查 " + clock(verify.verified_at) + " · 全部满足", "ok"),
    actions:
      '<button class="btn primary" data-act="go-ai">' + ICONS.arrow + "去 AI 执行</button>" +
      '<button class="btn ghost" data-act="recheck">重新检查</button>',
  });
}

function noteHtml(s) {
  const step = focusStep(s);
  if (step && step.id === "model" && fallbackOpen) return ""; // 兜底展开时不显示说明条
  const key = step ? step.id : "ready";
  return ICONS.shield + "<span><b>可以放心重复执行</b> · " + esc(NOTES[key] || "") + "</span>";
}

export function renderSetup() {
  const s = state.setup;
  if (!s) return;
  refreshPiStatus();

  const pill = $("#setup-pill");
  pill.className = "pill " + (s.all_done ? "ok" : s.ready ? "active" : "pending");
  pill.textContent = s.ready + " / " + s.total + " 已就绪";
  $("#setup-sub").textContent = s.all_done
    ? s.total + " 步全部完成。pi Agent 已经可以接收任务，接下来到「AI 执行」里把任务交给它。"
    : "一共 " + s.total + " 步，一次只做一步。做完自动进入下一步，已经满足的步骤会自动跳过。";

  // 默认模型连不上时展开 DeepSeek 官网兜底
  const model = s.steps.find((x) => x.id === "model");
  fallbackOpen = !!(model && model.default && model.default.state === "fault");

  patch($("#setup-stepper"), stepperHtml(s.steps));
  patch($("#setup-card"), stepCardFor(s));
  patch($("#setup-note"), noteHtml(s));
  const foot = $("#setup-foot");
  if (foot) foot.textContent = fallbackOpen ? FOOT_MODEL : FOOT_DEFAULT;

  const key = $("#fb-key");
  if (key) {
    key.type = keyState.revealed ? "text" : "password";
    key.value = keyState.real;
    const eye = key.parentElement.querySelector(".field-eye");
    if (eye) eye.innerHTML = keyState.revealed ? ICONS.eyeOff : ICONS.eye;
  }
}

/* ------------------------------------------------------------- 动作 */
function stopPolling() {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = null;
}

function startPolling() {
  stopPolling();
  pollTimer = setInterval(async () => {
    try {
      const s = await apiProxy.setup_state(false);
      state.setup = s;
      renderSetup();
      if (s.busy) return;
      stopPolling();
      state.setup = await apiProxy.setup_state(true); // 结束后重新探测一次
      renderSetup();
      const step = state.setup.steps.find((x) => x.id === pollingStep);
      const r = step && step.result;
      if (r && r.message) toast(r.message, r.ok ? "ok" : "bad");
    } catch (e) {
      stopPolling();
      toast("读取基础配置状态失败：" + e.message, "bad");
    }
  }, 1000);
}

async function runStep(stepId) {
  const s = state.setup;
  const step = s && s.steps.find((x) => x.id === stepId);
  if (!step) return;
  let payload = null;
  if (stepId === "model" && fallbackOpen) {
    const key = (($("#fb-key") || {}).value || keyState.real || "").trim();
    if (!key) {
      toast("请先粘贴 DeepSeek API Key", "bad");
      const input = $("#fb-key");
      if (input) input.focus();
      return;
    }
    keyState.real = key;
    payload = { base_url: step.fallback.base_url, api_key: key, api_name: step.fallback.api_name };
  }
  try {
    if (step.state === "skipped") await apiProxy.setup_skip(stepId, false);
    const res = await apiProxy.setup_run(stepId, payload);
    state.setup = res.state || state.setup;
    if (!res.ok) {
      toast(res.message || "现在不能执行这一步", "bad");
      renderSetup();
      return;
    }
    pollingStep = stepId;
    renderSetup();
    startPolling();
  } catch (e) {
    toast("执行失败：" + e.message, "bad");
  }
}

async function skipStep(stepId, skipped) {
  try {
    const res = await apiProxy.setup_skip(stepId, skipped);
    if (res.state) state.setup = res.state;
    renderSetup();
  } catch (e) {
    toast("操作失败：" + e.message, "bad");
  }
}

async function recheck() {
  try {
    state.setup = await apiProxy.setup_state(true);
    renderSetup();
    toast("已重新检查", "ok");
  } catch (e) {
    toast("重新检查失败：" + e.message, "bad");
  }
}

export function bindSetupEvents() {
  $("#view-setup").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-act]");
    if (!btn) return;
    const act = btn.dataset.act;
    const stepId = btn.dataset.step;
    if (act === "run") runStep(stepId);
    else if (act === "skip") skipStep(stepId, true);
    else if (act === "unskip") skipStep(stepId, false);
    else if (act === "relaunch") relaunchAsAdmin();
    else if (act === "go-ai") navigate("ai");
    else if (act === "recheck") recheck();
    else if (act === "fb-eye") {
      keyState.revealed = !keyState.revealed;
      renderSetup();
    }
  });
  $("#view-setup").addEventListener("input", (e) => {
    if (e.target && e.target.id === "fb-key") keyState.real = e.target.value;
  });
}

/* ------------------------------------------------------------- 生命周期 */
export function enterSetup() {
  renderSetup(); // 先用启动时的占位状态，避免空白
  apiProxy
    .setup_state(true)
    .then((s) => {
      state.setup = s;
      renderSetup();
      if (s.busy) startPolling();
    })
    .catch((e) => toast("读取基础配置失败：" + e.message, "bad"));
}

export function leaveSetup() {
  stopPolling();
}
