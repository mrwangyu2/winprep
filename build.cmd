@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

rem 打包 WinPrep：生成 dist\WinPrep.exe（单文件，自带 Python 和全部依赖），
rem 并打成 dist\WinPrep-v<版本>-win64.zip 供 GitHub Release 使用。
rem
rem 版本号取自 version.txt，也可以用参数覆盖：build.cmd 0.2.0
rem 产物 dist\ 已被 .gitignore 排除；exe 的运行数据写在 exe 旁边的 data\ 目录。

set "VERSION="
if not "%~1"=="" set "VERSION=%~1"
if not defined VERSION set /p VERSION=<version.txt
if not defined VERSION (
  echo [WinPrep] version.txt is empty. Usage: build.cmd ^<version^>
  exit /b 1
)

echo === 1/2  PyInstaller ===
python -m PyInstaller WinPrep.spec --noconfirm || exit /b 1

echo === 2/2  压缩发布包 ===
powershell -NoProfile -Command "Compress-Archive -Path 'dist\WinPrep.exe' -DestinationPath 'dist\WinPrep-v%VERSION%-win64.zip' -Force" || exit /b 1

echo.
echo 完成:
echo   dist\WinPrep.exe                     主程序（单文件，不需要装 Python）
echo   dist\WinPrep-v%VERSION%-win64.zip    发布包
endlocal
