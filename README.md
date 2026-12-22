# 工欲 WinPrep · Windows 工作环境配置台

按 Doop 画布「工欲 WinPrep · Windows 工作环境配置台」的**精简版 v2**（页面：`精简版 v2 · pi Agent 就绪`）用 **Python + pywebview** 实现的 Windows 桌面应用。

> 名字取自「工欲善其事，必先利其器」。

主界面只有两部分：**基础配置**（让 pi Agent 跑起来的 3 步向导）和 **AI 执行**（配置任务清单 + 让 pi Agent 一步一步、幂等地执行）。任务由真实的 pi Agent（`@earendil-works/pi-coding-agent`）执行，不是演示后端。

## 界面（对应 Doop v2 的 16 个 Frame）

| 菜单 | 页面状态 | 说明 |
|---|---|---|
| 基础配置 | 第 1 步 安装 pi Agent | 需要 Node.js；没有就先装（winget），再用 npm 全局安装 pi Agent，复检 `pi --version` |
| 基础配置 | 第 2 步 模型连接 | 先确认 hosts 绑定（`ai.sohuno.com` / `api.ai.sohuno.com`），再测试模型接口；默认模型连不上时展开「改用 DeepSeek 官网」，粘贴自己的 API Key 后「测试并保存」 |
| 基础配置 | 第 3 步 验证 pi Agent | 给 pi Agent 发一句话「你好，请用一句话介绍你自己」，把回答显示出来 |
| 基础配置 | pi Agent 已就绪 | 3 步完成，主按钮「去 AI 执行」 |
| AI 执行 | 任务配置 | 编辑 `data/winprep-agent-tasks.md`（语法高亮 + 行号），右侧实时解析结果与 Markdown 语法速查；「保存」后生效，不立即执行 |
| AI 执行 | 任务执行 | 顶部准备条（网络翻墙 + 模型）；左侧任务列表（当前类别展开）；右侧当前任务卡：先检查 → 已完成则跳过 / 未完成则等「执行这一步」→ 需要时确认 → 执行；「pi Agent 执行信息」面板实时显示它在做什么；标题右侧「连续执行」开关与「暂停」；可暂停、终止；未通过时进入执行聚焦布局（隐藏侧栏 / 顶栏 / 页头 / 标签 / 准备条，卡片右上角为连续执行 / 暂停 / 终止），可重试或跳过；可随时重新执行 |
| AI 执行 | 历史记录 / 运行详情 / 空状态 | 每次运行的结果、用时与完整过程；可删除、清空、导出 Markdown |

视觉完全沿用 Doop 画布的设计 Token：深墨绿底 `#101514` + 象牙白字 `#EFE9D8` + 信号琥珀 `#F2B544`，字体 Space Grotesk / Geist / JetBrains Mono。

## 运行

```bash
pip install -r requirements.txt
python app.py
```

也可以直接双击或在终端执行 `run.bat`（会自动查找 Python、检查并按需安装 pywebview 后启动）：

```bat
run.bat            :: 启动应用
run.bat --debug    :: 带 pywebview 调试启动
run.bat --smoke    :: 冒烟模式，自动关闭窗口
run.bat --test     :: 运行后端单元测试
```

- Python 3.10+（已在 Python 3.14 + pywebview 6.2.1 测试）
- Windows 10/11（使用 Edge WebView2）
- 环境变量：
  - `WINPREP_DEBUG=1` 打开 pywebview 调试
  - `WINPREP_SMOKE=1` 冒烟模式：等待前端就绪后自动关闭窗口（最长 12 秒）

## 打包（单文件 exe）

```bash
pip install pyinstaller        # 只有打包时需要
build.cmd                      # 版本号取自 version.txt；也可以 build.cmd 0.2.0
```

