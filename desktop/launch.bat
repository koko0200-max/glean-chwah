@echo off
chcp 65001 >nul 2>&1
title 拾遗 - AI Agent 框架

echo.
echo  ╔══════════════════════════════════════╗
echo  ║     拾遗 (GleanChwah) v0.9.2         ║
echo  ║     AI Agent 框架 - 桌面启动器        ║
echo  ╚══════════════════════════════════════╝
echo.

:: ── Find Python ──────────────────────────────────────────────────────────
set "PYTHON="
if exist "%~dp0resources\server\python-embed\python.exe" (
    set "PYTHON=%~dp0resources\server\python-embed\python.exe"
    set "SERVER_CWD=%~dp0resources\server\python-embed"
    echo  [√] 使用嵌入式 Python 运行时
) else (
    where python >nul 2>&1
    if %errorlevel%==0 (
        set "PYTHON=python"
        set "SERVER_CWD=%~dp0.."
        echo  [√] 使用系统 Python
    ) else (
        echo  [×] 未找到 Python！请安装 Python 3.10+
        pause
        exit /b 1
    )
)

:: ── Set port ─────────────────────────────────────────────────────────────
if not defined GLEANCHWAH_API_PORT set "GLEANCHWAH_API_PORT=8765"
echo  [i] API 端口: %GLEANCHWAH_API_PORT%

:: ── Check if server already running ──────────────────────────────────────
netstat -ano | findstr ":%GLEANCHWAH_API_PORT% " | findstr "LISTENING" >nul 2>&1
if %errorlevel%==0 (
    echo  [i] 服务器已在端口 %GLEANCHWAH_API_PORT% 运行
    goto :open_browser
)

:: ── Start API server ─────────────────────────────────────────────────────
echo  [i] 正在启动 API 服务器...
set "GLEANCHWAH_API_HOST=127.0.0.1"
set "PYTHONUNBUFFERED=1"

if exist "%~dp0resources\server\python-embed\gleanchwah_server.py" (
    start /b "" "%PYTHON%" "%~dp0resources\server\python-embed\gleanchwah_server.py"
) else (
    start /b "" "%PYTHON%" -m desktop.server.api
)

:: ── Wait for server ──────────────────────────────────────────────────────
echo  [i] 等待服务器就绪...
set /a retries=0
:wait_loop
set /a retries+=1
if %retries% gtr 30 (
    echo  [×] 服务器启动超时！
    pause
    exit /b 1
)
timeout /t 1 /nobreak >nul
netstat -ano | findstr ":%GLEANCHWAH_API_PORT% " | findstr "LISTENING" >nul 2>&1
if %errorlevel% neq 0 goto :wait_loop

echo  [√] 服务器已就绪！

:: ── Open browser ─────────────────────────────────────────────────────────
:open_browser
echo  [i] 正在打开浏览器...
start http://127.0.0.1:%GLEANCHWAH_API_PORT%

echo.
echo  ════════════════════════════════════════
echo   拾遗已在浏览器中打开！
echo   关闭此窗口将停止服务器。
echo   访问地址: http://127.0.0.1:%GLEANCHWAH_API_PORT%
echo  ════════════════════════════════════════
echo.

:: ── Keep window open and monitor server ──────────────────────────────────
:monitor
timeout /t 30 /nobreak >nul
netstat -ano | findstr ":%GLEANCHWAH_API_PORT% " | findstr "LISTENING" >nul 2>&1
if %errorlevel%==0 goto :monitor

echo  [!] 服务器已停止。
pause