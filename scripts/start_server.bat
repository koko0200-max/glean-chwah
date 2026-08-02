@echo off
REM ═══════════════════════════════════════════════════════════════════
REM  拾遗 (GleanChwah) v0.7.0 — API 服务器启动脚本
REM  默认监听 127.0.0.1:8765，可通过参数修改: start_server.bat 127.0.0.1 9876
REM ═══════════════════════════════════════════════════════════════════

cd /d "%~dp0.."

if not exist ".venv\Scripts\python.exe" (
    echo [FAIL] 未找到虚拟环境。请先运行: scripts\install.bat
    pause
    exit /b 1
)

set HOST=127.0.0.1
set PORT=8765
if not "%~1"=="" set HOST=%~1
if not "%~2"=="" set PORT=%~2

echo.
echo  ╔══════════════════════════════════════════╗
echo  ║     拾遗 GleanChwah API 服务启动中...    ║
echo  ╚══════════════════════════════════════════╝
echo  监听地址: http://%HOST%:%PORT%
echo  健康检查: http://%HOST%:%PORT%/api/health
echo  API 文档: http://%HOST%:%PORT%/docs
echo.

.venv\Scripts\python -c "from desktop.server.api import run; run('%HOST%', %PORT%)"