- 产物：`dist\WinPrep.exe`（单文件，自带 Python 和全部依赖，不需要装 Python）和 `dist\WinPrep-v<版本>-win64.zip`（发布包，里面只有 exe）
- 做法与 Pulse 相同：`WinPrep.spec` 用 PyInstaller 打单文件、无控制台、不用 UPX；`web/`、默认任务清单和 pywebview 自带的 `lib` / `js` 一并打进去
- 打包后只读资源从 PyInstaller 的解包目录读取；**运行数据写在 exe 旁边的 `data\` 目录**（任务清单、模型配置、pi Agent 配置、运行记录、安装包），所以 exe 要放在可写目录
- `build/` 和 `dist/` 已在 `.gitignore` 里；批处理文件按 `.gitattributes` 始终以 CRLF 检出（cmd.exe 读 LF 换行的中文批处理会解析错乱）

## 常见问题

- **启动时提示无法连接后端 /「pywebview 未就绪」**
  - 前端通过本地 HTTP 服务（`127.0.0.1` 随机端口 + 页面 token）调用 Python 后端，不依赖 pywebview 的 JS API 注入时序。
  - 请通过 `run.bat` 或 `python app.py` 启动，不要用浏览器直接打开 `web/index.html`。
  - 如窗口仍无法显示，请确认系统已安装 **Microsoft Edge WebView2 Runtime**（Windows 11 自带，Windows 10 可从微软官网安装），然后点击错误页上的「重试」。
  - `data/winprep-error.log` 会记录后端启动异常。
- **提示需要管理员**：模型连接里的 hosts 写入、安装 Node.js 等需要管理员权限。不是管理员时，步骤卡上会多出「以管理员身份重启」按钮（会先结束进行中的运行，再以管理员身份重新打开 WinPrep）。
- **pi Agent 已安装但找不到**：安装后当前会话的 PATH 没刷新，重新打开 WinPrep 再点「执行这一步」。
- **没有 winget**：不会自动下载 Node.js，只提示原因和 `https://nodejs.org/` 下载地址，请手动安装后重试。
- 界面字体已内置在 `web/fonts/`，不依赖外网加载 Google Fonts。

## 目录结构

