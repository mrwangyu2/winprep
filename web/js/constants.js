// 静态界面配置：导航标题与首页能力卡
import { ICONS } from "./icons.js";

export const NAV_TITLES = {
  home: "首页",
  basic: "基本配置",
  aitasks: "AI 任务",
  agent: "执行",
};

export const CAPS = [
  {
    icon: ICONS.trash,
    name: "卸载清理",
    desc: "按清单移除 27 项预装应用与 BCU 失败残留，精简自启动项",
    goal: "按清单卸载预装应用，重试 BCUninstaller 失败的清理项，并精简自启动项。",
  },
  {
    icon: ICONS.window,
    name: "常用应用",
    desc: "按本机已装软件清单安装常用应用并配置开发工具链",
    goal: "按本机已装软件清单安装常用应用，配置 Windows Terminal、PowerShell 7 与开发工具链。",
  },
  {
    icon: ICONS.sliders,
    name: "系统优化",
    desc: "后台服务、休眠、遥测、Game DVR、长路径、电源计划等系统项调优",
    goal: "关闭休眠、遥测与 Game DVR，启用长路径与存储感知，电源计划保持平衡。",
  },
];
