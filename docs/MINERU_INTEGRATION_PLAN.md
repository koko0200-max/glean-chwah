# MinerU 集成方案（GleanChwah）

> 承接 `docs/OPEN_SOURCE_REFERENCE_EVAL.md` 中 🟢 第一梯队「计划内集成」项。
> 目标：把 MinerU 作为 GleanChwah 的**文档解析管线**，将 PDF / Office / 图片 / 网页转为 LLM-Ready Markdown/JSON，注入 RAG 检索层与学习循环（L0 觅食 / L1 结晶）。
> 状态：**核心代码已落地（2026-07-27）**——`gleanchwah/integrations/mineru_client.py`（CLI+REST 双模式，零硬依赖，绝不 `import mineru`）+ `POST /api/ingest/parse` + `/api/ingest/parse/upload`（复用 admin 鉴权）+ 离线单测 `test_mineru_client.py`。待办：RAG/L0 数据入口接线、docker-compose sidecar、CI grep 合规护栏、文档重生成。

---

## 1. 关键约束（来自评估，红线）

- MinerU 主代码已转向宽松许可（基于 Apache-2.0 的自定义许可），但 **DocLayout-YOLO 等模型权重仍受 AGPL-3.0 约束**。
- **红线：绝不静态链接 / 不合入 AGPL 模型代码**。必须以**独立进程 / MCP Server / REST** 方式调用，做到物理隔离。
- GleanChwah 主框架为 MIT；任何 AGPL 组件只能以「网络调用 / 子进程」形态存在，框架代码不得 `import` 其模型模块。

---

## 2. 集成架构（三种模式，推荐 A）

| 模式 | 形态 | AGPL 隔离 | 复杂度 | 推荐度 |
|---|---|---|---|---|
| **A. MCP / REST 微服务** | MinerU 跑独立进程或 sidecar 容器，框架经网络调用 | ✅ 完全隔离 | 中 | ⭐ 默认 |
| B. CLI 子进程 | `mineru` 命令经 subprocess 调用，结果落盘读取 | ✅ 隔离 | 低 | 本地开发先用 |
| C. Python SDK 直引 | `import mineru` 作为可选 `[mineru]` extra | ⚠️ 仍 import AGPL 模型路径 | 低 | 仅自托管单租户，不默认 |

**结论**：默认走 **模式 A（REST/MCP）**，开发期用 **模式 B（CLI）** 快速跑通；模式 C 不列入默认，仅供用户自有实例按需开启并在 README 注明 AGPL 义务。

---

## 3. 数据流向

```
原始文档 (PDF/Office/图片/网页)
   │
   ▼  MinerU.parse()
   ├─ markdown        （正文，广告/导航已去）
   ├─ json            （结构化：公式→LaTeX，表格→HTML，版面块）
   └─ metadata        （来源/页码/语言/耗时）
   │
   ▼  GleanChwah DocumentStore
   │
   ├─► RAG 索引（与 Hyper Extract 超图检索协同，见评估阶段1）
   └─► 学习循环入口（L0 觅食采集 → L1 沙箱结晶）
```

---

## 4. 代码落点（提议）

### 4.1 客户端 `gleanchwah/integrations/mineru_client.py`
统一接口，封装三种模式；框架其余部分只依赖此接口，不直接碰 MinerU 内部。

```python
from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass
import os

@dataclass
class ParsedDocument:
    markdown: str
    json: dict
    metadata: dict

class MinerUClient(ABC):
    @abstractmethod
    async def parse(self, source: str, *, lang: str = "ch") -> ParsedDocument: ...

class MinerUCLIClient(MinerUClient):
    """模式 B：subprocess 调 mineru CLI，读取输出目录。"""
    def __init__(self, bin_path: str = "mineru"):
        self.bin = bin_path
    async def parse(self, source: str, *, lang: str = "ch") -> ParsedDocument:
        # asyncio.create_subprocess_exec("mineru", source, "--lang", lang, ...)
        ...

class MinerURestClient(MinerUClient):
    """模式 A：HTTP 调 MinerU REST（sidecar）。"""
    def __init__(self, endpoint: str = os.getenv("GLEANCHWAH_MINERU_ENDPOINT", "http://mineru:8000")):
        self.base = endpoint
    async def parse(self, source: str, *, lang: str = "ch") -> ParsedDocument:
        # httpx.AsyncClient().post(f"{self.base}/v1/parse", ...)
        ...

def get_mineru_client() -> MinerUClient:
    mode = os.getenv("GLEANCHWAH_MINERU_MODE", "cli")
    return {"cli": MinerUCLIClient, "rest": MinerURestClient}.get(mode, MinerUCLIClient)()
```

