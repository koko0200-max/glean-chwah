@echo off
REM ═══════════════════════════════════════════════════════════════════
REM  拾遗 (GleanChwah) v0.9.2 — Windows 启动脚本
REM ═══════════════════════════════════════════════════════════════════

cd /d "%~dp0.."

if not exist ".venv\Scripts\python.exe" (
    echo [FAIL] 未找到虚拟环境。请先运行: scripts\install.bat
    pause
    exit /b 1
)

echo.
echo  ╔══════════════════════════════════════════╗
echo  ║        拾遗 GleanChwah 启动中...         ║
echo  ╚══════════════════════════════════════════╝
echo.

REM 检查 API Key
if "%GLEANCHWAH_LLM_API_KEY%"=="" (
    if "%GLEANCHWAH_DEEPSEEK_API_KEY%"=="" (
        if "%DEEPSEEK_API_KEY%"=="" (
            echo [提示] 未设置 API Key。请设置环境变量:
            echo        set GLEANCHWAH_LLM_API_KEY=sk-your-key-here
            echo        或在 config.json 中配置
            echo.
        )
    )
)

REM 默认启动交互式 Agent (如传入参数则透传，方便 "start.bat desktop" 等)
if "%~1"=="" (
    .venv\Scripts\gleanchwah run
) else (
    .venv\Scripts\gleanchwah %*
)
