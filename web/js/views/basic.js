// 基本配置视图：模块步骤列表、只读预检、单步执行与一键修复
import { apiProxy } from "../api.js";
import { state, on, setBasic } from "../state.js";
import { $, showModal, toast, withBusy } from "../ui.js";
import { esc } from "../html.js";

const MODULE_PANELS = {
  network: { rows: "#net-rows", count: "#net-count" },
  ai: { rows: "#ai-rows", count: "#ai-count" },
};

export function renderBasic() {
  const summary = state.basic;
  if (!summary) return;
  summary.modules.forEach((mod) => {
    const panel = MODULE_PANELS[mod.id];
    if (!panel) return;
    const rowsEl = $(panel.rows);
    const countEl = $(panel.count);
    if (countEl) countEl.textContent = mod.steps.length + " 步 · " + mod.ready + " / " + mod.total + " 已就绪";
    let pendingSeen = false;
    rowsEl.innerHTML = mod.steps
      .map((step) => {
        let btnClass = "secondary";
        let label = "查看";
        if (!step.ok) {
          btnClass = pendingSeen ? "secondary" : "primary";
          pendingSeen = true;
          label = "执行";
        }
        const pill = step.ok
          ? '<span class="pill ok">已验证</span>'
          : '<span class="pill pending">待执行</span>';
        return (
          '<div class="cr" data-state="' + (step.ok ? "ok" : "pending") + '">' +
          '<div class="cr-top"><span class="cr-no">' + esc(step.no) + "</span>" +
          '<div class="cr-text"><div class="cr-name">' + esc(step.name) + '</div><div class="cr-desc">' + esc(step.desc) + "</div></div>" +
          '<div class="cr-state">' + pill + "</div></div>" +
          '<div class="cr-bottom"><code class="cr-probe">' + esc(step.probe) + "</code>" +
          '<div class="cr-act"><button class="btn ' + btnClass + ' sm" data-step-act="' + esc(step.id) + '">' + label + "</button></div></div></div>"
        );
      })
      .join("");
  });
  const aiMod = summary.modules.find((m) => m.id === "ai");
  if (aiMod) {
    const note = $("#ai-note-text");
    if (note) {
      if (aiMod.ready === aiMod.total) {
        note.innerHTML = "<b>全部就绪</b> · 检查时间 " + esc(summary.checked_at) + " · " + aiMod.total + " / " + aiMod.total + " 项已满足，无需改动";
      } else {
        note.innerHTML = "<b>待处理 " + (aiMod.total - aiMod.ready) + " 项</b> · 检查时间 " + esc(summary.checked_at) + " · 可单项执行或点「验证并修复」";
      }
    }
  }
}

export function findStep(stepId) {
  if (!state.basic) return null;
  for (const mod of state.basic.modules) {
    for (const step of mod.steps) if (step.id === stepId) return { step, mod };
  }
  return null;
}

export function showStepDetail(step) {
  showModal(
    step.name,
    '<dl class="modal-kv">' +
      "<dt>状态</dt><dd>" + (step.ok ? '<span class="pill ok">已验证</span>' : '<span class="pill pending">待执行</span>') + "</dd>" +
      "<dt>说明</dt><dd>" + esc(step.desc) + "</dd>" +
      "<dt>预检项</dt><dd><code>" + esc(step.probe) + "</code></dd>" +
      "<dt>预检结果</dt><dd>" + esc(step.detail) + "</dd>" +
      "</dl>"
  );
}

export async function refreshBasicProbe(silent = false) {
  try {
    setBasic(await apiProxy.probe_all());
    if (!silent) toast("预检完成：" + state.basic.stats.ready + " / " + state.basic.stats.total + " 项已满足", "ok");
  } catch (e) {
    if (!silent) toast("预检失败：" + e.message, "bad");
  }
}

export async function runStep(stepId, btn) {
  const found = findStep(stepId);
  if (!found) return;
  const { step } = found;
  const old = btn.innerHTML;
  btn.disabled = true;
  btn.textContent = "执行中…";
  try {
    const res = await apiProxy.run_step(stepId);
    if (res.summary) setBasic(res.summary);
    showModal(
      step.name + " · " + (res.ok ? "执行成功" : "执行未完成"),
      '<dl class="modal-kv"><dt>结果</dt><dd>' + esc(res.message || "") + "</dd></dl>"
    );
    toast(res.ok ? "已完成：" + step.name : "未完成：" + step.name, res.ok ? "ok" : "bad");
  } catch (e) {
    toast("执行失败：" + e.message, "bad");
  } finally {
    if (document.body.contains(btn)) {
      btn.innerHTML = old;
      btn.disabled = false;
    }
  }
}

export function showFixResults(res) {
  const rows = (res.results || [])
    .map((r) => {
      const cls = r.skipped ? "skip" : r.ok ? "ok" : "bad";
      const sym = r.skipped ? "–" : r.ok ? "✓" : "✕";
      return (
        '<div class="res-row"><span class="res-ic ' + cls + '">' + sym + "</span>" +
        '<div class="res-text"><b>' + esc(r.name) + "</b> <span>" + esc(r.message) + "</span></div></div>"
      );
    })
    .join("");
  const s = res.summary ? res.summary.stats : { ready: 0, total: 0 };
  showModal(
    "验证并修复结果 · " + s.ready + " / " + s.total + " 项已就绪",
    '<div class="modal-result">' + rows + "</div>"
  );
}

export function bindBasicEvents() {
  on("basic", renderBasic);
  $("#basic-probe-btn").addEventListener("click", () =>
    withBusy("#basic-probe-btn", "预检中…", () => refreshBasicProbe(false))
  );
  $("#basic-fix-btn").addEventListener("click", () =>
    withBusy("#basic-fix-btn", "验证并修复中…", async () => {
      try {
        const res = await apiProxy.fix_all();
        if (res.summary) setBasic(res.summary);
        showFixResults(res);
        toast(res.ok ? "验证并修复完成" : "部分步骤未完成，请查看结果", res.ok ? "ok" : "bad");
      } catch (e) {
        toast("执行失败：" + e.message, "bad");
      }
    })
  );
  $("#view-basic").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-step-act]");
    if (!btn) return;
    const found = findStep(btn.dataset.stepAct);
    if (!found) return;
    if (found.step.ok) showStepDetail(found.step);
    else runStep(found.step.id, btn);
  });
}
