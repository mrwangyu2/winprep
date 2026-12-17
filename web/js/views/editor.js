// AI 任务 · 任务清单编辑器：加载/保存、脏状态与输入事件
// （行号/高亮/滚动同步在 editor-mechanics.js，解析面板在 parse-panel.js；
//   「保存并重新规划」「取消」两个跨视图工作流由 main.js 绑定）
import { apiProxy } from "../api.js";
import { state } from "../state.js";
import { $, showModal, toast } from "../ui.js";
import { esc } from "../html.js";
import { parseMarkdownJS } from "../markdown-parse.js";
import { renderEditor, syncEditorScroll } from "./editor-mechanics.js";
import { renderParse } from "./parse-panel.js";

export function updateAiState() {
  const dirty = state.mdDirty;
  const pill = $("#ai-dirty-pill");
  if (pill) pill.hidden = !dirty;
  const stateEl = $("#ai-file-state");
  if (stateEl) {
    stateEl.className = "ed-state" + (dirty ? "" : " saved");
    stateEl.innerHTML = '<span class="ed-dot"></span>' + (dirty ? "未保存" : "已保存");
  }
}

export async function loadTasksMd() {
  const res = await apiProxy.get_tasks_md();
  state.mdSaved = res.content;
  state.tasksPath = res.path;
  state.mdDirty = false;
  state.mdLoaded = true;
  const input = $("#ed-input");
  input.value = res.content;
  input.scrollTop = 0;
  input.scrollLeft = 0;
  input.selectionStart = input.selectionEnd = 0;
  renderEditor();
  renderParse();
  updateAiState();
}

export async function enterAiTasks() {
  if (!state.mdLoaded || !state.mdDirty) {
    try {
      await loadTasksMd();
    } catch (e) {
      toast("读取任务清单失败：" + e.message, "bad");
    }
  } else {
    renderEditor();
    renderParse();
    updateAiState();
  }
}

/** 校验并保存清单；成功返回 true（不会启动执行，由调用方决定后续动作）。 */
export async function saveTasksMd() {
  const input = $("#ed-input");
  const content = input.value;
  const parsed = parseMarkdownJS(content);
  if (parsed.errors.length) {
    showModal(
      "无法保存：清单格式有误",
      parsed.errors.map((e) => "<p>" + esc(e) + "</p>").join(""),
    );
    toast("清单格式有误，请先修正", "bad");
    return false;
  }
  const res = await apiProxy.save_tasks_md(content);
  if (!res.ok) {
    showModal(
      "无法保存：清单格式有误",
      (res.errors || []).map((e) => "<p>" + esc(e) + "</p>").join("")
    );
    toast("保存失败", "bad");
    return false;
  }
  state.mdSaved = content;
  state.mdDirty = false;
  updateAiState();
  toast("已保存，AI 将按新清单执行", "ok");
  return true;
}

export function bindEditorEvents() {
  const input = $("#ed-input");
  let rafPending = false;
  const scheduleRender = () => {
    if (rafPending) return;
    rafPending = true;
    requestAnimationFrame(() => {
      rafPending = false;
      renderEditor();
      renderParse();
    });
  };
  input.addEventListener("input", () => {
    state.mdDirty = input.value !== state.mdSaved;
    updateAiState();
    scheduleRender();
  });
  input.addEventListener("scroll", syncEditorScroll);
  const onCaret = () => {
    if (state.view === "aitasks") scheduleRender();
  };
  input.addEventListener("keyup", onCaret);
  input.addEventListener("click", onCaret);
  input.addEventListener("keydown", (e) => {
    if (e.key === "Tab") {
      e.preventDefault();
      const s = input.selectionStart,
        t = input.selectionEnd;
      input.value = input.value.slice(0, s) + "  " + input.value.slice(t);
      input.selectionStart = input.selectionEnd = s + 2;
      state.mdDirty = input.value !== state.mdSaved;
      updateAiState();
      scheduleRender();
    }
  });
}
