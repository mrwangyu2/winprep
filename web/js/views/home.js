// 首页视图：基本配置概览 + 一句话交给 AI
import { apiProxy } from "../api.js";
import { state, on, setBasic } from "../state.js";
import { $ } from "../ui.js";
import { esc } from "../html.js";
import { ICONS } from "../icons.js";
import { navigate } from "../router.js";
import { CAPS } from "../constants.js";
import { startAgent } from "../actions.js";

export function renderHome() {
  const summary = state.basic;
  if (!summary) return;
  const modsEl = $("#home-mods");
  modsEl.innerHTML = summary.modules
    .map((m) => {
      const all = m.ready === m.total;
      const iconClass = m.id === "network" ? "amber" : "green";
      const icon = m.id === "network" ? ICONS.globe : ICONS.sparkles;
      const duration = m.id === "network" ? "约 2 分钟" : "约 40 秒";
      const pill = all
        ? '<span class="pill ok">已就绪</span>'
        : '<span class="pill pending">待配置 ' + (m.total - m.ready) + " 步</span>";
      const btn = all
        ? '<button class="btn secondary sm" data-goto-basic>查看</button>'
        : '<button class="btn primary sm" data-goto-basic>' + ICONS.arrow + "开始配置</button>";
      return (
        '<div class="mod"><div class="mod-top">' +
        '<span class="mod-ic ' + iconClass + '">' + icon + "</span>" +
        '<div class="mod-text"><div class="mod-name">' + esc(m.title) + '</div><div class="mod-desc">' + esc(m.desc) + "</div></div>" +
        "</div>" +
        '<div class="mod-bottom"><span class="mod-meta">' +
        esc(m.total + " 步 · " + duration + " · " + m.ready + " / " + m.total + " 已就绪") +
        '</span><div class="mod-actions">' + pill + btn + "</div></div></div>"
      );
    })
    .join("");

  const lastEl = $("#home-last");
  const rows = (summary.last_run || [])
    .map(
      (r) =>
        '<div class="last-row"><span class="last-dot"></span><b>' + esc(r.time) + "</b><span>" + esc(r.text) + "</span></div>"
    )
    .join("");
  lastEl.innerHTML =
    '<div class="last-head">最近一次运行 · LAST RUN</div>' +
    (rows || '<div class="last-row"><span>还没有运行记录</span></div>') +
    '<div class="last-foot">全程只读检测，未写入任何系统设置。</div>';
}

export function renderCapabilities() {
  $("#home-caps").innerHTML = CAPS.map(
    (cap, i) =>
      '<div class="cap" data-cap="' + i + '"><span class="cap-ic">' + cap.icon + "</span>" +
      '<div><div class="cap-name">' + esc(cap.name) + '</div><div class="cap-desc">' + esc(cap.desc) + "</div></div>" +
      '<span class="cap-r">' + ICONS.chevron + "</span></div>"
  ).join("");
}

export async function refreshHomeBasic() {
  try {
    setBasic(await apiProxy.probe_all());
  } catch (e) {
    /* ignore */
  }
}

export function bindHomeEvents() {
  on("basic", renderHome);
  renderCapabilities();
  $("#view-home").addEventListener("click", (e) => {
    if (e.target.closest("[data-goto-basic]")) {
      navigate("basic");
      return;
    }
    const chip = e.target.closest(".chip");
    if (chip) {
      const prompt = $("#home-prompt");
      prompt.value = chip.dataset.goal || "";
      prompt.focus();
      return;
    }
    const cap = e.target.closest(".cap");
    if (cap) {
      const idx = Number(cap.dataset.cap);
      const goal = CAPS[idx] ? CAPS[idx].goal : "";
      $("#home-prompt").value = goal;
      startAgent(goal);
    }
  });
  $("#home-send").addEventListener("click", () => startAgent());
  $("#home-prompt").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      startAgent();
    }
  });
}