```
app.py                    入口：组装本地 HTTP 服务（业务方法 + 窗口控制 + 诊断）并启动无边框 pywebview 窗口（1280×800）
WinPrep.spec              PyInstaller 打包配置（单文件 exe）
build.cmd                 打包脚本：生成 dist\WinPrep.exe 与发布包 zip
version.txt               打包版本号
winprep.ico               应用图标
winprep/
  api.py                  业务 API 门面（HTTP /api/<method>）与 rpc_handlers
  http_api.py             HTTP 传输：ApiRouter、JsonRpcEndpoint（鉴权 / 参数解析 / JSON 信封）、静态文件处理器
  diagnostics.py          前端就绪诊断记录（frontend_ready.json）
  window_control.py       窗口最小化 / 最大化 / 关闭
  smoke.py                WINPREP_SMOKE=1 冒烟模式
  boot.py                 启动信息聚合（机器信息 / 向导占位状态 / 模型配置 / 翻墙占位状态 / 运行概览）
  setup_wizard.py         基础配置：3 步向导（安装 pi Agent → 模型连接 → 验证 pi Agent）
  net_prep.py             翻墙准备项（任务执行页顶部准备条里的一项）
  elevate.py              管理员权限判断与「以管理员身份重启」
  pi/                     pi Agent 适配层
    agent_dir.py          data/pi-agent：models.json、settings.json、prompts/*.md 与子进程环境变量
    command.py            解析 pi 可执行文件（npm 的 .cmd shim → node <cli.js>）与命令行
    process.py            子进程：逐行读 stdout、排空 stderr、超时看门狗、杀进程树
    events.py             JSONL 事件 → 时间线行；检查结论 / 执行结果的 JSON 解析；写命令黑名单
    prompts.py            检查 / 执行 / 验证三段系统提示词
    runner.py             PiRunner：available / verify / check / execute / cancel
  model_config.py         模型连接配置存储、校验、测试状态与掩码
  model_client.py         OpenAI 兼容 Chat Completions 连通性探测
  ai_tasks.py             任务清单公共接口（解析 / 校验 / 保存）
  task_parser.py          Markdown 任务清单解析：行分类（classify_line）+ 状态推进
  task_repository.py      清单文件读写与默认模板加载（default_tasks.md）
  default_tasks.md        默认任务清单模板
  task_plan.py            清单 → 扁平任务计划（每项：类别、名称、验收、这一步会做）
  run_state.py            一次运行的状态（任务状态、时间线、快照；纯数据）
  run_engine.py           任务执行引擎：工作线程 + 状态机 + 写历史
  run_record.py           运行状态 → 运行记录（字段、结果映射）与 Markdown 渲染
  history.py              执行历史：记录的保存 / 列表 / 读取 / 删除 / 清空 / 导出，保留最近 50 条
  basic/                  积木：constants / settings / packages / detection / connectivity /
                          winget_installer / client_installer / node_step / hosts_step
  proc.py / winenv.py / machine.py / clock.py
                          Windows 命令执行、用户环境变量、本机信息、时间格式
web/
  index.html              单页骨架（窗口标题栏、侧栏 2 项 + pi Agent 状态、顶栏、基础配置、AI 执行）
  style.css               设计 Token 与全部样式
  app.js                  前端入口（ES Module，加载 js/main.js）
  js/                     api / diag / html / icons / ui / state / constants / router / mask /
                          markdown-highlight / markdown-parse / download / main
  js/views/               shell / setup / step-card / ai / editor / editor-mechanics / parse-panel /
                          net-prep / run / history / run-parts
  fonts/                  内置的 Space Grotesk / Geist / JetBrains Mono 字体
data/                     运行数据（首次启动自动创建）
  winprep-agent-tasks.md  任务清单（可在应用内或外部编辑器修改）
  model_config.json       pi Agent 模型连接配置（保存后生成；默认 Base URL / API Key / api-name 见下）
  setup_state.json        基础配置的跳过标记、各步结果与验证回复
  pi-agent/               pi Agent 的独立配置目录（models.json、settings.json、prompts/、work/）
  software_packages/      放置从 i1616 软件包合集（翻墙）下载的 BoostNet / Ninja Desktop 安装包
  settings.json           可选：{"software_packages_dir": "..."}
  logs/agent-*.md         pi Agent 每次运行的记录（可读正文 + 末尾 JSON 记录数据块；执行历史的来源）
tests/                    后端单元测试（unittest）、前后端一致性测试、UI 冒烟与截图脚本
```

## 基础配置：3 步向导

每一步都先探测，已经满足的自动标为「已满足」；耗时操作在后台线程里跑，界面轮询日志。全部是用户点击「执行这一步」后才执行。

| 步骤 | 探测（只读） | 执行 |
|---|---|---|
| 01 安装 pi Agent | `node -v`；`pi --version` | 没有 Node.js 时 `winget install OpenJS.NodeJS.LTS`（没有 winget 或失败时只给原因和 nodejs.org 地址）；`npm install -g @earendil-works/pi-coding-agent`；复检 |
| 02 模型连接 | 读取 hosts 文件，检查 `ai.sohuno.com` / `api.ai.sohuno.com` 是否分别指向 `10.32.73.66` / `10.32.73.46`；读取模型配置的测试状态 | 缺少或绑错时备份为 `hosts.winprep.bak` 后写入（需要管理员）；测试模型接口；通过后把模型参数写进 `data/pi-agent` |
| 03 验证 pi Agent | 读取上次验证的回复 | 用刚配好的模型给 pi Agent 发一句话，显示它的回答 |

说明：

