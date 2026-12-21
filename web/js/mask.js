// API Key 掩码（与后端 winprep.model_config.mask_key 保持同一套规则）
export function maskKey(key) {
  const k = String(key || "");
  if (!k) return "";
  if (k.length <= 6) return "•".repeat(k.length);
  return k.slice(0, 4) + "•".repeat(Math.max(4, k.length - 6)) + k.slice(-2);
}
