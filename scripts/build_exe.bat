@echo off
REM ═══════════════════════════════════════════════════════════════════
REM  拾遗 (GleanChwah) v0.7.0 — PyInstaller 单文件可执行程序构建
REM ═══════════════════════════════════════════════════════════════════

setlocal enabledelayedexpansion
cd /d "%~dp0.."

if not exist ".venv\Scripts\python.exe" (
    echo [FAIL] 未找到虚拟环境。请先运行: scripts\install.bat
    pause
    exit /b 1
)

set OUTPUT_DIR=%~dp0..\dist\exe
if not exist "%OUTPUT_DIR%" mkdir "%OUTPUT_DIR%"

echo.
echo  ╔══════════════════════════════════════════╗
echo  ║   构建 GleanChwah 单文件可执行程序        ║
echo  ╚══════════════════════════════════════════╝
echo.

REM Install PyInstaller if missing
.venv\Scripts\python -c "import PyInstaller" 2>nul
if %errorlevel% neq 0 (
    echo [INFO] 安装 PyInstaller ...
    .venv\Scripts\pip install pyinstaller -q
)

REM Build CLI executable
echo [1/2] 构建 CLI 可执行程序 (gleanchwah.exe) ...
.venv\Scripts\pyinstaller --clean --noconfirm --onefile --name gleanchwah ^
    --distpath "%OUTPUT_DIR%" --workpath "%OUTPUT_DIR%\build" ^
    --specpath "%OUTPUT_DIR%" ^
    --add-data "gleanchwah;gleanchwah" ^
    --add-data "desktop;desktop" ^
    --add-data "community;community" ^
    --add-data "skills;skills" ^
    --add-data "tools;tools" ^
    --hidden-import uvicorn.logging ^
    --hidden-import uvicorn.loops.auto ^
    --hidden-import uvicorn.protocols.http.auto ^
    --hidden-import uvicorn.protocols.websockets.auto ^
    --hidden-import fastapi ^
    --hidden-import pydantic ^
    --hidden-import sqlalchemy ^
    --hidden-import aiosqlite ^
    --hidden-import jieba ^
    --hidden-import networkx ^
    --hidden-import rank_bm25 ^
    --hidden-import sklearn ^
    run_cli.py
if %errorlevel% neq 0 (
    echo [ERROR] CLI 可执行程序构建失败
    exit /b 1
)

REM Build API server executable
echo [2/2] 构建 API 服务器可执行程序 (gleanchwah-server.exe) ...
.venv\Scripts\pyinstaller --clean --noconfirm --onefile --name gleanchwah-server ^
    --distpath "%OUTPUT_DIR%" --workpath "%OUTPUT_DIR%\build-server" ^
    --specpath "%OUTPUT_DIR%" ^
    --add-data "gleanchwah;gleanchwah" ^
    --add-data "desktop;desktop" ^
    --add-data "community;community" ^
    --add-data "skills;skills" ^
    --add-data "tools;tools" ^
    --hidden-import uvicorn.logging ^
    --hidden-import uvicorn.loops.auto ^
    --hidden-import uvicorn.protocols.http.auto ^
    --hidden-import uvicorn.protocols.websockets.auto ^
    --hidden-import fastapi ^
    --hidden-import pydantic ^
    --hidden-import sqlalchemy ^
    --hidden-import aiosqlite ^
    --hidden-import jieba ^
    --hidden-import networkx ^
    --hidden-import rank_bm25 ^
    --hidden-import sklearn ^
    run_server.py
if %errorlevel% neq 0 (
    echo [ERROR] API 服务器可执行程序构建失败
    exit /b 1
)

echo.
echo [OK] 可执行程序构建完成
echo  输出目录: %OUTPUT_DIR%
echo.
echo  使用示例:
echo    %OUTPUT_DIR%\gleanchwah.exe -h
echo    %OUTPUT_DIR%\gleanchwah-server.exe
echo.
