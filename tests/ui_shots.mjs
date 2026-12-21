// 界面截图脚本：用无头 Edge 打开本地服务（假 pi），走一遍 v2 主流程并逐个状态截图。
// 不需要桌面窗口，不启动任何 pi 进程，不改动系统。
//
// 用法：
//   node tests/ui_shots.mjs [输出目录]      （默认：系统临时目录下的 winprep-shots）
//
// 依赖：Node 22+（内置 WebSocket / fetch）、Edge、Python（tests/ui_smoke.py --serve）。
import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const OUT = resolve(process.argv[2] || join(tmpdir(), "winprep-shots"));
const EDGE =
  process.env.WINPREP_EDGE ||
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const PORT = 9300 + Math.floor(Math.random() * 500);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const STEPS = [
  { name: "01-setup", wait: 2500 },
  { name: "04-config", eval: `document.querySelector('.nav-item[data-view="ai"]').click()`, wait: 1500 },
  { name: "05-exec-idle", eval: `document.getElementById('ai-tab-exec').click()`, wait: 1500 },
  {
    name: "05-exec-ready",
    eval: `document.querySelector('#task-card [data-act="run-start"]').click()`,
    waitFor: `document.querySelector('#task-card [data-act="run-execute"]')`,
    wait: 400,
  },
  {
    // 长文案下的「先检查」行：说明与结论都很长时也不应挤成一竖排
    name: "05b-long-check",
    eval: `(function(){var t=document.querySelector('#tc-check .chk-text'),r=document.querySelector('#tc-check .chk-res');t.textContent='这 27 个预装应用是不是都已经从当前用户下卸载干净，包括小娜、天气、画图、计算器等全部包名';r.textContent='未完成 · 当前用户下仍有 8 个包存在，需要逐个卸载并清理注册表与安装目录残留';})()`,
  },
  {
    name: "06-confirm",
    eval: `document.querySelector('#task-card [data-act="run-execute"]').click()`,
    waitFor: `document.querySelector('#tc-foot .cfbar')`,
    wait: 400,
  },
  {
    name: "07-executing",
    eval: `document.querySelector('#tc-foot [data-act="run-confirm"][data-arg="1"]').click()`,
    waitFor: `document.getElementById('tc-live-text').textContent.indexOf('正在执行') === 0`,
    wait: 600,
  },
  {
    name: "08-finished",
    waitFor: `document.querySelector('#task-card [data-act="run-start"]')`,
    wait: 500,
  },
  { name: "11-net", eval: `document.querySelector('#prep-strip [data-act="net-toggle"]').click()`, wait: 400 },
  {
    name: "10-history",
    eval: `document.querySelector('#net-card [data-act="net-toggle"]').click(); document.querySelector('#task-card [data-act="open-history"]').click()`,
    waitFor: `document.querySelectorAll('#history-rows .rr').length === 1`,
    wait: 500,
  },
  {
    name: "15-detail",
    eval: `document.querySelector('#history-rows .rr').click()`,
    waitFor: `!document.getElementById('history-detail').hidden`,
    wait: 500,
  },
];

function startServer() {
  return new Promise((resolveUrl, reject) => {
    const child = spawn("python", ["tests/ui_smoke.py", "--serve", "150"], {
      cwd: ROOT,
      stdio: ["ignore", "pipe", "inherit"],
    });
    let buffer = "";
    const timer = setTimeout(() => reject(new Error("本地服务启动超时")), 30000);
    child.stdout.setEncoding("utf-8");
    child.stdout.on("data", (chunk) => {
      buffer += chunk;
      const match = buffer.match(/UI_SMOKE_URL:\s*(\S+)/);
      if (match) {
        clearTimeout(timer);
        resolveUrl({ child, url: match[1] });
      }
    });
    child.on("exit", (code) => reject(new Error("本地服务提前退出：" + code)));
  });
}

