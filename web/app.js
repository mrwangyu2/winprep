// 工欲 WinPrep · 前端入口（ES Modules；逻辑拆分在 web/js/ 下）
import { init } from "./js/main.js";

if (document.readyState === "loading") {
  window.addEventListener("DOMContentLoaded", init);
} else {
  init();
}