- **hosts 绑定不是独立步骤**，它是「模型连接」的第一步：默认模型 `api.ai.sohuno.com` 是内网地址，公网 DNS 查不到。
- **DeepSeek 官网兜底**：默认模型连不上时，步骤卡展开「改用 DeepSeek 官网」（Base URL `https://api.deepseek.com`、模型 `deepseek-flash`），由用户粘贴自己的 API Key（申请地址 `https://platform.deepseek.com/api_keys`），点「测试并保存」测试通过才算完成。Key 只保存在本机。
- **翻墙**在「任务执行」页顶部的准备条里：检查 BoostNet / Ninja Desktop 是否已安装 → 需要时运行 `data/software_packages` 里的安装包 → 验证海外站点连通性。登录、订阅与开启代理由用户自己完成。
- **翻墙客户端安装包**：来源为 i1616 软件包合集 → 翻墙目录 `https://www.i1616.cn/tools/software_packets/%e7%bf%bb%e5%a2%99/`（当前需要 WebDAV 认证）。请把下载的安装包放进 `data/software_packages/`（或在 `data/settings.json` 用 `software_packages_dir` 指定目录）。

## 模型连接（pi Agent 模型参数）

| 字段 | 默认值 |
|---|---|
| Base URL | `https://api.ai.sohuno.com` |
| API Key | `U7ncj4WxO9R7JbHO` |
| api-name | `deepseek-flash` |

- 配置保存在 `data/model_config.json`（仅保存在本机）。
- 测试连接：向 OpenAI 兼容接口发送最小 Chat Completions 请求，显示延迟或错误。
- 写入 pi Agent：`data/pi-agent/models.json` 的 provider `winprep` 指向测试通过的地址；**API Key 只经环境变量 `WINPREP_PI_API_KEY` 传给 pi 进程，不写进 `data/pi-agent` 里的任何文件**。

## 默认任务清单（以本机为基线，按 AI 提示词写法）

`data/winprep-agent-tasks.md` 直接作为 pi Agent 的任务清单，默认内容按本机盘点结果与 BCUninstaller 记录编写（共 267 行 · 3 个类别 · 41 项任务，其中 38 项执行、3 项排除）。每个任务用 `卸载：/ 安装：/ 停用：/ 清理：/ 配置：/ 设置：/ 方式：/ 说明：/ 验收：` 子项写清具体对象、命令与验收标准；安装项不写版本号，默认安装最新版（软件已存在时会先核对是否是最新稳定版，不是则按升级处理）：

- **基线**：Windows 10 专业版 22H2 · 管理员 · x64 · zh-CN；已装程序 163 项、自启动项 15 项、C 盘可用 433 GB、用户 TEMP 约 24 GB
- **卸载清单来源**：BCUninstaller 记录（`BCUninstaller.log`、`InfoCache.xml`）与本机现状（`Get-AppxPackage`、BCU 应用列表）核对，共 39 个包、均原为系统预装且当前用户下已不存在：
  - 预装应用 27 项：小娜 Cortana、MSN 天气、获取帮助、使用技巧、3D 查看器、Office 中心、电脑管家、纸牌合集、便笺、混合现实门户、画图、OneNote、人脉、截图和草图、Skype、钱包、照片、闹钟和时钟、计算器、相机、邮件和日历、反馈中心、地图、录音机、你的手机、Groove 音乐、电影和电视（括号内为包名，如 `Microsoft.BingWeather`）
  - 应用商店与 Xbox 组件 9 项：Microsoft Store、App Installer / winget、商店购买应用、Xbox App、Xbox Game Bar、Game Bar 插件、Xbox TCUI、Xbox 身份提供程序、Xbox 语音转文字浮层
  - 预装系统扩展 3 项：HEIF 图像扩展、WebP 图像扩展、Web 媒体扩展
  - BCU 日志失败项：jq 1.8.2（winget 缺失，仍在 WinGet Packages）、AWSCLIV2（卸载失败，目录已不存在）、Subscribed content（报错 59）、Decreased Wallpaper quality（报错 59）→ 单列「重试 BCUninstaller 日志中的失败项」
  - 其余清理：Edge / Chrome 自动更新任务与 GoogleUpdater 缓存；自启动项（停用 eM Client、Pulse 温度传感器、GhostDownloader、Chrome、Edge，清理失效的 eM Client / Netbird / Pulse 的 Run 键，保留 uTools、Docker Desktop、NinjaDesktop、RustDesk Tray、new-api.lnk、start-dsh.vbs 与系统托盘）；禁用 PlatformExperiencesHelper_* 三项计划任务并确认 DiagTrack 停用；清理用户 TEMP 约 24 GB 与缓存
