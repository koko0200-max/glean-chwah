@echo off
REM ═══════════════════════════════════════════════════════════════════
REM  拾遗 (GleanChwah) v0.7.0 — Docker 镜像构建脚本
REM ═══════════════════════════════════════════════════════════════════

setlocal enabledelayedexpansion
cd /d "%~dp0.."

set IMAGE=gleanchwah
set TAG=0.9.2

if not "%~1"=="" set TAG=%~1

echo.
echo  ╔══════════════════════════════════════════╗
echo  ║   构建 GleanChwah Docker 镜像            ║
echo  ╚══════════════════════════════════════════╝
echo  镜像: %IMAGE%:%TAG%
echo.

docker build -t %IMAGE%:%TAG% -t %IMAGE%:latest .
if %errorlevel% neq 0 (
    echo [ERROR] Docker 镜像构建失败
    exit /b 1
)

echo.
echo [OK] 镜像构建成功
echo.
echo  运行示例:
echo    docker run -d -p 8765:8765 --name gleanchwah-api %IMAGE%:%TAG%
echo    docker run -d -p 8765:8765 -e GLEANCHWAH_LLM_API_KEY=xxx -v gleanchwah-data:/home/gleanchwah/.gleanchwah --name gleanchwah-api %IMAGE%:%TAG%
echo.