### 4.2 配置（env / `gleanchwah/config.py`）
```
GLEANCHWAH_MINERU_MODE=cli|rest        # 默认 cli（开发），生产 rest
GLEANCHWAH_MINERU_ENDPOINT=http://mineru:8000
GLEANCHWAH_MINERU_BIN=mineru
```

### 4.3 API 端点（`desktop/server/api.py`）
新增 `POST /api/ingest/parse`：接收文件路径或上传文件 → 调 `MinerUClient.parse` → 返回解析结果；**复用现有鉴权门禁**（admin/audit 401 已验证）。异步大文档经 `sse-starlette` 推进度（框架已装 sse-starlette）。

### 4.4 Agent 工具 / 插件
把解析能力暴露为内部 tool 或 MCP tool，供 L0 觅食阶段调用「把这份文档吃进知识库」。

---

## 5. 部署（Docker）

`docker-compose.yml` 增 `mineru` sidecar，与 `gleanchwah` 同网络，框架经 `http://mineru:8000` 调用：

```yaml
services:
  gleanchwah:
    build: .
    ports: ["8765:8765"]
    environment:
      - GLEANCHWAH_MINERU_MODE=rest
      - GLEANCHWAH_MINERU_ENDPOINT=http://mineru:8000
    depends_on: [mineru]
  mineru:
    image: opendatalab/mineru:latest   # 或自构建
    expose: ["8000"]
```

> 注意：本仓库 Dockerfile 的 P0 依赖缺陷（`--no-deps` 子集缺漏）已修，框架容器自身可正常启动后再挂 mineru sidecar。

---

## 6. 测试策略
- **单测**：mock MinerU 响应，验证 client 解析 / 错误 / 超时路径（pytest，glean venv 已就绪）。
- **集成测**：起 MinerU 容器，跑端到端 `/api/ingest/parse` → RAG 入库。
- **合规护栏（CI）**：grep 确认 `gleanchwah/**/*.py` 未出现 `import mineru` / `from mineru`（仅 `integrations/mineru_client.py` 经网络/子进程调用），防止 AGPL 意外合入。

---

## 7. 实施步骤（建议分阶段）
1. 加 `gleanchwah/integrations/mineru_client.py`（CLI 模式先跑通，零外部依赖）。
2. 加 `POST /api/ingest/parse` 端点 + 复用鉴权。
3. 把解析结果接入 RAG / 学习循环数据入口（L0 觅食）。
4. 加 `docker-compose.yml` mineru sidecar + REST 模式。
5. 补单测 / 集成测 + 合规 grep 护栏。

---

## 8. 风险与缓解
| 风险 | 缓解 |
|---|---|
| AGPL 模型权重传染 | 严格网络/子进程隔离；CI grep 护栏；README 注明合规边界 |
| MinerU 版本/许可变动 | 锁定镜像版本；跟踪上游 LICENSE 变更 |
| 大文档解析耗时 | 异步任务 + `sse-starlette` 进度回调（已装） |
| sidecar 不可用 | client 降级：rest→cli 回退，失败时明确 503 |

---

## 9. 后续候选（评估阶段1 其余项）
- **Hyper Extract**（超图 RAG，Apache-2.0，纯 Python 可直合）：作为 RAG 检索层升级，与 MinerU 解析形成「解析→结构化→超图检索」闭环。可在 MinerU 接入稳定后启动。
- **code-review-graph**（MIT，Python）：代码类上下文精准裁剪，降本提速。