- **卸载清理（8 项）**：卸载预装应用（27 项）；卸载应用商店与 Xbox 组件（9 项）；卸载预装系统扩展（3 项）；重试 BCU 日志失败项；移除浏览器更新任务与残留；精简自启动项；禁用遥测类计划任务；清理临时文件与缓存
- **常用应用及配置（21 项，19 项执行 / 2 项排除）**：安装清单取自本机已装软件（BCU 应用列表 + 注册表核对），共 11 组 39 款安装，外加 4 项终端与 AI 代理配置和 1 组自研桌面应用，子项写清 winget id / 官网 / GitHub Releases 下载地址或配置命令：
  - 终端：App Installer（winget）、Windows Terminal、PowerShell；浏览器与通讯：Chrome、微信、Betterbird；笔记与效率：Obsidian、为知笔记、uTools；开发工具：VS Code、Git、Node、pnpm、Python、uv；Rust 与编辑器：Rustup、Zed Preview；容器与 WSL：WSL2 Ubuntu（最新 LTS）、Docker Desktop；系统与网络：火绒、RustDesk、WireGuard、AutoHotkey、PuTTY、MobaXterm、BCUninstaller；命令行与硬件：jq、ripgrep、FFmpeg、GPU-Z、Ghost Downloader、图吧工具箱
  - 配置：VS Code 扩展与设置同步、Git 身份 `mrwangyu2` 与当前邮箱、7-Zip 写入 PATH
  - AI 编程与终端增强：Claude Code CLI（winget: Anthropic.ClaudeCode / npm）、OpenSSH 客户端与服务器（系统可选功能）、psmux（winget: marlocarlo.psmux）
  - 阅读、监控与跨机协作：ReadAny（GitHub Releases .msi）、XMeters（官网 XMetersSetup.exe）、Mouse without Borders（winget: Microsoft.MouseWithoutBorders）
  - 下载地址：优先 GitHub Releases（claude-code、psmux、ReadAny、RustDesk、Ghost Downloader、PowerToys）；XMeters 与 WireGuard 用官网，OpenSSH 用系统可选功能；RustDesk 已从 winget 社区仓库下架，改用 GitHub Releases
  - 终端与 AI 代理配置（4 项，按本机现状）：Windows Terminal 快捷键与标签栏颜色（`keybindings` 31 条、`theme=dark-dim`、标签栏 `#101010`）；pi Agent（`@earendil-works/pi-coding-agent`，`models.json` / `settings.json`）；psmux 主题 10 款（当前 warm-burnout）；Claude Code 的 Doop MCP（用户级 `http://localhost:4300/mcp`）
  - 自研桌面应用：Pulse（GitHub `mrwangyu2/pulse-monitor` 最新发布包 `Pulse-*-win64.zip`）、Four Symbols（本机源码 `C:\frank\develop\four_symbols`，`build.cmd` 打包）；VoiceHub 本机已装 0.7.0 但没找到官方下载地址，暂列排除项
  - 自动化与按键：以管理员身份运行 AutoHotkey 快捷脚本 `C:\frank\tools\my_operations.ahk`（LWin+J/K 切换窗口、LWin+Q 关闭窗口、Ctrl+H/J/K/L 方向键）；运行 `C:\frank\tools\mapkeyboard\MapKeyboard.exe` 切换按键（写入 Scancode Map，重启后生效）
  - 排除「安装企业微信」（本机未安装，按需勾选）
