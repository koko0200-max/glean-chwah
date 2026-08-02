#Requires -Version 5.1
# ═══════════════════════════════════════════════════════════════════
#  拾遗 (GleanChwah) v0.9.2 — Windows PowerShell 一键安装脚本
#
#  用法:
#    .\scripts\install.ps1                    # 交互式安装
#    .\scripts\install.ps1 -All              # 安装全部可选依赖
#    .\scripts\install.ps1 -Extras ml,rag    # 安装指定可选组
#    .\scripts\install.ps1 -ChinaMirror      # 使用清华镜像加速
#    .\scripts\install.ps1 -SkipVenv         # 跳过虚拟环境创建
# ═══════════════════════════════════════════════════════════════════

[CmdletBinding()]
param(
    [switch]$All,
    [string]$Extras = "",
    [switch]$ChinaMirror,
    [switch]$SkipVenv,
    [switch]$SkipTests,
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Resolve-Path (Join-Path $PSScriptRoot "..")

function Write-Step([int]$step, [int]$total, [string]$msg) {
    Write-Host "[$step/$total] $msg" -ForegroundColor Cyan
}

function Write-OK([string]$msg = "") {
    Write-Host "  ✓ $msg" -ForegroundColor Green
}

function Write-Warn([string]$msg) {
    Write-Host "  ⚠ $msg" -ForegroundColor Yellow
}

function Write-Err([string]$msg) {
    Write-Host "  ✗ $msg" -ForegroundColor Red
}

# ── Banner ──────────────────────────────────────────────────────────
Write-Host ""
Write-Host "  ╔══════════════════════════════════════════╗" -ForegroundColor Magenta
Write-Host "  ║   拾遗 GleanChwah v0.9.2  安装向导      ║" -ForegroundColor Magenta
Write-Host "  ╚══════════════════════════════════════════╝" -ForegroundColor Magenta
Write-Host ""

# ── 1. 检查 Python ──────────────────────────────────────────────────
Write-Step 1 6 "检查 Python 环境..."

$pythonCmd = $null
foreach ($cmd in @("python", "python3", "py")) {
    try {
        $ver = & $cmd --version 2>&1
        if ($ver -match "Python (3\.\d+)") {
            $pyVer = [version]$matches[1]
            if ($pyVer -ge [version]"3.12") {
                $pythonCmd = $cmd
                break
            }
        }
    } catch { }
}

if (-not $pythonCmd) {
    Write-Err "未检测到 Python 3.12+。请从 https://www.python.org/downloads/ 安装。"
    exit 1
}
$pyVerStr = & $pythonCmd --version 2>&1
Write-OK "$pyVerStr (使用命令: $pythonCmd)"

# ── 2. 创建虚拟环境 ────────────────────────────────────────────────
$venvDir = Join-Path $ProjectRoot ".venv"
$venvPython = Join-Path $venvDir "Scripts\python.exe"
$venvPip = Join-Path $venvDir "Scripts\pip.exe"

if ($SkipVenv) {
    Write-Step 2 6 "跳过虚拟环境创建 (-SkipVenv)"
    $venvPython = $pythonCmd
    $venvPip = "$pythonCmd -m pip"
} elseif (Test-Path $venvDir) {
    if ($Force) {
        Write-Step 2 6 "删除旧虚拟环境 (-Force)..."
        Remove-Item $venvDir -Recurse -Force
        & $pythonCmd -m venv $venvDir
        Write-OK "虚拟环境已重建"
    } else {
        Write-Step 2 6 "虚拟环境已存在, 跳过创建"
    }
} else {
    Write-Step 2 6 "创建虚拟环境..."
    & $pythonCmd -m venv $venvDir
    if (-not $?) {
        Write-Err "创建虚拟环境失败"
        exit 1
    }
    Write-OK "虚拟环境已创建"
}

# ── 3. 配置 pip 镜像 ───────────────────────────────────────────────
Write-Step 3 6 "配置 pip..."

$mirrorArgs = @()
if ($ChinaMirror) {
    $mirrorArgs = @("-i", "https://pypi.tuna.tsinghua.edu.cn/simple")
    Write-OK "使用清华镜像源"
} else {
    Write-OK "使用默认 PyPI 源"
}

& $venvPython -m pip install --upgrade pip @mirrorArgs -q 2>&1 | Out-Null

# ── 4. 安装依赖 ────────────────────────────────────────────────────
Write-Step 4 6 "安装依赖 (可能需要 1-5 分钟)..."

$extrasList = @("doc")
if ($All) {
    $extrasList = @("all")
    Write-Host "  安装全部可选依赖..." -ForegroundColor DarkGray
} elseif ($Extras) {
    $extrasList = @($Extras.Split(",") | ForEach-Object { $_.Trim() })
    Write-Host "  安装指定可选组: $($extrasList -join ', ')" -ForegroundColor DarkGray
} else {
    Write-Host "  安装核心 + doc 依赖 (默认)..." -ForegroundColor DarkGray
    Write-Host "  提示: 用 -All 安装全部, 或 -Extras ml,rag,analytics 选择组" -ForegroundColor DarkGray
}

$extrasStr = $extrasList -join ","
$installTarget = ".[$extrasStr]"

& $venvPip install -e $installTarget @mirrorArgs --no-cache-dir 2>&1 | ForEach-Object {
    if ($_ -match "Successfully installed") { Write-OK $_ }
    elseif ($_ -match "ERROR") { Write-Warn $_ }
}

if (-not $?) {
    Write-Warn "完整安装失败, 尝试核心依赖..."
    & $venvPip install -e . @mirrorArgs --no-cache-dir
    if (-not $?) {
        Write-Err "依赖安装失败。请检查网络连接。"
        Write-Host "  可尝试: .\scripts\install.ps1 -ChinaMirror" -ForegroundColor Yellow
        exit 1
    }
}
Write-OK "依赖安装完成"

# ── 5. 验证安装 ────────────────────────────────────────────────────
Write-Step 5 6 "验证安装..."

$env:PYTHONPATH = $ProjectRoot
$verCheck = & $venvPython -c "import gleanchwah; print(gleanchwah.__version__)" 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Err "安装验证失败"
    exit 1
}
Write-OK "gleanchwah v$verCheck 导入成功"

