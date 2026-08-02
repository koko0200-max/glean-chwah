# 拾遗 (GleanChwah) v0.9.2 — 安装指南

> 通用 AI Agent 框架，融合学习循环、插件系统、分析引擎

## 系统要求

| 组件 | 最低版本 | 说明 |
|------|---------|------|
| Python | 3.12+ | 必须 |
| Node.js | 18+ | 桌面模式可选 |
| Git | 2.0+ | 必须 |
| 磁盘空间 | 500MB | 核心 + 依赖 |
| 内存 | 2GB | 推荐 4GB+ |

## 快速安装

### Windows

```bat
git clone https://gitee.com/koko0200/glean-chwah.git
cd glean-chwah
scripts\install.bat
```

### Linux / macOS

```bash
git clone https://gitee.com/koko0200/glean-chwah.git
cd glean-chwah
chmod +x scripts/install.sh
scripts/install.sh
```

### 手动安装

```bash
git clone https://gitee.com/koko0200/glean-chwah.git
cd glean-chwah
python -m venv .venv

# Windows
.venv\Scripts\activate
# Linux/Mac
source .venv/bin/activate

pip install -e ".[doc]"
```

## 配置

1. 复制环境变量模板：
   ```bash
   cp .env.example .env
   ```

2. 编辑 `.env`，填入你的 DeepSeek API Key：
   ```env
   GLEANCHWAH_LLM_API_KEY=your-api-key-here
   ```

3. （可选）配置其他 LLM 提供商：
   ```env
   GLEANCHWAH_LLM_PROVIDER=deepseek
   GLEANCHWAH_LLM_BASE_URL=https://api.deepseek.com
   GLEANCHWAH_LLM_MODEL=deepseek-v4-flash
   ```

## 运行

### 命令行模式

```bash
gleanchwah run          # 启动交互式 Agent
gleanchwah -h           # 查看所有命令
gleanchwah skill list   # 列出所有技能
```

### 桌面模式

```bash
cd desktop
npm install
npm run dev             # 开发模式
npm run build           # 打包
```

### API 服务模式

```bash
# 全功能 API (端口 8765)
python -m desktop.server.api

# 轻量 API (端口 8000)
python -m gleanchwah.api
```

## 可选依赖

按需安装额外功能包：

```bash
# 文档处理 (Excel/Word/PPT/PDF)
pip install -e ".[doc]"

# 机器学习 (scikit-learn/whisper)
pip install -e ".[ml]"

# 向量检索 (chromadb)
pip install -e ".[vector]"

# RAG 全套
pip install -e ".[rag]"

# 自动化 (selenium/pywinauto)
pip install -e ".[automation]"

# 数据库 (asyncpg/alembic)
pip install -e ".[db]"

# 开发工具 (pytest/ruff)
pip install -e ".[dev]"

# 全部安装
pip install -e ".[all]"
```

## Docker 部署

```bash
# 构建镜像
docker build -t gleanchwah:0.9.2 .

# 运行
docker run -p 8765:8765 --env-file .env gleanchwah:0.9.2

# 或使用 docker-compose
docker-compose up -d
```

## 验证安装

```bash
# 验证版本
python -c "import gleanchwah; print(gleanchwah.__version__)"

# 运行测试
python -m pytest gleanchwah/tests/ -q --tb=no -p no:warnings
```

## 常见问题

### Q: 安装依赖时网络超时？

使用国内镜像源：
```bash
pip install -e . -i https://pypi.tuna.tsinghua.edu.cn/simple
```

### Q: 桌面模式 Electron 无法启动？

开发模式下 `require("electron")` 会被 `node_modules/electron` 遮蔽。请使用 `npm run build` 打包后运行。

### Q: Whisper 语音转写首次加载慢？

首次使用会下载模型文件（约 1GB），后续会从缓存加载。可设置 `GLEANCHWAH_WHISPER_MODEL=base` 使用更小模型。

### Q: 测试中部分测试被 skip？

部分测试依赖可选包（chromadb、torch 等），未安装时自动跳过。安装对应可选依赖即可：`pip install -e ".[rag,ml]"`

## 卸载

```bash
# 删除虚拟环境
rm -rf .venv  # Linux/Mac
rmdir /s /q .venv  # Windows

# 或使用 pip 卸载
pip uninstall gleanchwah
```

---

**项目主页**: https://gitee.com/koko0200/glean-chwah
**问题反馈**: https://gitee.com/koko0200/glean-chwah/issues
**许可证**: MIT