function startEdge() {
  const profile = mkdtempSync(join(tmpdir(), "winprep-edge-"));
  const child = spawn(
    EDGE,
    [
      "--headless=new",
      `--remote-debugging-port=${PORT}`,
      `--user-data-dir=${profile}`,
      "--no-first-run",
      "--no-default-browser-check",
      "--disable-extensions",
      "--hide-scrollbars",
      "--window-size=1280,800",
      "about:blank",
    ],
    { stdio: "ignore" }
  );
  return child;
}

async function connect() {
  for (let i = 0; i < 100; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${PORT}/json/version`);
      const info = await res.json();
      return info.webSocketDebuggerUrl;
    } catch (e) {
      await sleep(150);
    }
  }
  throw new Error("无法连接无头 Edge 的调试端口");
}

class Cdp {
  constructor(ws) {
    this.ws = ws;
    this.id = 0;
    this.pending = new Map();
    ws.addEventListener("message", (ev) => {
      const msg = JSON.parse(ev.data);
      const entry = this.pending.get(msg.id);
      if (!entry) return;
      this.pending.delete(msg.id);
      if (msg.error) entry.reject(new Error(entry.method + ": " + msg.error.message));
      else entry.resolve(msg.result);
    });
  }

  send(method, params = {}, sessionId) {
    const id = ++this.id;
    const payload = { id, method, params };
    if (sessionId) payload.sessionId = sessionId;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject, method });
      this.ws.send(JSON.stringify(payload));
    });
  }
}

async function main() {
  mkdirSync(OUT, { recursive: true });
  const server = await startServer();
  const edge = startEdge();
  let failed = false;
  try {
    const ws = new WebSocket(await connect());
    await new Promise((resolveOpen, reject) => {
      ws.addEventListener("open", resolveOpen);
      ws.addEventListener("error", () => reject(new Error("调试连接失败")));
    });
    const cdp = new Cdp(ws);
    const { targetId } = await cdp.send("Target.createTarget", { url: "about:blank" });
    const { sessionId } = await cdp.send("Target.attachToTarget", { targetId, flatten: true });
    const send = (method, params) => cdp.send(method, params, sessionId);
    const evaluate = async (expression) => {
      const res = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
      if (res.exceptionDetails) {
        throw new Error(res.exceptionDetails.exception?.description || res.exceptionDetails.text);
      }
      return res.result.value;
    };

    await send("Page.enable");
    await send("Runtime.enable");
    const [vw, vh] = (process.env.WINPREP_SHOT_SIZE || "1280x800").split("x").map(Number);
    await send("Emulation.setDeviceMetricsOverride", {
      width: vw,
      height: vh,
      deviceScaleFactor: 1,
      mobile: false,
    });
    await send("Page.navigate", { url: server.url });

    for (const step of STEPS) {
      if (step.eval) await evaluate(step.eval);
      if (step.waitFor) {
        const deadline = Date.now() + 12000;
        let ok = false;
        while (Date.now() < deadline && !ok) {
          ok = await evaluate(`!!(${step.waitFor})`);
          if (!ok) await sleep(100);
        }
        if (!ok) throw new Error(`等待超时：${step.name}（${step.waitFor}）`);
      }
      if (step.wait) await sleep(step.wait);
      const shot = await send("Page.captureScreenshot", { format: "png" });
      const file = join(OUT, step.name + ".png");
      writeFileSync(file, Buffer.from(shot.data, "base64"));
      console.log("SHOT:", file);
    }
    const errors = await evaluate("JSON.stringify(window.__winprepErrors || [])");
    console.log("FRONTEND_ERRORS:", errors);
    if (JSON.parse(errors).length) failed = true;
    ws.close();
  } catch (e) {
    failed = true;
    console.error("UI_SHOTS_FAILED:", e.message);
  } finally {
    edge.kill();
    server.child.kill();
  }
  process.exit(failed ? 1 : 0);
}

main();
