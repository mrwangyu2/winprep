# 工欲 WinPrep · Windows 工作环境配置台

按 Doop 画布「工欲 WinPrep · Windows 工作环境配置台」的精简版设计（页面：`精简版 · 本程序 + pi Agent`）用 **Python + pywebview** 实现的 Windows 桌面应用。

> 名字取自「工欲善其事，必先利其器」。

## 界面（对应 Doop 8 个 Frame / 4 个菜单）

| 菜单 | Frame | 说明 |
|---|---|---|
| 首页 | 01 首页 · 本程序 + pi Agent | 基本配置概览（网络翻墙 / AI 与开发环境）+ 交给 AI 的自然语言输入框与示例任务 |
| 基本配置 | 02 基本配置 · 网络与 AI | 8 个内置步骤的真实预检（已验证 / 待执行）、单步「执行」、查看详情、「重新预检全部」「验证并修复」；网络环境为翻墙配置（BoostNet、Ninja Desktop） |
| AI 任务 | 04 AI 任务 · 任务清单 | 编辑 `data/winprep-agent-tasks.md`（语法高亮 + 行号），右侧实时解析结果与 Markdown 语法速查 |
| AI 任务 | 05 AI 任务 · 模型连接 | 与任务清单同页的「模型连接」标签：Base URL / API Key / api-name、配置预览、测试连接、恢复默认、保存配置 |
| 执行 | 03 执行 · 任务运行 | 「本次执行」标签：执行时间线（PLAN / TOOL / ASK / OK / INFO）、任务列表、写入前「需要你的确认」卡片（允许继续 / 驳回）、暂停 / 继续、编辑任务、模型连接入口；没有会话时显示「待开始」引导，不自动开跑 |
| 执行 | 06 执行 · 历史记录 | 「历史记录」标签：按结果筛选（全部 / 已完成 / 含驳回 / 已终止）、每次运行的开始时间、目标、各类别结果、事件数、用时 |
| 执行 | 07 执行 · 运行详情 | 单次运行的完整时间线、任务终态、记录信息（ID / 开始 / 结束 / 用时 / 事件）；删除记录、导出 Markdown、再次执行 |
| 执行 | 08 执行 · 历史记录（空） | 没有任何记录时的引导 |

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
- 打包后只读资源从 PyInstaller 的解包目录读取；**运行数据写在 exe 旁边的 `data\` 目录**（任务清单、模型配置、运行记录、安装包），所以 exe 要放在可写目录
- `build/` 和 `dist/` 已在 `.gitignore` 里；批处理文件按 `.gitattributes` 始终以 CRLF 检出（cmd.exe 读 LF 换行的中文批处理会解析错乱）

## 常见问题

- **启动时提示无法连接后端 /「pywebview 未就绪」**
  - 已修复：前端改为通过本地 HTTP 服务（`127.0.0.1` 随机端口 + 页面 token）调用 Python 后端，不再依赖 pywebview 的 JS API 注入时序；启动失败的概率问题已消除。
  - 请通过 `run.bat` 或 `python app.py` 启动，不要用浏览器直接打开 `web/index.html`。
  - 如窗口仍无法显示，请确认系统已安装 **Microsoft Edge WebView2 Runtime**（Windows 11 自带，Windows 10 可从微软官网安装），然后点击错误页上的「重试」。
  - `data/winprep-error.log` 会记录后端启动异常。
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
  boot.py                 启动信息聚合（机器信息 / 基本配置 / 模型配置 / 默认目标）
  basic_config.py         基本配置门面：步骤注册表、缓存、run_step / fix_all 编排
  basic/                  基本配置实现：constants / settings / packages / detection / connectivity /
                          winget_installer / client_installer / node_step / python_step /
                          cli_tools_step / ai_env_step / hosts_step / steps / summary_builder / summary_store
  model_config.py         模型连接配置存储与校验（base_url / api_key / api_name）
  model_client.py         OpenAI 兼容 Chat Completions 连通性探测
  ai_tasks.py             AI 任务清单公共接口（解析 / 校验 / 保存）
  task_parser.py          Markdown 任务清单解析：行分类（classify_line）+ 状态推进
  task_repository.py      清单文件读写与默认模板加载（default_tasks.md）
  default_tasks.md        默认 AI 任务清单模板
  task_plan.py            清单 → 会话计划（执行类别 / 界面进度行 / 计数）
  session.py              会话状态、全部状态迁移与对外快照
  run_control.py          工作线程、停止标志与确认信号
  agent.py                pi Agent 会话编排（启动 / 暂停 / 确认 / 线程）
  demo_agent.py           演示用执行后端（按类别生成探测、确认卡片与结果文案）
  agent_log.py            运行日志写入：会话结束（完成 / 终止）时存一条运行记录
  run_record.py           会话 → 运行记录（字段、结果映射）与 Markdown 渲染
  history.py              执行历史：记录的保存 / 列表 / 读取 / 删除 / 清空 / 导出，保留最近 50 条
  proc.py / winenv.py / machine.py / clock.py
                          Windows 命令执行、用户环境变量、本机信息、时间格式
web/
  index.html              单页骨架（窗口标题栏、侧栏、顶栏、4 个菜单；AI 任务与执行页各两个标签）
  style.css               设计 Token 与全部样式
  app.js                  前端入口（ES Module，加载 js/main.js）
  js/                     api / diag / html / icons / ui / state / constants / router /
                          markdown-highlight / markdown-parse / actions / download / main
  js/views/               shell / home / basic / editor / editor-mechanics / parse-panel /
                          model / aitabs / exec / exec-shell / agent / history / run-parts
  fonts/                  内置的 Space Grotesk / Geist / JetBrains Mono 字体
data/                     运行数据（首次启动自动创建）
  winprep-agent-tasks.md  AI 任务清单（可在应用内或外部编辑器修改）
  model_config.json       pi Agent 模型连接配置（保存后生成；默认 Base URL / API Key / api-name 见下）
  software_packages/      放置从 i1616 软件包合集（翻墙）下载的 BoostNet / Ninja Desktop 安装包
  settings.json           可选：{"ai_api_key": "...", "software_packages_dir": "..."}
  state.json              最近一次基本配置预检摘要
  logs/agent-*.md         pi Agent 每次运行的记录（可读正文 + 末尾 JSON 记录数据块；执行历史的来源）
tests/                    后端单元测试（unittest）、前后端解析器一致性测试与可选 UI 冒烟脚本
```

