// 与 Python 后端的通信：本地 HTTP JSON 接口（不依赖 pywebview JS API 注入时序）
export const API_TOKEN = new URLSearchParams(window.location.search).get("token") || "";

export async function apiCall(method, params) {
  const res = await fetch("/api/" + encodeURIComponent(method), {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-WinPrep-Token": API_TOKEN },
    body: JSON.stringify({ params: params || [] }),
  });
  if (!res.ok) {
    let detail = "";
    try {
      const j = await res.json();
      detail = (j && j.error) || "";
    } catch (e) {
      /* ignore */
    }
    throw new Error(detail || "HTTP " + res.status);
  }
  const data = await res.json();
  if (!data || !data.ok) throw new Error((data && data.error) || "请求失败");
  return data.result;
}

export const apiProxy = new Proxy(
  {},
  {
    get: (_, name) => {
      // 避免被 Promise 当成 thenable（await apiProxy 时会读取 .then）
      if (typeof name !== "string" || name === "then") return undefined;
      return (...args) => apiCall(name, args);
    },
  }
);

export async function waitBackend() {
  const started = Date.now();
  let lastError = null;
  while (Date.now() - started < 20000) {
    try {
      const res = await fetch("/api/ping", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-WinPrep-Token": API_TOKEN },
        body: "{}",
      });
      if (res.ok) {
        const data = await res.json();
        if (data && data.ok) return apiProxy;
      } else {
        lastError = new Error("HTTP " + res.status);
      }
    } catch (e) {
      lastError = e;
    }
    await new Promise((r) => setTimeout(r, 150));
  }
  throw new Error(
    "无法连接到本地服务（Python 后端未响应）。请通过 run.bat 或 python app.py 启动，而不是直接用浏览器打开页面。" +
      (lastError ? "（" + lastError.message + "）" : "")
  );
}