# ── 6. 快速测试 ────────────────────────────────────────────────────
if (-not $SkipTests) {
    Write-Step 6 6 "快速测试 (核心模块)..."

    $testResult = & $venvPython -m pytest `
        "gleanchwah/tests/test_core.py" `
        "gleanchwah/tests/test_orchestrator.py" `
        -q --tb=no -p no:warnings 2>&1

    if ($LASTEXITCODE -eq 0) {
        Write-OK "核心测试通过"
    } else {
        Write-Warn "部分测试未通过, 但安装已完成"
    }
} else {
    Write-Step 6 6 "跳过测试 (-SkipTests)"
}

# ── .env 配置引导 ──────────────────────────────────────────────────
$envFile = Join-Path $ProjectRoot ".env"
$envExample = Join-Path $ProjectRoot ".env.example"

if (-not (Test-Path $envFile) -and (Test-Path $envExample)) {
    Write-Host ""
    Write-Host "  检测到未配置 .env 文件" -ForegroundColor Yellow
    $createEnv = Read-Host "  是否从 .env.example 创建 .env? (Y/n)"
    if ($createEnv -ne "n" -and $createEnv -ne "N") {
        Copy-Item $envExample $envFile
        Write-OK ".env 已创建, 请编辑填入 DeepSeek API Key"
    }
}

# ── 完成 ───────────────────────────────────────────────────────────
Write-Host ""
Write-Host "  ╔══════════════════════════════════════════╗" -ForegroundColor Green
Write-Host "  ║             安装完成!                    ║" -ForegroundColor Green
Write-Host "  ╚══════════════════════════════════════════╝" -ForegroundColor Green
Write-Host ""
Write-Host "  下一步:" -ForegroundColor White
if (-not $SkipVenv) {
    Write-Host "    .venv\Scripts\gleanchwah -h     # 查看所有命令" -ForegroundColor Gray
    Write-Host "    .venv\Scripts\gleanchwah run    # 运行 Agent" -ForegroundColor Gray
    Write-Host "    .venv\Scripts\gleanchwah skill pack list  # 查看技能包" -ForegroundColor Gray
} else {
    Write-Host "    gleanchwah -h                  # 查看所有命令" -ForegroundColor Gray
    Write-Host "    gleanchwah run                 # 运行 Agent" -ForegroundColor Gray
}
Write-Host ""
Write-Host "  桌面模式:" -ForegroundColor White
Write-Host "    cd desktop; npm install; npm run dev" -ForegroundColor Gray
Write-Host ""