## 基本配置步骤（真实命令，均为用户点击后才执行）

| 模块 | 步骤 | 预检（只读） | 执行 |
|---|---|---|---|
| 网络环境 01 | 安装 BoostNet 客户端 | 注册表卸载项 / 常见目录 / 命令中查找 BoostNet | 在 `data/software_packages` 查找 `*boostnet*.exe/.msi` 并运行安装，随后复检 |
| 网络环境 02 | 安装 Ninja Desktop | 注册表卸载项 / 常见目录 / 命令中查找 Ninja Desktop | 在 `data/software_packages` 查找 `*ninja*desktop*.exe/.msi` 并运行安装，随后复检 |
| 网络环境 03 | 验证翻墙连通性 | 访问 `https://www.google.com/generate_204`（超时 4 秒） | 复测连通性 |
| AI 与开发 01 | 安装 Node.js LTS | `node -v` | `winget install OpenJS.NodeJS.LTS` |
| AI 与开发 02 | 安装 Python 3.12 | `python --version`（要求 ≥ 3.12） | `winget install Python.Python.3.12` |
| AI 与开发 03 | 安装 CLI 工具 | 检查 git / gh / pnpm / uv | winget 安装 git、gh；npm 安装 pnpm；pip 安装 uv |
| AI 与开发 04 | 写入 AI 环境变量 | 读取用户环境变量 `AI_API_KEY` | 从 `WINPREP_AI_API_KEY` 或 `data/settings.json` 的 `ai_api_key` 取值，写入用户环境变量 |
| AI 与开发 05 | 绑定 AI 服务域名 hosts | 读取 hosts 文件，检查 `ai.sohuno.com` / `api.ai.sohuno.com` 是否分别指向 `10.32.73.66` / `10.32.73.46` | 备份为 `hosts.winprep.bak` 后写入缺失或不一致的绑定（需要管理员权限） |

