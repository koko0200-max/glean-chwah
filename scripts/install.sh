#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════
#  拾遗 (GleanChwah) v0.9.2 — Linux/Mac 一键安装脚本
#
#  用法:
#    ./scripts/install.sh                  # 交互式安装
#    ./scripts/install.sh --all            # 安装全部可选依赖
#    ./scripts/install.sh --extras ml,rag  # 安装指定可选组
#    ./scripts/install.sh --china-mirror   # 使用清华镜像加速
#    ./scripts/install.sh --skip-venv      # 跳过虚拟环境创建
# ═══════════════════════════════════════════════════════════════════
set -e

cd "$(dirname "$0")/.."

# ── 参数解析 ────────────────────────────────────────────────────────
ALL=false
EXTRAS=""
CHINA_MIRROR=false
SKIP_VENV=false
SKIP_TESTS=false
FORCE=false

while [[ $# -gt 0 ]]; do
    case "$1" in
        --all)         ALL=true; shift ;;
        --extras)      EXTRAS="$2"; shift 2 ;;
        --china-mirror) CHINA_MIRROR=true; shift ;;
        --skip-venv)   SKIP_VENV=true; shift ;;
        --skip-tests)  SKIP_TESTS=true; shift ;;
        --force)       FORCE=true; shift ;;
        -h|--help)
            head -13 "$0" | tail -11
            exit 0
            ;;
        *) echo "未知参数: $1"; exit 1 ;;
    esac
done

echo ""
echo  "╔══════════════════════════════════════════╗"
echo  "║   拾遗 GleanChwah v0.9.2  安装向导      ║"
echo  "╚══════════════════════════════════════════╝"
echo ""

# ── 1. 检查 Python ──────────────────────────────────────────────────
PYTHON=""
for cmd in python3 python; do
    if command -v "$cmd" &>/dev/null; then
        ver=$("$cmd" --version 2>&1 | grep -oP '3\.\d+')
        if [ -n "$ver" ] && [ "$(python3 -c "import sys; print(1 if sys.version_info >= (3,12) else 0)")" = "1" ]; then
            PYTHON="$cmd"
            break
        fi
    fi
done

if [ -z "$PYTHON" ]; then
    echo "  ✗ 未检测到 Python 3.12+。请安装 Python 3.12+。"
    exit 1
fi
PYVER=$($PYTHON --version 2>&1)
echo "[1/6] $PYVER ✓ (命令: $PYTHON)"

# ── 2. 创建虚拟环境 ────────────────────────────────────────────────
if [ "$SKIP_VENV" = true ]; then
    echo "[2/6] 跳过虚拟环境创建 (--skip-venv)"
    VENV_PY="$PYTHON"
    VENV_PIP="$PYTHON -m pip"
elif [ -d ".venv" ]; then
    if [ "$FORCE" = true ]; then
        echo "[2/6] 删除旧虚拟环境 (--force)..."
        rm -rf .venv
        $PYTHON -m venv .venv
        echo "[2/6] 虚拟环境已重建 ✓"
    else
        echo "[2/6] 虚拟环境已存在, 跳过创建 ✓"
    fi
    VENV_PY=".venv/bin/python"
    VENV_PIP=".venv/bin/pip"
else
    echo "[2/6] 创建虚拟环境..."
    $PYTHON -m venv .venv
    VENV_PY=".venv/bin/python"
    VENV_PIP=".venv/bin/pip"
    echo "[2/6] 虚拟环境已创建 ✓"
fi

# ── 3. 配置 pip 镜像 ───────────────────────────────────────────────
echo "[3/6] 配置 pip..."
MIRROR_ARGS=""
if [ "$CHINA_MIRROR" = true ]; then
    MIRROR_ARGS="-i https://pypi.tuna.tsinghua.edu.cn/simple"
    echo "  ✓ 使用清华镜像源"
else
    echo "  ✓ 使用默认 PyPI 源"
fi
$VENV_PY -m pip install --upgrade pip $MIRROR_ARGS -q 2>/dev/null

# ── 4. 安装依赖 ────────────────────────────────────────────────────
echo "[4/6] 安装依赖 (可能需要 1-5 分钟)..."

EXTRAS_LIST="doc"
if [ "$ALL" = true ]; then
    EXTRAS_LIST="all"
    echo "  安装全部可选依赖..."
elif [ -n "$EXTRAS" ]; then
    EXTRAS_LIST="$EXTRAS"
    echo "  安装指定可选组: $EXTRAS_LIST"
else
    echo "  安装核心 + doc 依赖 (默认)..."
    echo "  提示: 用 --all 安装全部, 或 --extras ml,rag,analytics 选择组"
fi

if ! $VENV_PIP install -e ".[$EXTRAS_LIST]" $MIRROR_ARGS --no-cache-dir 2>/dev/null; then
    echo "  ⚠ 完整安装失败, 尝试核心依赖..."
    $VENV_PIP install -e . $MIRROR_ARGS --no-cache-dir || {
        echo "  ✗ 依赖安装失败。请检查网络连接。"
        echo "          可尝试: ./scripts/install.sh --china-mirror"
        exit 1
    }
fi
echo "[4/6] 依赖安装完成 ✓"

# ── 5. 验证安装 ────────────────────────────────────────────────────
echo "[5/6] 验证安装..."
PYTHONPATH=. $VENV_PY -c "import gleanchwah; print('  ✓ gleanchwah v'+gleanchwah.__version__)" || {
    echo "  ✗ 安装验证失败"
    exit 1
}
echo "[5/6] 安装验证通过 ✓"

# ── 6. 快速测试 ────────────────────────────────────────────────────
if [ "$SKIP_TESTS" = true ]; then
    echo "[6/6] 跳过测试 (--skip-tests)"
elif PYTHONPATH=. $VENV_PY -m pytest gleanchwah/tests/test_core.py gleanchwah/tests/test_orchestrator.py -q --tb=no -p no:warnings 2>/dev/null; then
    echo "[6/6] 核心测试通过 ✓"
else
    echo "[6/6] ⚠ 部分测试未通过, 但安装已完成"
fi

# ── .env 配置引导 ──────────────────────────────────────────────────
if [ ! -f ".env" ] && [ -f ".env.example" ]; then
    echo ""
    echo "  检测到未配置 .env 文件"
    read -p "  是否从 .env.example 创建 .env? (Y/n) " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Nn]$ ]]; then
        cp .env.example .env
        echo "  ✓ .env 已创建, 请编辑填入 DeepSeek API Key"
    fi
fi

# ── 完成 ───────────────────────────────────────────────────────────
echo ""
echo  "╔══════════════════════════════════════════╗"
echo  "║             安装完成!                    ║"
echo  "╚══════════════════════════════════════════╝"
echo ""
if [ "$SKIP_VENV" = false ]; then
    echo  "下一步:"
    echo  "    .venv/bin/gleanchwah -h     # 查看所有命令"
    echo  "    .venv/bin/gleanchwah run    # 运行 Agent"
    echo  "    .venv/bin/gleanchwah skill pack list  # 查看技能包"
else
    echo  "下一步:"
    echo  "    gleanchwah -h               # 查看所有命令"
    echo  "    gleanchwah run              # 运行 Agent"
fi
echo  ""
echo  "桌面模式:"
echo  "    cd desktop && npm install && npm run dev"
echo  ""
