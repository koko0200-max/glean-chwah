# GleanChwah v0.8.0 本地内测指南

> 本指南面向本地内测人员，覆盖 Python wheel、PyInstaller 可执行程序、Docker 镜像三种交付形态的核心验证步骤。

> 新功能：社区在线注册中心、多模态输入网关、DAG 工作流引擎、可观测性平台、Dashboard 实时指标。
> 详见 `docs/v0.8.0_RELEASE.md`。

---

## 1. 前置条件

- Windows 10/11 或 Linux/macOS（Docker 部分）
- Python 3.10 ~ 3.12（推荐 3.12）
- Git（可选，用于拉取源码）

---

## 2. 交付物清单

| 交付物 | 路径 | 说明 |
|--------|------|------|
| 源码 wheel | `dist/gleanchwah-0.7.0-py3-none-any.whl` | pip 安装包 |
| 源码 sdist | `dist/gleanchwah-0.7.0.tar.gz` | 源码分发包 |
| CLI 可执行程序 | `dist/gleanchwah.exe` | Windows 单文件 CLI |
| API 服务器可执行程序 | `dist/gleanchwah-server.exe` | Windows 单文件 API 服务 |
| Docker 镜像配置 | `Dockerfile`、`docker-compose.yml` | 容器化部署 |
| 构建脚本 | `scripts/build_exe.bat`、`scripts/build_docker.bat` | 一键重新构建 |
| 启动脚本 | `scripts/start_server.bat` | 一键启动源码 API 服务 |

---

## 3. 形态 A：Python wheel 安装验证

### 3.1 创建并激活虚拟环境（推荐）

```powershell
# Windows PowerShell
python -m venv .venv
.venv\Scripts\activate
```

### 3.2 安装 wheel

```powershell
pip install dist\gleanchwah-0.7.0-py3-none-any.whl
```

### 3.3 CLI 基础验证

```powershell
# 帮助信息
gleanchwah -h

# 查看配置
gleanchwah config

# 列出技能
gleanchwah skills list

# GWT 认知核心测试
gleanchwah gwt think "如何优化这个项目的索引速度？"
gleanchwah gwt cycle --cycles 3
```

### 3.4 API 服务验证

```powershell
# 启动服务（默认 127.0.0.1:8765）
scripts\start_server.bat

# 另开终端检查健康检查
python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8765/api/health').read().decode())"

# OpenAPI 文档
start http://127.0.0.1:8765/docs
```

### 3.5 CodeGraph + GWT API 验证

```powershell
# 1. 索引当前项目
curl -X POST http://127.0.0.1:8765/api/codegraph/index `
  -H "Content-Type: application/json" `
  -d '{"path":"'"$(pwd)"'","project":"self"}'

# 2. 搜索符号
curl "http://127.0.0.1:8765/api/codegraph/search?q=GlobalWorkspace"

# 3. GWT 思考
curl -X POST http://127.0.0.1:8765/api/gwt/think `
  -H "Content-Type: application/json" `
  -d '{"prompt":"分析一下这个项目的核心架构"}'

# 4. GWT 自动循环
curl -X POST http://127.0.0.1:8765/api/gwt/cycle `
  -H "Content-Type: application/json" `
  -d '{"max_cycles":2}'
```

### 3.6 v0.8.0 新功能 API 验证

```powershell
# 在线注册中心
curl http://127.0.0.1:8765/api/registry/skills
curl -X POST http://127.0.0.1:8765/api/registry/submit `
  -H "Content-Type: application/json" `
  -d '{"name":"my-skill","version":"1.0.0","description":"demo","source_url":"file://x"}'

# Hub 生态
curl http://127.0.0.1:8765/api/hub/stats
curl http://127.0.0.1:8765/api/hub/workflows

# 多模态
echo "hello" > note.txt
curl -X POST http://127.0.0.1:8765/api/multimodal/process `
  -H "Content-Type: application/json" `
  -d '{"path":"note.txt"}'

# 工作流
curl http://127.0.0.1:8765/api/workflows
curl -X POST http://127.0.0.1:8765/api/workflows/run `
  -H "Content-Type: application/json" `
  -d '{"name":"data-quality-pipeline"}'

# 可观测性
curl http://127.0.0.1:8765/api/observability/status
curl http://127.0.0.1:8765/metrics

# Dashboard 聚合指标
curl http://127.0.0.1:8765/api/dashboard/metrics
```

### 3.7 v0.8.0 新功能 CLI 验证

```powershell
gleanchwah hub stats
gleanchwah hub submit <skill-dir>
gleanchwah multimodal note.txt
gleanchwah workflow list
gleanchwah workflow run data-quality-pipeline
gleanchwah observability status
```