- **系统优化（12 项，11 项执行 / 1 项排除）**：其中 4 项参考 `C:\frank\develop\win10-optimize` 的配置与专项设置（清单顶部注明来源）：
  - 禁用不必要的后台服务（8 项；win10-optimize profile）：`DiagTrack`、`dmwappushservice`、`WSearch`、`SysMain`、`Spooler`、`WbioSrvc`、`RemoteRegistry`、`PcaSvc`，方式 `sc stop` + `sc config <服务> start= disabled`（本机 8 项当前均已是 Disabled / Stopped）
  - 禁用兼容性遥测评估（win10-optimize telemetry）：`HKLM\SOFTWARE\Policies\Microsoft\Windows\AppCompat` → `AITEnable=0`、`DisableInventory=1`（本机两项均未设置，待写入；回滚删除这两个值）
  - 放宽 Windows 更新暂停上限（win10-optimize update_pause）：`HKLM\SOFTWARE\Microsoft\WindowsUpdate\UX\Settings` → `FlightSettingsMaxPauseDays=36542`（默认 35；本机已为 36542）
  - 网络优化（win10-optimize bandwidth）：`HKLM\SOFTWARE\Policies\Microsoft\Psched` → `NonBestEffortLimit=0`（解除 QoS 保留带宽）；`netsh int tcp set global autotuninglevel=experimental`（按内存大小选级：≥16 GB 选 experimental、≥4 GB 选 normal；本机 128 GB 内存，NonBestEffortLimit=0 与 experimental 均已生效）
  - 其余 8 项（每项含「设置 / 验收」）：关闭休眠与快速启动（当前均开启）；关闭遥测、广告 ID 与活动历史；电源计划保持「平衡」（已为平衡）；关闭 Game DVR 与后台录制（当前开启）；启用长路径与开发者模式（当前均为 0）；开启存储感知（当前关闭）；调整资源管理器与任务栏；排除「将 Windows Update 改为自动」（当前为手动）
- **确认策略（4 条）**：每次写入/卸载/改注册表前确认；先只读检查、跳过已满足或已卸载项；卸载与删除前列出清单与影响范围；不卸载 BoostNet、NinjaDesktop、WireGuard、Docker、WSL、火绒安全、微信

## 任务执行：幂等、一步一步

每一项任务单独起一个 pi 进程，流程固定：

1. **先检查**（只读）：按清单里该项的「验收：」判断是否已经完成。
   - 已完成 → 标为「已完成 · 跳过」，自动检查下一项。
   - 未完成（或检查结果无法解析）→ 停下来，等你点「执行这一步」或「跳过这一步」。
   - **安装类任务**：目标软件已经存在时，还会核对已装版本和最新稳定版（软件自带 `--version`、注册表、`winget show`、GitHub Releases、官网）；已是最新版的跳过，有更新版本的判为未完成，计划里写「升级：<软件> 从 <已装版本> 到 <最新版本>」。
2. **确认**：pi 给出的计划会改动系统，或检查结果无法解析时，再确认一次（「允许继续 / 驳回」；驳回后该项记为已跳过）。
3. **执行**：pi 按已确认的计划执行并复检；成功记「本次已完成」，失败记「未通过」（可「重试这一步」或「跳过这一步」）。
4. **可重复**：随时可以「重新执行」——重新执行时先逐项检查，已完成的全部跳过，只停在没完成的那一项。

运行中可「暂停」（杀掉 pi 进程）；暂停后可以「继续」（从头重跑这一步）、「跳过这一步」或「终止本次运行」。窗口关闭时也会先终止运行。