说明：
- 预检全部只读；「执行」「验证并修复」才会运行安装/写入命令，每步执行后自动复检；已满足的步骤会被跳过。
- **翻墙客户端安装包**：来源为 i1616 软件包合集 → 翻墙目录 `https://www.i1616.cn/tools/software_packets/%e7%bf%bb%e5%a2%99/`（当前需要 WebDAV 认证）。请把下载的 BoostNet / Ninja Desktop 安装包放进 `data/software_packages/`（或在 `data/settings.json` 用 `software_packages_dir` 指定目录）后点击「执行」；未找到安装包时会给出提示与来源地址。
- **BoostNet / Ninja Desktop 的登录与订阅由用户自行完成**，程序只负责安装、检测与连通性验证。
- 部分步骤依赖第三方工具（winget、npm、pip）；缺失时界面会给出明确失败原因。
- `AI_API_KEY` 不会回显，预检只显示长度。

## AI 任务 · 模型连接（pi Agent 模型参数）

「AI 任务」页包含两个标签：**任务清单**（Markdown 编辑）与 **模型连接**（模型参数）。模型连接默认值：

| 字段 | 默认值 |
|---|---|
| Base URL | `https://api.ai.sohuno.com` |
| API Key | `U7ncj4WxO9R7JbHO`（界面默认以 `U7nc••••••••••HO` 掩码显示，可点击眼睛查看/替换） |
| api-name | `deepseek-flash` |

- 保存配置：写入 `data/model_config.json`（仅保存在本机）；「恢复默认」还原本表默认值
- 演示执行器不读取这份配置；接入真实 pi Agent 后按它调用模型
- 测试连接：向 OpenAI 兼容接口（`{Base URL}/v1/chat/completions`，兼容直接带 `/v1` 或 `/chat/completions` 的地址）发送最小 Chat Completions 请求并显示延迟或错误
- 入口：侧栏「AI 任务」→「模型连接」标签；「执行」页右上角「模型连接」按钮亦可直达

## 默认 AI 任务清单（以本机为基线，按 AI 提示词写法）

`data/winprep-agent-tasks.md` 直接作为 pi Agent 的提示词使用，默认内容按本机盘点结果与 BCUninstaller 记录编写（共 250 行 · 3 个类别 · 38 项任务，其中 35 项执行、3 项排除）。每个任务用 `卸载：/ 安装：/ 停用：/ 清理：/ 配置：/ 设置：/ 方式：/ 说明：/ 验收：` 子项写清具体对象、命令与验收标准；安装项不写版本号，默认安装最新版：

- **基线**：Windows 10 专业版 22H2 · 管理员 · x64 · zh-CN；已装程序 163 项、自启动项 15 项、C 盘可用 433 GB、用户 TEMP 约 24 GB
- **卸载清单来源**：BCUninstaller 记录（`BCUninstaller.log`、`InfoCache.xml`）与本机现状（`Get-AppxPackage`、BCU 应用列表）核对，共 39 个包、均原为系统预装且当前用户下已不存在：
  - 预装应用 27 项：小娜 Cortana、MSN 天气、获取帮助、使用技巧、3D 查看器、Office 中心、电脑管家、纸牌合集、便笺、混合现实门户、画图、OneNote、人脉、截图和草图、Skype、钱包、照片、闹钟和时钟、计算器、相机、邮件和日历、反馈中心、地图、录音机、你的手机、Groove 音乐、电影和电视（括号内为包名，如 `Microsoft.BingWeather`）
  - 应用商店与 Xbox 组件 9 项：Microsoft Store、App Installer / winget、商店购买应用、Xbox App、Xbox Game Bar、Game Bar 插件、Xbox TCUI、Xbox 身份提供程序、Xbox 语音转文字浮层
  - 预装系统扩展 3 项：HEIF 图像扩展、WebP 图像扩展、Web 媒体扩展
  - BCU 日志失败项：jq 1.8.2（winget 缺失，仍在 WinGet Packages）、AWSCLIV2（卸载失败，目录已不存在）、Subscribed content（报错 59）、Decreased Wallpaper quality（报错 59）→ 单列「重试 BCUninstaller 日志中的失败项」
  - 其余清理：Edge / Chrome 自动更新任务与 GoogleUpdater 缓存；自启动项（停用 eM Client、Pulse 温度传感器、GhostDownloader、Chrome、Edge，清理失效的 eM Client / Netbird / Pulse 的 Run 键，保留 uTools、Docker Desktop、NinjaDesktop、RustDesk Tray、new-api.lnk、start-dsh.vbs 与系统托盘）；禁用 PlatformExperiencesHelper_* 三项计划任务并确认 DiagTrack 停用；清理用户 TEMP 约 24 GB 与缓存