---

## 4. 形态 B：PyInstaller 可执行程序验证

> 无需安装 Python 环境即可在 Windows 上运行（但仍需系统运行库）。

### 4.1 文件位置

- `dist\gleanchwah.exe`
- `dist\gleanchwah-server.exe`

### 4.2 CLI 可执行程序验证

```powershell
.\dist\gleanchwah.exe -h
.\dist\gleanchwah.exe config
.\dist\gleanchwah.exe gwt think "测试可执行程序"
```

### 4.3 API 服务器可执行程序验证

```powershell
# 启动服务（指定 host port）
.\dist\gleanchwah-server.exe 127.0.0.1 9876

# 另开终端
python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:9876/api/health').read().decode())"
```

### 4.4 重新构建可执行程序

```powershell
scripts\build_exe.bat
```

构建输出目录：`dist\exe\`（但实际单文件 exe 会生成在 `dist\` 根目录）。

---

## 5. 形态 C：Docker 镜像验证

> 当前开发机未安装 Docker，以下命令需在已安装 Docker 的环境中执行。

### 5.1 构建镜像

```powershell
# Windows
scripts\build_docker.bat

# 或自定义标签
scripts\build_docker.bat 0.7.0-local
```

### 5.2 运行容器

```powershell
# 基本运行
docker run -d -p 8765:8765 --name gleanchwah-api gleanchwah:0.7.0

# 带环境变量与持久化卷
docker run -d -p 8765:8765 `
  -e GLEANCHWAH_LLM_API_KEY=your-key `
  -v gleanchwah-data:/home/gleanchwah/.gleanchwah `
  --name gleanchwah-api gleanchwah:0.7.0
```

### 5.3 Docker Compose

```powershell
docker-compose up -d
docker-compose logs -f
```

### 5.4 容器内验证

```powershell
docker exec gleanchwah-api python -m gleanchwah.cli -h
docker exec gleanchwah-api curl -f http://localhost:8765/api/health
```

---

## 6. 推荐内测检查单

| 检查项 | wheel | exe | Docker | 通过标准 |
|--------|-------|-----|--------|----------|
| 安装/启动无报错 | ✓ | ✓ | ✓ | 命令返回 0 |
| `gleanchwah -h` | ✓ | ✓ | ✓ | 显示完整子命令列表 |
| `/api/health` | ✓ | ✓ | ✓ | 返回 JSON 且 `status=healthy` |
| CodeGraph 索引 | ✓ | ✓ | ✓ | 返回 indexed_files > 0 |
| CodeGraph 搜索 | ✓ | ✓ | ✓ | 返回 symbols 列表 |
| GWT `/think` | ✓ | ✓ | ✓ | 返回 cycle 结果 |
| GWT `/cycle` | ✓ | ✓ | ✓ | 返回 converged 字段 |
| 端口可自定义 | - | ✓ | ✓ | 通过参数/环境变量生效 |

---

## 7. 常见问题排查

### 7.1 `ImportError: No module named 'xxx'`

- wheel 形态：确认使用虚拟环境并安装 `dist/gleanchwah-0.7.0-py3-none-any.whl`
- exe 形态：如新增依赖，需更新 `dist/exe/gleanchwah.spec` 中的 `hiddenimports` 并重新运行 `scripts/build_exe.bat`

### 7.2 端口 8765 被占用

```powershell
# 查找占用进程
Get-NetTCPConnection -LocalPort 8765
# 结束进程
Stop-Process -Id <OwningProcessId> -Force
```

### 7.3 PyInstaller 启动后找不到模板/静态文件

- 已用 `--add-data` 将 `gleanchwah`、`desktop`、`community`、`skills`、`tools` 目录打包进 exe
- 代码中读取资源文件时，优先使用 `sys._MEIPASS` 兼容路径

### 7.4 Docker 构建失败

- 确认 Docker 版本 >= 24.0
- 如在中国大陆，可在 Dockerfile 中添加 pip 镜像源以加速下载

---

## 8. 测试结束后

```powershell
# 停止 API 服务
Get-NetTCPConnection -LocalPort 8765 -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }

# 停止 Docker 容器
docker stop gleanchwah-api
docker rm gleanchwah-api
```

---

## 9. 反馈模板

如在内测中发现问题，请记录：

1. 交付形态（wheel / exe / Docker）
2. 操作系统版本
3. 执行的命令
4. 完整的错误日志（文本或截图）
5. 复现步骤

---

*文档版本：v0.7.0*  
*最后更新：2026-07-29*
