@echo off
REM ═══════════════════════════════════════════════════════════════════
REM  拾遗 (GleanChwah) v0.9.2 — Windows 一键安装脚本
REM ═══════════════════════════════════════════════════════════════════

setlocal enabledelayedexpansion
cd /d "%~dp0.."

echo.
echo  ╔══════════════════════════════════════════╗
echo  ║   拾遗 GleanChwah v0.9.2  安装向导      ║
echo  ╚══════════════════════════════════════════╝
echo.

REM ── 1. 检查 Python ──
where python >nul 2>nul
if %errorlevel% neq 0 (
    echo [ERROR] 未检测到 Python。请安装 Python 3.12+。
    echo          https://www.python.org/downloads/
    pause
    exit /b 1
)
for /f "tokens=2 delims= " %%v in ('python --version 2^>^&1') do set PYVER=%%v
echo [1/5] Python %PYVER% √

REM ── 2. 创建虚拟环境 ──
if exist ".venv" (
    echo [2/5] 虚拟环境已存在, 跳过创建
) else (
    echo [2/5] 创建虚拟环境 ...
    python -m venv .venv
    if %errorlevel% neq 0 (
        echo [ERROR] 创建虚拟环境失败
        pause
        exit /b 1
    )
)
echo [2/5] 虚拟环境就绪 √

REM ── 3. 安装依赖 ──
echo [3/5] 安装核心依赖 (约 1-3 分钟) ...
.venv\Scripts\python -m pip install --upgrade pip -q --no-cache-dir 2>nul
.venv\Scripts\pip install -e ".[doc]" --no-cache-dir
if %errorlevel% neq 0 (
    echo [WARN] 完整安装失败, 尝试核心依赖 ...
    .venv\Scripts\pip install -e . --no-cache-dir
    if %errorlevel% neq 0 (
        echo [ERROR] 依赖安装失败。请检查网络连接。
        echo         可尝试: .venv\Scripts\pip install -e . -i https://pypi.tuna.tsinghua.edu.cn/simple
        pause
        exit /b 1
    )
)
echo [3/5] 核心依赖安装完成 √

REM ── 4. 验证安装 ──
echo [4/5] 验证安装 ...
.venv\Scripts\python -c "import gleanchwah; print('版本: v'+gleanchwah.__version__)" 2>nul
if %errorlevel% neq 0 (
    echo [ERROR] 安装验证失败
    pause
    exit /b 1
)
echo [4/5] 安装验证通过 √

REM ── 5. 快速测试 ──
echo [5/5] 快速测试 (仅核心模块) ...
.venv\Scripts\python -m pytest gleanchwah/tests/test_core.py gleanchwah/tests/test_orchestrator.py -q --tb=no -p no:warnings 2>nul
if %errorlevel% neq 0 (
    echo [WARN] 部分测试未通过, 但安装已完成
) else (
    echo [5/5] 核心测试通过 √
)

echo.
echo  ╔══════════════════════════════════════════╗
echo  ║             安装完成!                    ║
echo  ╚══════════════════════════════════════════╝
echo.
echo  下一步:
echo    scripts\start.bat              -- 启动交互式 Agent
echo    .venv\Scripts\gleanchwah -h    -- 查看所有命令
echo    .venv\Scripts\gleanchwah run   -- 运行 Agent
echo.
echo  桌面模式:
echo    cd desktop ^&^& npm install ^&^& npm run dev
echo.
echo  配置:
echo    复制 .env.example 为 .env, 填入 DeepSeek API Key
echo.
endlocal