- **卸载清理（8 项）**：卸载预装应用（27 项）；卸载应用商店与 Xbox 组件（9 项）；卸载预装系统扩展（3 项）；重试 BCU 日志失败项；移除浏览器更新任务与残留；精简自启动项；禁用遥测类计划任务；清理临时文件与缓存
- **常用应用及配置（18 项，16 项执行 / 2 项排除）**：安装清单取自本机已装软件（BCU 应用列表 + 注册表核对），共 11 组 39 款安装，外加 4 项终端与 AI 代理配置和 1 组自研桌面应用，子项写清 winget id / 官网 / GitHub Releases 下载地址或配置命令：
  - 终端：App Installer（winget）、Windows Terminal、PowerShell；浏览器与通讯：Chrome、微信、Betterbird；笔记与效率：Obsidian、为知笔记、uTools；开发工具：VS Code、Git、Node、pnpm、Python、uv；Rust 与编辑器：Rustup、Zed Preview；容器与 WSL：WSL2 Ubuntu（最新 LTS）、Docker Desktop；系统与网络：火绒、RustDesk、WireGuard、AutoHotkey、PuTTY、MobaXterm、BCUninstaller；命令行与硬件：jq、ripgrep、FFmpeg、GPU-Z、Ghost Downloader、图吧工具箱
  - 配置：VS Code 扩展与设置同步、Git 身份 `mrwangyu2` 与当前邮箱、7-Zip 写入 PATH
  - AI 编程与终端增强：Claude Code CLI（winget: Anthropic.ClaudeCode / npm）、OpenSSH 客户端与服务器（系统可选功能）、psmux（winget: marlocarlo.psmux）
  - 阅读、监控与跨机协作：ReadAny（GitHub Releases .msi）、XMeters（官网 XMetersSetup.exe）、Mouse without Borders（winget: Microsoft.MouseWithoutBorders）
  - 下载地址：优先 GitHub Releases（claude-code、psmux、ReadAny、RustDesk、Ghost Downloader、PowerToys）；XMeters 与 WireGuard 用官网，OpenSSH 用系统可选功能；RustDesk 已从 winget 社区仓库下架，改用 GitHub Releases
  - 终端与 AI 代理配置（4 项，按本机现状）：Windows Terminal 快捷键与标签栏颜色（`keybindings` 31 条、`theme=dark-dim`、标签栏 `#101010`）；pi Agent（`@earendil-works/pi-coding-agent`，`models.json` / `settings.json`）；psmux 主题 10 款（当前 warm-burnout）；Claude Code 的 Doop MCP（用户级 `http://localhost:4300/mcp`）
  - 自研桌面应用：Pulse（GitHub `mrwangyu2/pulse-monitor` 最新发布包 `Pulse-*-win64.zip`）、Four Symbols（本机源码 `C:\frank\develop\four_symbols`，`build.cmd` 打包）；VoiceHub 本机已装 0.7.0 但没找到官方下载地址，暂列排除项
  - 排除「安装企业微信」（本机未安装，按需勾选）
