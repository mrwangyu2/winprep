# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：把 WinPrep 连同 Python 解释器和全部依赖打成一个 exe。

用法（在项目根目录）：
    python -m PyInstaller WinPrep.spec --noconfirm        # 产物在 dist/WinPrep.exe

关于下面几处非默认设置的原因（做法与 Pulse 相同）：
- console=False：双击不弹黑框。程序是 GUI，没有控制台。
- upx=False：UPX 压过的 .NET 程序集（Python.Runtime.dll / WebView2 的托管控件）有概率
  加载失败，省下的那点体积不值这个风险。
- datas：web/ 整个前端、默认任务清单，以及 pywebview 自带的 lib / js。webview/lib 里是
  WebView2 的托管控件和 WebView2Loader.dll，js 里是注入页面的桥接脚本，少了任何一样窗口都起不来。
- hiddenimports：只写静态分析抓不到的。pywebview 的后端是运行时才 import 的
  （guilib.initialize 里挑 winforms）。
- excludes：排除明显用不到的大件，免得白塞几十兆。
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

HERE = Path(SPECPATH)

datas = [
    (str(HERE / 'web'), 'web'),
    (str(HERE / 'winprep' / 'default_tasks.md'), 'winprep'),
]

# pywebview 自带一份收集规则（webview/__pyinstaller），但那是装在 site-packages 里的，
# 打包时用的是这份 spec —— 这里显式收一遍，不依赖 hook 的注册顺序。
datas += collect_data_files('webview', subdir='lib')
datas += collect_data_files('webview', subdir='js')
binaries = collect_dynamic_libs('webview')

hiddenimports = [
    'webview.platforms.winforms',      # guilib 运行时才 import 的后端
    'webview.platforms.edgechromium',  # ↑ 再往里一层（WebView2 渲染器）
    'clr',                             # pythonnet 的入口，只在 winforms.py 里 import
    'pythonnet',
]

excludes = [
    'tkinter', 'unittest', 'pydoc', 'doctest',
    'numpy', 'pandas', 'matplotlib', 'scipy',
    'PyQt5', 'PyQt6', 'PySide2', 'PySide6', 'gi',
    'boto3', 'botocore', 'azure', 'google', 'pytest',
]

a = Analysis(
    ['app.py'],
    pathex=[str(HERE)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='WinPrep',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,          # GUI 程序，不要控制台窗口
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(HERE / 'winprep.ico'),
)
