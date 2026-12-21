// 任务执行页顶部的准备条：网络（翻墙）+ 模型；点「配置」展开同样式的步骤卡
import { apiProxy } from "../api.js";
import { state, emit } from "../state.js";
import { $, patch, toast } from "../ui.js";
import { esc } from "../html.js";
import { ICONS } from "../icons.js";
import { relaunchAsAdmin } from "./shell.js";
import { stepCardHtml, todoHtml, resultHtml, busyHtml } from "./step-card.js";

let pollTimer = null;

function hostOf(url) {
  try {
    return new URL(url).host;
  } catch (e) {
    return String(url || "").replace(/^https?:\/\//, "").replace(/\/.*$/, "");
  }
}

function stripHtml(net, model) {
  const checked = !!(net && net.checked);
  const label = checked ? net.label : "正在检测网络…";
  const m = model || {};
  const modelText = m.api_name ? m.api_name + " · " + hostOf(m.base_url) : "尚未配置";
  // 卡片展开时不再显示「配置」按钮（由卡片里的「先跳过」收起）
  const action = state.netOpen ? "" : '<button class="btn secondary sm" data-act="net-toggle">配置</button>';
  return (
    '<span class="ps-ic">' + ICONS.globe + '</span><span class="ps-name">网络（翻墙）</span><span class="ps-dot"></span>' +
    '<span class="ps-val">' + esc(label) + "</span>" + action + '<span class="ps-gap"></span>' +
    '<span class="ps-sep"></span><span class="ps-ic">' + ICONS.bot + '</span><span class="ps-name">模型</span>' +
    '<span class="ps-val mono">' + esc(modelText) + "</span>"
  );
}

function netCardHtml(net) {
  const detail = todoHtml(net.rows || []);

  const busy = !!net.busy;
  const r = net.result;
  let result = "";
  if (busy) {
    result = busyHtml("正在检查并准备网络…", net.busy.log);
  } else if (r) {
    result = resultHtml(r.message || "", r.ok ? "ok" : "fault");
  } else if (net.checked) {
    result = net.ok
      ? resultHtml(net.detail || "海外站点可以访问", "ok")
      : resultHtml(
          "海外站点连不上（" + (net.detail || "超时") + "）· 开启代理后点「执行这一步」重新验证",
          "fault"
        );
  }

  let actions;
  if (busy) {
    actions = '<button class="btn primary" disabled>执行中…</button>';
  } else {
    actions =
      '<button class="btn primary" data-act="net-run">' + ICONS.play + "执行这一步</button>" +
      '<button class="btn ghost" data-act="net-toggle">先跳过</button>';
    if (!net.admin) {
      actions += '<button class="btn secondary" data-act="relaunch">' + ICONS.shield + "以管理员身份重启</button>";
    }
  }

  return stepCardHtml({
    step: "准备项",
    total: "AI 执行",
    title: "网络（翻墙）",
    lead: "pi Agent 装软件时要访问 GitHub、winget 等海外站点。安装 BoostNet 或 Ninja Desktop 客户端并开启代理；登录和订阅由你自己完成。",
    detail,
    result,
    actions,
  });
}

export function renderNet() {
  const net = state.net;
  const strip = $("#prep-strip");
  patch(strip, stripHtml(net, state.model));
  strip.dataset.net = net && net.checked ? (net.ok ? "ok" : "fault") : "";
  const card = $("#net-card");
  card.hidden = !state.netOpen;
  patch(card, state.netOpen ? netCardHtml(net || {}) : "");
  const work = $("#pane-exec .work");
  if (work) work.hidden = state.netOpen; // 展开时专注做这一件事，关掉再回到任务
}

function stopPolling() {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = null;
}

function startPolling() {
  stopPolling();
  pollTimer = setInterval(async () => {
    try {
      const net = await apiProxy.net_state(false);
      state.net = net;
      renderNet();
      if (net.busy) return;
      stopPolling();
      state.net = await apiProxy.net_state(true);
      renderNet();
      const r = state.net.result;
      if (r && r.message) toast(r.message, r.ok ? "ok" : "bad");
    } catch (e) {
      stopPolling();
      toast("读取网络状态失败：" + e.message, "bad");
    }
  }, 1000);
}

async function runNet() {
  try {
    const res = await apiProxy.net_run();
    if (res.state) state.net = res.state;
    if (!res.ok) {
      toast(res.message || "现在不能执行", "bad");
      renderNet();
      return;
    }
    renderNet();
    startPolling();
  } catch (e) {
    toast("执行失败：" + e.message, "bad");
  }
}

/** 进入任务执行页：探测一次网络与模型（不阻塞界面）。 */
export function enterNet() {
  renderNet();
  apiProxy
    .net_state(true)
    .then((net) => {
      state.net = net;
      renderNet();
      if (net.busy) startPolling();
    })
    .catch(() => {});
  apiProxy
    .get_model_config()
    .then((model) => {
      state.model = model;
      renderNet();
    })
    .catch(() => {});
}

export function leaveNet() {
  stopPolling();
}

export function bindNetEvents() {
  const onClick = (e) => {
    const btn = e.target.closest("[data-act]");
    if (!btn) return;
    const act = btn.dataset.act;
    if (act === "net-toggle") {
      state.netOpen = !state.netOpen;
      renderNet();
      emit("net:changed");
    } else if (act === "net-run") {
      runNet();
    } else if (act === "relaunch") {
      relaunchAsAdmin();
    }
  };
  $("#prep-strip").addEventListener("click", onClick);
  $("#net-card").addEventListener("click", onClick);
}