- **系统优化（12 项，11 项执行 / 1 项排除）**：其中 4 项参考 `C:\frank\develop\win10-optimize` 的配置与专项设置（清单顶部注明来源）：
  - 禁用不必要的后台服务（8 项；win10-optimize profile）：`DiagTrack`、`dmwappushservice`、`WSearch`、`SysMain`、`Spooler`、`WbioSrvc`、`RemoteRegistry`、`PcaSvc`，方式 `sc stop` + `sc config <服务> start= disabled`（本机 8 项当前均已是 Disabled / Stopped）
  - 禁用兼容性遥测评估（win10-optimize telemetry）：`HKLM\SOFTWARE\Policies\Microsoft\Windows\AppCompat` → `AITEnable=0`、`DisableInventory=1`（本机两项均未设置，待写入；回滚删除这两个值）
  - 放宽 Windows 更新暂停上限（win10-optimize update_pause）：`HKLM\SOFTWARE\Microsoft\WindowsUpdate\UX\Settings` → `FlightSettingsMaxPauseDays=36542`（默认 35；本机已为 36542）
  - 网络优化（win10-optimize bandwidth）：`HKLM\SOFTWARE\Policies\Microsoft\Windows\Psched` → `NonBestEffortLimit=0`（解除 QoS 保留带宽）；`netsh int tcp set global autotuninglevel=experimental`（按内存大小选级：≥16 GB 选 experimental、≥4 GB 选 normal；本机 128 GB 内存，NonBestEffortLimit=0 与 experimental 均已生效）
  - 其余 8 项（每项含「设置 / 验收」）：关闭休眠与快速启动（当前均开启）；关闭遥测、广告 ID 与活动历史；电源计划保持「平衡」（已为平衡）；关闭 Game DVR 与后台录制（当前开启）；启用长路径与开发者模式（当前均为 0）；开启存储感知（当前关闭）；调整资源管理器与任务栏；排除「将 Windows Update 改为自动」（当前为手动）
- **确认策略（4 条）**：每次写入/卸载/改注册表前确认；先只读检查、跳过已满足或已卸载项；卸载与删除前列出清单与影响范围；不卸载 BoostNet、NinjaDesktop、WireGuard、Docker、WSL、火绒安全、微信

Doop 04 页设计同步：编辑器显示清单前 24 行 + 滚动条，页脚为「UTF-8 · Markdown · 250 行 · 显示 1–24 / 解析：3 个类别 · 35 项任务 · 3 项排除」，解析面板显示 `卸载清理 8 项 / 常用应用及配置 16 / 18 项 / 系统优化 11 / 12 项`。首页默认目标与 03 执行页示例同步为「按清单清理预装应用与卸载残留，按本机已装软件安装常用应用，配置开发环境并优化系统。」（03 页：`35 / 38 项待执行`、时间线「读取任务清单：3 个类别 · 35 项待执行 · 3 项排除」「生成计划：卸载清理 8 项 → 应用与配置 16 项 → 系统优化 11 项」、确认卡片「卸载 27 个预装应用」）。设计页示例里的「核对预装清单…」「生成卸载脚本…」是示例文案，演示后端不输出。

## pi Agent 执行

`winprep/agent.py` 中的 `AgentRunner` 实现了一个与设计一致的执行会话，默认是**演示执行器**（不真正卸载/安装软件）：

- 读取并解析 `data/winprep-agent-tasks.md`，只处理 `- [x]` 的任务，忽略 `## 确认策略`
- 运行由首页「交给 pi Agent」或历史记录的「再次执行」发起；打开「执行」页只显示「待开始」，不会自动开跑
- 按类别生成时间线：`PLAN` 规划 → `TOOL` 只读检查 → `ASK` 请求确认（等待用户点击「允许继续 / 驳回」）→ `TOOL` 执行 → `OK` 完成
- 驳回的类别标记为「已跳过」，继续下一个类别；支持暂停 / 继续；运行结束（完成 / 终止）时写入 `data/logs/agent-*.md`（清单里没有勾选任务时也写一条），进行中的运行不进历史
- 接入真实 pi Agent：实现 `pre_tools(cat)` / `build_confirmation(cat)` / `execute(cat, cf, emit, sleep)` 三个方法的后端对象，构造 `AgentRunner(data_dir, backend=YourBackend())` 注入即可；会话、确认、暂停与轮询逻辑无需改动（状态迁移在 `session.py`，线程与确认信号在 `run_control.py`）。

