// AI 任务 · 模型连接标签（表单、预览、测试连接、保存、恢复默认）
import { apiProxy } from "../api.js";
import { state } from "../state.js";
import { $, showModal, toast, withBusy } from "../ui.js";
import { esc } from "../html.js";

export function maskKey(key) {
  const k = String(key || "");
  if (!k) return "";
  if (k.length <= 6) return "•".repeat(k.length);
  return k.slice(0, 4) + "•".repeat(Math.max(4, k.length - 6)) + k.slice(-2);
}

// API Key 输入框：平时只显示掩码（只读），点眼睛才显示真实 Key 并可编辑。
// 真实 Key 只存在 keyState.real 里，保存 / 测试都从这里取，不会把掩码当成 Key 存进去。
const keyState = { real: "", revealed: false };

function renderKeyField() {
  const input = $("#model-api-key");
  const masked = !keyState.revealed && keyState.real !== "";
  input.type = "text";
  input.readOnly = masked;
  input.value = masked ? maskKey(keyState.real) : keyState.real;
}

/** 标题区的连接状态胶囊：只有测试通过才显示「连接正常」。 */
function setConnPill(kind) {
  const pill = $("#model-conn-pill");
  if (pill) pill.hidden = kind !== "ok";
}

export function modelFormValues() {
  return {
    base_url: ($("#model-base-url").value || "").trim(),
    api_key: keyState.real.trim(),
    api_name: ($("#model-api-name").value || "").trim(),
  };
}

export function updateModelPreview() {
  const v = modelFormValues();
  $("#pv-base-url").textContent = v.base_url || "—";
  $("#pv-api-name").textContent = v.api_name || "—";
  $("#pv-api-key").textContent = (maskKey(v.api_key) || "—") + "（已隐藏）";
}

/** 任一连接字段被修改：上次的测试结果作废，撤下「连接正常」并回到未测试。 */
function markUntested() {
  setConnPill(null);
  setModelTestBox("neutral", "尚未测试", "点击「测试连接」验证接口是否可用");
}

export function setModelTestBox(kind, title, desc) {
  setConnPill(kind);
  const box = $("#model-test-box");
  box.className = "test-box" + (kind === "ok" ? "" : " " + kind);
  const ic = $("#model-test-ic");
  if (kind === "ok") {
    ic.innerHTML =
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6L9 17l-5-5"></path></svg>';
  } else if (kind === "fail") {
    ic.innerHTML =
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M18 6L6 18M6 6l12 12"></path></svg>';
  } else {
    ic.innerHTML =
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 12h-4l-3 9L9 3l-3 9H2"></path></svg>';
  }
  $("#model-test-title").textContent = title;
  $("#model-test-desc").textContent = desc;
}

export function renderModelConfig(cfg) {
  const c = cfg || {};
  state.modelConfig = c;
  $("#model-base-url").value = c.base_url || "";
  keyState.real = c.api_key || "";
  keyState.revealed = false;
  renderKeyField();
  $("#model-api-name").value = c.api_name || "";
  updateModelPreview();
  const d = c.defaults || {};
  $("#def-base-url").textContent = d.base_url || "—";
  $("#def-api-key").textContent = c.defaults_masked_key || maskKey(d.api_key || "");
  $("#def-api-name").textContent = d.api_name || "—";
  setModelTestBox("neutral", "尚未测试", "点击「测试连接」验证接口是否可用");
}

export async function loadModelConfig() {
  try {
    const cfg = await apiProxy.get_model_config();
    renderModelConfig(cfg);
  } catch (e) {
    toast("读取模型配置失败：" + e.message, "bad");
  }
}

export async function testModelConfig() {
  const v = modelFormValues();
  setModelTestBox("neutral", "测试中…", "正在请求模型接口，请稍候");
  try {
    const res = await apiProxy.test_model_config(v.base_url, v.api_key, v.api_name);
    if (res && res.ok) {
      const ms = res.latency_ms != null ? res.latency_ms : "--";
      setModelTestBox("ok", "连接测试通过", "模型 " + v.api_name + " · 延迟 " + ms + " ms · " + v.base_url);
    } else {
      const msg = (res && res.message) || "请检查 Base URL、API Key 与 api-name";
      setModelTestBox("fail", "连接测试失败", msg);
      toast(msg, "bad");
    }
  } catch (e) {
    setModelTestBox("fail", "连接测试失败", e.message || "请求失败");
    toast("连接测试失败：" + e.message, "bad");
  }
}

export async function saveModelConfig() {
  const v = modelFormValues();
  const res = await apiProxy.save_model_config(v.base_url, v.api_key, v.api_name);
  if (!res || !res.ok) {
    const errs = (res && res.errors) || ["保存失败"];
    showModal("无法保存模型配置", errs.map((e) => "<p>" + esc(e) + "</p>").join(""));
    toast("模型配置未保存", "bad");
    return;
  }
  renderModelConfig(res.config);
  setModelTestBox("neutral", "配置已保存", "仅保存在本机 · 可点「测试连接」验证接口是否可用");
  toast("模型配置已保存", "ok");
}

export async function resetModelConfig() {
  try {
    const cfg = await apiProxy.reset_model_config();
    renderModelConfig(cfg);
    setModelTestBox("neutral", "已恢复默认值", "Base URL / API Key / api-name 已还原为内置默认值");
    toast("已恢复默认模型配置", "ok");
  } catch (e) {
    toast("恢复默认失败：" + e.message, "bad");
  }
}

export function bindModelEvents() {
  const onFieldInput = () => {
    markUntested();
    updateModelPreview();
  };
  ["#model-base-url", "#model-api-name"].forEach((sel) => {
    const el = $(sel);
    if (el) el.addEventListener("input", onFieldInput);
  });
  const keyInput = $("#model-api-key");
  keyInput.addEventListener("input", () => {
    if (keyInput.readOnly) return; // 掩码状态下输入框只读，不接收输入
    keyState.real = keyInput.value;
    onFieldInput();
  });
  // 点眼睛时输入框会先失焦：这次失焦不自动打码，隐藏交给随后的 click 处理，
  // 否则 blur 先打码、click 又显示，眼睛就藏不住 Key 了。
  let eyePressed = false;
  const eye = $("#model-eye");
  eye.addEventListener("pointerdown", () => {
    eyePressed = true;
  });
  keyInput.addEventListener("blur", () => {
    if (eyePressed) return;
    if (keyState.revealed) {
      keyState.revealed = false;
      renderKeyField();
    }
  });
  eye.addEventListener("click", () => {
    eyePressed = false;
    keyState.revealed = !keyState.revealed;
    renderKeyField();
    if (keyState.revealed) {
      keyInput.focus();
      keyInput.select();
    }
  });
  $("#model-reset-btn").addEventListener("click", () =>
    withBusy("#model-reset-btn", "恢复中…", resetModelConfig)
  );
  $("#model-test-btn").addEventListener("click", () =>
    withBusy("#model-test-btn", "测试中…", testModelConfig)
  );
  $("#model-retest-btn").addEventListener("click", () =>
    withBusy("#model-retest-btn", "测试中…", testModelConfig)
  );
  $("#model-save-btn").addEventListener("click", () =>
    withBusy("#model-save-btn", "保存中…", async () => {
      try {
        await saveModelConfig();
      } catch (e) {
        toast("保存失败：" + e.message, "bad");
      }
    })
  );
}