- **连续执行**（任务执行页标题右侧的开关，默认关闭，不跨重启保留）：开启后当前项完成后自动执行下一项；需要确认时自动允许，不再弹出确认条；任务未通过时仍然停下，等用户选「重试这一步」或「跳过这一步」。开关只用「连续执行」四个字，不附带解释文字。
- **执行聚焦布局**：任务未通过时隐藏侧栏、顶栏、页头、标签页、准备条与页脚，左侧是带强调边框的「任务进度」（已完成 / 总数），当前任务卡右上角是「连续执行」开关、「本次执行」标记与「暂停 / 终止」；重试或跳过后回到普通布局。

- **看得见**：当前任务卡里的「pi Agent 执行信息」面板实时显示 pi 的每一步（读取任务 → 只读检查 → 核对结果 → 已确认 → 逐项执行的命令与结果）。面板右上角的「复制」把整段时间线复制到剪贴板，也可以用鼠标选中其中几行再复制。
- **检查阶段只读**：检查只给 pi `read` / `ls` / `powershell`（找到 Git Bash 才加 `bash`）工具；每条命令先过写命令黑名单（`Remove-` / `Set-` / `Stop-` / `del` / `reg add` / `msiexec /x` 等），命中就杀进程并按未完成处理。
- **执行阶段**：给 `read` / `write` / `edit` / `ls` / `powershell`；靠系统提示词约束在已确认的计划内，每条命令都进时间线。
- **超时**：验证 90 秒、检查 300 秒、执行 3600 秒；长时间没有任何输出超过 45 / 180 / 900 秒也会中止。安装 / 卸载类命令（winget、rustup、MSI）常常几分钟没有输出，所以执行阶段的空闲超时放宽到 15 分钟。
- **重新执行很慢**：每项任务单独检查一次（通常 10–30 秒），38 项任务可能先花十分钟以上；自动检查期间会显示进度，可以暂停。

## 执行历史记录

- **记录文件**：`data/logs/agent-<id>.md`，每次运行结束（完成 / 终止）时写入。文件是可读正文（运行信息表、任务结果、时间线）加末尾「## 记录数据」里的 ```json 代码块；列表与详情只解析这个代码块。
- **记录字段**：`id`（`YYYYMMDDHHMMSSffffff`）、`started_at` / `finished_at`、`duration_ms`、`summary`、`status`（done / stopped）、`result`（completed 已完成 / rejected 含驳回 / stopped 已终止）、`failed_count`（最终未通过、即未通过后被跳过的任务数）、`retried_count`（未通过后重试成功的任务数）、`counts`、`categories[]`、`tasks[]`、`events[]`。
- **排序与保留**：按开始时间倒序；保留最近 50 条，超出时在保存后删除最旧的记录。
- **操作**：删除记录、清空记录（均需二次确认）、导出 Markdown。
- **后端接口**（`/api/*`）：`history_list`、`history_get(id)`、`history_delete(id)`、`history_clear`、`history_export(id)`。

## 测试

```bash
python -m unittest discover -s tests
```

覆盖：

- pi 适配层：agent 目录内容（断言 `data/pi-agent` 里不出现密钥明文）、命令行解析、事件映射与 JSON 解析、进程读行 / 超时 / 杀进程树
- 基础配置向导与翻墙准备项（可控假探针，不触碰真实系统）
- 任务计划、运行引擎（假 pi 脚本覆盖：连续跳过、停在未完成、确认 / 驳回、跳过、失败后重试 / 跳过、暂停 / 继续、终止写记录、连续执行开关（自动执行 / 自动确认 / 失败停下 / 暂停时不自动确认 / 不跨重启保留））
- 任务清单解析、默认清单内容、运行记录与历史
- 前后端 Markdown 解析器一致性、API Key 掩码一致性、前端模块图加载（需要 node；缺少时自动跳过）
- HTTP 层与模型连接配置

可选的界面检查（都注入假 pi，不启动任何 pi 进程、不改动系统）：

```bash
python tests/ui_smoke.py          # 驱动真实窗口走一遍 v2 主流程并断言
node tests/ui_shots.mjs [目录]     # 用无头 Edge 逐个状态截图（默认写到系统临时目录）
```