## 执行历史记录

执行页的第二个标签「历史记录」回看以往运行（Doop 06 / 07 / 08 页）：

- **记录文件**：`data/logs/agent-<id>.md`，每次运行结束（完成 / 终止）时写入。文件是可读正文（运行信息表、时间线、任务状态）加末尾「## 记录数据」里的 ```json 代码块；列表与详情只解析这个代码块，没有代码块的旧文件不会出现在历史里。
- **记录字段**：`id`（`YYYYMMDDHHMMSSffffff`）、`started_at` / `finished_at`（`YYYY-MM-DD HH:MM:SS`）、`duration_ms`、`goal`、`status`（done / stopped）、`result`（completed 已完成 / rejected 含驳回 / stopped 已终止）、`counts`、`categories[]`（title / count_checked / count_total / state / meta）、`events[]`（time / kind / text）。
- **排序与保留**：按开始时间倒序；保留最近 50 条，超出时在保存后删除最旧的记录。
- **操作**：删除记录、清空记录（均需二次确认）、导出 Markdown（下载该记录文件）、再次执行（用该记录的目标开始新一轮）。
- **后端接口**（`/api/*`）：`history_list`、`history_get(id)`、`history_delete(id)`、`history_clear`、`history_export(id)`。
- **前端**：`js/views/exec.js`（两个标签的切换）、`js/views/agent.js`（本次执行）、`js/views/history.js`（列表 / 详情 / 空状态）、`js/views/run-parts.js`（时间线与任务队列的共用渲染）。

## 测试

```bash
python -m unittest discover -s tests
```

覆盖（139 项）：

- 基本配置门面：预检摘要 / 单步执行 / 一键修复（使用可控假探针，不触碰真实系统）、安装期间只读摘要不被阻塞
- 基本配置各模块：设置读取、安装包目录与查找、探测策略、客户端安装器、Node / Python / CLI / 环境变量 / hosts 绑定步骤、连通性、摘要构建与存储、步骤绑定
- AI 任务清单：行分类、解析与校验（确认策略、子项、警告、结构错误）、默认清单内容
- 前后端 Markdown 解析器一致性（`tests/test_markdown_parity.py`，需要 node；缺少时自动跳过）
- 前端模块图加载（`tests/test_frontend_modules.py`：在 Node 里链接整个 `web/app.js` 模块图，捕获语法与 import / export 名称错误）
- 历史类别状态映射（`tests/test_history_lamp.py`：列表与详情共用 `categoryLamp`）
- API Key 掩码前后端一致性（`tests/test_mask_parity.py`：后端 `mask_key` 与前端 `maskKey` 对同一批 Key 结果相同）
- pi Agent：会话状态迁移、运行控制、任务计划、演示后端、运行日志、完整会话流程（确认 / 驳回 / 暂停）与快照字段、暂停中结束落到终态、没有勾选任务也留痕、运行中重新开始不阻塞
- 执行历史：运行记录字段与结果映射、Markdown 渲染与解析、列表 / 读取 / 导出 / 删除 / 清空、保留上限、无法解析的文件跳过、已完成与被取消的运行各自留痕
- HTTP 层：路由分发、鉴权、参数解析、JSON 信封、异常映射、Api 门面
- 模型连接配置：默认值 / 掩码 / 保存校验 / 恢复默认 / 候选端点

可选的前端冒烟脚本（会短暂打开窗口并自动关闭，依次检查首页、基本配置、AI 任务编辑器、模型连接标签、执行页待开始状态与确认流程、历史记录列表 / 筛选 / 详情 / 返回）：

```bash
python tests/ui_smoke.py
```
