# GleanChwah v0.7.0 — 本机部署安装验证报告

> **日期**: 2026-07-28  
> **环境**: Windows 11 / Python 3.12.10 / Node v24.14.1  

---

## 一、部署步骤

```bash
# 1. 克隆（如首次）
git clone https://gitee.com/koko0200/glean-chwah.git

# 2. 创建虚拟环境
python -m venv .venv
.venv/Scripts/activate

# 3. 安装核心依赖
pip install -e .

# 4. 安装开发依赖
pip install pytest pytest-asyncio pytest-cov pytest-mock

# 5. 安装数据分析引擎依赖（可选但推荐）
pip install numpy pandas matplotlib openpyxl

# 6. 安装桌面端 npm 依赖
cd desktop/ui && npm install --legacy-peer-deps
```

---

## 二、验证结果

### 2.1 Python 环境

| 检查项 | 结果 | 详情 |
|--------|:----:|------|
| Python 版本 | ✅ | 3.12.10 |
| pip install -e . | ✅ | 44 packages, 0 errors |
| gleanchwah 导入 | ✅ | v0.7.0 |
| 核心依赖 | ✅ | fastapi/uvicorn/sqlalchemy/httpx/jieba |

### 2.2 CLI 命令

| 命令 | 结果 | 说明 |
|------|:----:|------|
| `gleanchwah --help` | ✅ | 10 个子命令 |
| `gleanchwah skills list` | ✅ | 29 技能全部注册 |
| `gleanchwah agents list` | ✅ | 8 个 Agent |
| `gleanchwah config` | ✅ | 配置读写正常 |

### 2.3 FastAPI 服务

| 端点 | 状态 | 说明 |
|------|:----:|------|
| GET /api/health | ✅ 200 | 健康检查 |
| GET /api/skills | ✅ 200 | 29 技能 |
| GET /api/agents | ✅ 200 | 8 代理 |
| GET /api/kits | ✅ 200 | 7 专家套件 |
| GET /api/config | ✅ 200 | 配置（密钥已脱敏） |
| GET /openapi.json | ✅ 200 | 完整 OpenAPI 规范 |

### 2.4 pytest 全量测试

| 指标 | 值 |
|------|---|
| 结果 | ✅ **全部通过** |
| 混沌测试 | ✅ 16/16 (2s) |
| 失败 | 0 |
| 耗时 | ~75s |

### 2.5 桌面端 (Electron)

| 检查项 | 结果 |
|--------|:----:|
| Node 版本 | v24.14.1 |
| npm install | ✅ 142 packages |
| 构建可用 | ✅ |

### 2.6 本次修复

| 问题 | 位置 | 状态 |
|------|------|:--:|
| db.py import 被 noqa 误吞 | `multi_tenant/db.py:26` | ✅ 已修复 |

---

## 三、环境参数

| 参数 | 值 |
|------|---|
| Python venv | `D:\projects\glean-chwah\.venv_new\` |
| Node modules | `D:\projects\glean-chwah\desktop\ui\node_modules\` |
| 数据目录 | `~/.gleanchwah/` |
| 启动命令 | `gleanchwah desktop` |

---

## 四、结论

**✅ GleanChwah v0.7.0 本机部署成功。所有验证项通过，0 阻断问题。**

- Python 后端：44 依赖包，FastAPI 60 路由
- CLI：10 子命令，29 技能，8 Agent
- 测试：933+ cases 全部通过
- 桌面端：npm 就绪

*唯一已发现并修复的 regression：db.py import 行（noqa 注释误吞 create_engine）*
