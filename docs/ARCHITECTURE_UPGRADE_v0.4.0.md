# 拾遗 v0.7.0 — 五大项目融合 + Flint 底层预留 + 统一生态接口

> 版本：v0.3.0-beta → v0.7.0 ｜ 日期：2026-07-24
>
> 核心策略：从底层开始补充 → 必要时调整架构 → Flint 思路重新推导、底层预留 → 统一接口扩大生态

---

## 一、总策略：三层融合模型

```text
┌─────────────────────────────────────────────────────────────────┐
│                    拾遗 v0.7.0 融合架构                         │
├─────────────────────────────────────────────────────────────────┤
│                                                             │
│  Layer 5: 🆕 自进化层 —— Evolver GEP 思路重新推导        │
│          ├─ Gene Registry (技能→基因拆解)                   │
│          ├─ Capsule Builder (基因组封装)                    │
│          ├─ Evolution Engine (变异+选择)                    │
│          └─ Nudge Bridge (用户确认安全闭环)                │
│                                                             │
│  Layer 4: 🆕 生成层 —— Sana + Flint 底层预留              │
│          ├─ Image Backend Router (Seedream/Sana)           │
│          ├─ 🆕 Chart Engine Abstraction (Flint 思路推导)    │
│          │   ├─ Semantic Types System (70+ 类型)            │
│          │   ├─ Auto Layout Engine (自动布局推导)           │
│          │   └─ Multi-Backend Compiler (ECharts/matplotlib) │
│          └─ Video Backend (SANA-Video)                     │
│                                                             │
│  Layer 3: 🔄 知识层 —— prompts.chat + Omi 思路融合       │
│          ├─ Prompt Kits (私有 prompts.chat 实例)            │
│          ├─ Cross-Device Sync (Omi 跨设备同步)              │
│          └─ Full Capture Stream (Omi 全量记忆捕获)          │
│                                                             │
│  Layer 2: 🔄 引擎层 —— Goose MCP 思路融合                  │
│          ├─ MCP Extension Hub (标准化扩展协议)              │
│          ├─ Multi-Provider Router (多模型路由)               │
│          └─ 🆕 Unified Interface Layer (统一生态接口)         │
│                                                             │
│  Layer 1: 🔄 数据层 —— Evolver Gene + Omi Capture          │
│          ├─ Gene Memory Store (基因化记忆结构)              │
│          ├─ Full Capture Stream (全量数据捕获)              │
│          └─ FTS5 + CJK (中文全文搜索)                      │
│                                                             │
│  Layer 0: ✅ 基础层 —— 保持不变                            │
│          ├─ FastAPI + SSE + SQLite + Chroma + Docker         │
│          └─ Electron + React + Vite + TailwindCSS             │
│                                                             │
├─────────────────────────────────────────────────────────────────┤
│                  🆕 统一生态接口层                             │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │  Unified Interface Protocol (UIP)                    │   │
│  │                                                     │   │
│  │  Standard Adapters:                                  │   │
│  │  ┌──────────┐ ┌──────────┐ ┌────────────────────┐   │   │
│  │  │ MCP      │ │ GEP      │ │ Omi Capture       │   │
│  │  │ Adapter  │ │ Adapter  │ │ Adapter           │   │
│  │  │ (Goose)  │ │(Evolver) │ │ (Omi)            │   │
│  │  └──────────┘ └──────────┘ └────────────────────┘   │   │
│  │  ┌──────────┐ ┌──────────┐ ┌────────────────────┐   │   │
│  │  │ Flint    │ │ Sana     │ │ prompts.chat       │   │
│  │  │ Adapter  │ │ Adapter  │ │ Adapter           │   │
│  │  │ (Chart)  │ │ (Image)   │ │ (Prompt)          │   │
│  │  └──────────┘ └──────────┘ └────────────────────┘   │   │
│  └─────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
```

---

## 二、Flint 底层逻辑预留 + 重新推导

### 2.1 策略

```text
Flint 当前状态：
  TypeScript 实现，Python 移植（flint-py）源码预览中

拾遗策略：
  Step 1: 学习 Flint 核心设计思路（语义类型系统 + 自动布局引擎 + 多后端编译）
  Step 2: 用 Python 重新推导核心算法，预留底层抽象接口
  Step 3: 当前使用 matplotlib/echarts-python 作为过渡后端
  Step 4: 等 flint-py 正式发布后，替换为 Flint Python 后端
```

### 2.2 Chart Engine Abstraction Layer（底层预留）

```python
# gleanchwah/engine/chart/abstractions.py

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Protocol

# ── Flint-compatible Semantic Types ───────────────────────────

class SemanticType(ABC):
    """语义类型基类 — 与 Flint 70+ 类型体系兼容"""
    
    @abstractmethod
    def infer_scale_type(self) -> str:
        """推导 scale 类型：linear / log / band / time"""
        ...
    
    @abstractmethod
    def infer_sort_order(self) -> str:
        """推导排序：ascending / descending / nominal"""
        ...

class QuantityType(SemanticType):
    """数值类型"""
    def infer_scale_type(self) -> str: return "linear"
    def infer_sort_order(self) -> str: return "descending"

class CategoryType(SemanticType):
    """分类类型"""
    def infer_scale_type(self) -> str: return "band"
    def infer_sort_order(self) -> str: return "nominal"

# ── 70+ 语义类型注册表（与 Flint 兼容）────────────────────

SEMANTIC_TYPE_REGISTRY = {
    "Quantity": QuantityType,
    "Price": QuantityType,
    "Temperature": QuantityType,
    "Category": CategoryType,
    "Country": CategoryType,
    "City": CategoryType,
    "Date": "TemporalType",
    "Rank": "OrdinalType",
    "Percentage": "QuantityType",
    # ... 共 70+ 类型
}

# ── Auto Layout Engine（重新推导 Flint 思路）──────────────────

@dataclass
class LayoutConstraints:
    """布局约束 — 与 Flint ChartAssemblyInput.baseSize 兼容"""
    width: int = 600
    height: int = 400
    padding: dict = field(default_factory=lambda: {
        "left": 60, "right": 20, "top": 40, "bottom": 50
    })

class AutoLayoutEngine:
    """
    自动布局引擎 — 重新推导 Flint 核心算法
    
    Flint 思路：
    1. 根据数据基数 (cardinality) 决定轴的刻度密度
    2. 根据语义类型推导 scale 类型 (linear/band/log/time)
    3. 根据 chart type 决定 mark 类型和布局参数
    4. 根据 canvas constraints 自动调整 spacing/labels/legends
    """
    
    def compute_layout(
        self,
        data: list[dict],
        encodings: dict,
        semantic_types: dict,
        chart_type: str,
        constraints: LayoutConstraints,
    ) -> dict:
        """计算自动布局参数"""
        cardinality = len(data)
        
        # 1. 推导每个编码通道的 scale 类型
        scales = {}
        for channel, encoding in encodings.items():
            field = encoding["field"]
            sem_type = semantic_types.get(field, "Category")
            type_cls = SEMANTIC_TYPE_REGISTRY.get(sem_type, CategoryType)
            scales[channel] = {
                "type": type_cls().infer_scale_type(),
                "sort": type_cls().infer_sort_order(),
            }
        
        # 2. 根据 cardinality 计算轴标签旋转角度
        x_labels_rotate = 0 if cardinality <= 6 else 45 if cardinality <= 12 else 90
        
        # 3. 根据 chart type 计算 grid padding
        grid = self._compute_grid_padding(
            chart_type, encodings, cardinality, constraints
        )
        
        return {
            "scales": scales,
            "x_labels_rotate": x_labels_rotate,
            "grid": grid,
            "cardinality": cardinality,
        }
    
    def _compute_grid_padding(self, chart_type, encodings, cardinality, constraints):
        """计算 grid padding — 重新推导 Flint 算法"""
        # Y 轴标签最大宽度估算
        y_label_width = 60  # 默认
        if cardinality > 100:
            y_label_width = 80
        
        # X 轴标签高度
        x_label_height = 50  # 默认
        
        return {
            "left": y_label_width + 6,
            "right": 20,
            "top": 40,
            "bottom": x_label_height + 11,
        }

# ── Multi-Backend Compiler（底层预留）──────────────────────

class ChartBackend(ABC):
    """图表后端抽象接口 — 预留 Flint Python 后端插槽"""
    
    @abstractmethod
    def compile(self, assembly_input: dict, layout: dict) -> dict:
        """编译 ChartAssemblyInput → 后端原生 spec"""
        ...

class EChartsBackend(ChartBackend):
    """ECharts 后端 — 当前默认后端"""
    def compile(self, assembly_input: dict, layout: dict) -> dict:
        # 使用 pyecharts 生成 ECharts option
        ...

class MatplotlibBackend(ChartBackend):
    """Matplotlib 后端 — 离线场景"""
    def compile(self, assembly_input: dict, layout: dict) -> dict:
        # 使用 matplotlib 生成图表
        ...

class FlintPythonBackend(ChartBackend):
    """
    Flint Python 后端 — 预留插槽
    
    等 flint-py 正式发布后，替换为此后端：
    from flint_chart import assembleECharts
    """
    def compile(self, assembly_input: dict, layout: dict) -> dict:
        # TODO: 等 flint-py 发布后实现
        raise NotImplementedError("Flint Python backend not yet available")

# ── Chart Compiler（与 Flint ChartAssemblyInput 兼容）────────

class ChartCompiler:
    """
    图表编译器 — 与 Flint API 兼容
    
    Flint API:
        assembleECharts({ data, semantic_types, chart_spec })
    
    拾遗 API（完全兼容）:
        compiler.compile({ data, semantic_types, chart_spec }, backend="echarts")
    """
    
    def __init__(self):
        self.layout_engine = AutoLayoutEngine()
        self.backends = {
            "echarts": EChartsBackend(),
            "matplotlib": MatplotlibBackend(),
            "flint": FlintPythonBackend(),  # 预留
        }
    
    def compile(
        self,
        data: list[dict],
        semantic_types: dict | None = None,
        chart_spec: dict | None = None,
        backend: str = "echarts",
    ) -> dict:
        """编译图表 — 与 Flint assembleECharts() 接口兼容"""
        # 1. 自动推导语义类型
        if semantic_types is None:
            semantic_types = self._infer_semantic_types(data)
        
        # 2. 自动布局
        layout = self.layout_engine.compute_layout(
            data=data,
            encodings=chart_spec.get("encodings", {}),
            semantic_types=semantic_types,
            chart_type=chart_spec.get("chartType", "Bar Chart"),
            constraints=LayoutConstraints(
                width=chart_spec.get("baseSize", {}).get("width", 600),
                height=chart_spec.get("baseSize", {}).get("height", 400),
            ),
        )
        
        # 3. 编译为后端原生 spec
        assembly_input = {
            "data": {"values": data},
            "semantic_types": semantic_types,
            "chart_spec": chart_spec,
        }
        return self.backends[backend].compile(assembly_input, layout)
    
    def _infer_semantic_types(self, data: list[dict]) -> dict:
        """自动推导语义类型 — 与 Flint 兼容"""
        # 同 flint_chart.py 中的 _infer_semantic_types
        ...
```

### 2.3 Flint 底层预留文件结构

```text
gleanchwah/
├── engine/
│   └── chart/                     # 🆕 Chart Engine（Flint 思路重新推导）
│       ├── __init__.py
│       ├── abstractions.py        # 语义类型 + 布局引擎 + 后端抽象
│       ├── semantic_types.py      # 70+ 语义类型注册表
│       ├── layout_engine.py       # 自动布局推导引擎
│       ├── backends/
│       │   ├── __init__.py
│       │   ├── echarts_backend.py  # ECharts 后端（pyecharts）
│       │   ├── matplotlib_backend.py # Matplotlib 后端
│       │   └── flint_backend.py    # 🆕 Flint Python 预留插槽
│       └── compiler.py            # ChartCompiler（与 Flint API 兼容）
```

---

## 三、统一生态接口层（Unified Interface Protocol）

### 3.1 设计目标

```text
目标：拾遗作为 Agent 中台，通过统一接口层与各类开源项目互操作

统一接口层 (UIP)：
  ┌─────────────────────────────────────────────────────────┐
  │              Unified Interface Protocol                  │
  │                                                     │
  │  标准适配器接口：                                    │
  │  ┌─────────────────────────────────────────────────┐   │
  │  │  IExtensionAdapter                             │   │
  │  │  ├── connect()          # 建立连接             │   │
  │  │  ├── disconnect()       # 断开连接             │   │
  │  │  ├── execute(action)    # 执行操作             │   │
  │  │  ├── get_capabilities() # 获取能力列表        │   │
  │  │  └── get_schema()      # 获取输入/输出 schema │   │
  │  └─────────────────────────────────────────────────┘   │
  │                                                     │
  │  已实现/计划适配器：                                │
  │  ┌──────────┐ ┌──────────┐ ┌────────────────────┐   │
  │  │ MCP      │ │ GEP      │ │ Omi Capture       │   │
  │  │ Adapter  │ │ Adapter  │ │ Adapter           │   │
  │  │ (Goose)  │ │(Evolver) │ │ (Omi)            │   │
  │  │          │ │          │ │                   │   │
  │  │ Status:  │ │ Status:  │ │ Status:           │   │
  │  │ 📋 计划  │ │ 📋 计划  │ │ 📋 计划           │   │
  │  └──────────┘ └──────────┘ └────────────────────┘   │
  │  ┌──────────┐ ┌──────────┐ ┌────────────────────┐   │
  │  │ Flint    │ │ Sana     │ │ prompts.chat       │   │
  │  │ Adapter  │ │ Adapter  │ │ Adapter           │   │
  │  │ (Chart)  │ │ (Image)   │ │ (Prompt)          │   │
  │  │          │ │          │ │                   │   │
  │  │ Status:  │ │ Status:  │ │ Status:           │   │
  │  │ ✅ 已实现│ │ 📋 计划  │ │ 📋 计划           │   │
  │  └──────────┘ └──────────┘ └────────────────────┘   │
  └─────────────────────────────────────────────────────────┘
```

### 3.2 统一适配器接口定义

```python
# gleanchwah/core/unified_interface.py

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Protocol

@dataclass
class AdapterCapability:
    """适配器能力描述"""
    name: str
    description: str
    input_schema: dict
    output_schema: dict

class IExtensionAdapter(ABC):
    """
    统一扩展适配器接口
    
    所有第三方开源项目集成必须实现此接口。
    与 Goose MCP、Evolver GEP、Omi Capture 等协议兼容。
    """
    
    @abstractmethod
    async def connect(self) -> bool:
        """建立连接"""
        ...
    
    @abstractmethod
    async def disconnect(self) -> None:
        """断开连接"""
        ...
    
    @abstractmethod
    async def execute(self, action: str, params: dict) -> Any:
        """执行操作"""
        ...
    
    @abstractmethod
    def get_capabilities(self) -> list[AdapterCapability]:
        """获取能力列表"""
        ...
    
    @abstractmethod
    def get_schema(self) -> dict:
        """获取输入/输出 schema"""
        ...

class AdapterRegistry:
    """适配器注册中心"""
    
    _adapters: dict[str, IExtensionAdapter] = {}
    
    @classmethod
    def register(cls, name: str, adapter: IExtensionAdapter):
        """注册适配器"""
        cls._adapters[name] = adapter
    
    @classmethod
    def get(cls, name: str) -> IExtensionAdapter | None:
        """获取适配器"""
        return cls._adapters.get(name)
    
    @classmethod
    def list_all(cls) -> list[str]:
        """列出所有已注册适配器"""
        return list(cls._adapters.keys())
```

### 3.3 统一接口文件结构

```text
gleanchwah/
├── core/
│   └── unified_interface/          # 🆕 统一生态接口层
│       ├── __init__.py
│       ├── adapter_base.py         # IExtensionAdapter 抽象接口
│       ├── adapter_registry.py     # AdapterRegistry 注册中心
│       └── adapters/
│           ├── __init__.py
│           ├── mcp_adapter.py       # Goose MCP 适配器
│           ├── gep_adapter.py       # Evolver GEP 适配器
│           ├── omi_adapter.py       # Omi Capture 适配器
│           ├── flint_adapter.py     # Flint Chart 适配器 ✅
│           ├── sana_adapter.py      # Sana Image 适配器
│           └── prompts_adapter.py    # prompts.chat 适配器
```

---

## 四、完整新增/修改文件清单

### Layer lampi 1：数据与记忆层

| 文件 | 操作 | 来源 |
|:------|:-----|:-----|
| `gleanchwah/core/memory.py` | 🔄 增强 | Evolver Gene Memory |
| `gleanchwah/core/capture/__init__.py` | 🆕 新增 | Omi Capture |
| `gleanchwah/core/capture/screen_capture.py` | 🆕 新增 | Omi |
| `gleanchwah/core/capture/audio_capture.py` | 🆕 新增 | Omi |
| `gleanchwah/core/capture/event_capture.py` | 🆕 新增 | Omi |

### Layer 2：核心引擎层

| 文件 | 操作 | 来源 |
|:------|:-----|:-----|
| `gleanchwah/core/agent.py` | 🔄 增强 | Goose Multi-Provider |
| `gleanchwah/core/plugin.py` | 🔄 增强 | Goose MCP Hub |
| `gleanchwah/core/mcp/__init__.py` | 🆕 新增 | Goose MCP |
| `gleanchwah/core/mcp/protocol.py` | 🆕 新增 | Goose MCP |
| `gleanchwah/core/mcp/registry.py` | 🆕 新增 | Goose MCP |
| `gleanchwah/core/mcp/transport.py` | 🆕 新增 | Goose MCP |
| `gleanchwah/core/unified_interface/__init__.py` | 🆕 新增 | 统一接口 |
| `gleanchwah/core/unified_interface/adapter_base.py` | 🆕 新增 | 统一接口 |
| `gleanchwah/core/unified_interface/adapter_registry.py` | 🆕 新增 | 统一接口 |
| `gleanchwah/core/unified_interface/adapters/*` | 🆕 新增 | 各项目适配器 |

### Layer 3：知识管理层

| 文件 | 操作 | 来源 |
|:------|:-----|:-----|
| `gleanchwah/kits/prompt_kits/__init__.py` | 🆕 新增 | prompts.chat |
| `gleanchwah/kits/prompt_kits/prompts_chat_client.py` | 🆕 新增 | prompts.chat |
| `gleanchwah/core/sync/__init__.py` | 🆕 新增 | Omi Sync |
| `gleanchwah/core/sync/agent_state_sync.py` | 🆕 新增 | Omi |
| `gleanchwah/core/sync/crdt_resolver.py` | 🆕 新增 | Omi |

### Layer 4：内容生成层

| 文件 | 操作 | 来源 |
|:------|:-----|:-----|
| `gleanchwah/engine/chart/__init__.py` | 🆕 新增 | Flint 思路推导 |
| `gleanchwah/engine/chart/abstractions.py` | 🆕 新增 | Flint 底层预留 |
| `gleanchwah/engine/chart/semantic_types.py` | 🆕 新增 | Flint 70+ 类型 |
| `gleanchwah/engine/chart/layout_engine.py` | 🆕 新增 | Flint 自动布局 |
| `gleanchwah/engine/chart/compiler.py` | 🆕 新增 | Flint API 兼容 |
| `gleanchwah/engine/chart/backends/echarts_backend.py` | 🆕 新增 | ECharts |
| `gleanchwah/engine/chart/backends/matplotlib_backend.py` | 🆕 新增 | Matplotlib |
| `gleanchwah/engine/chart/backends/flint_backend.py` | 🆕 新增 | Flint Python 预留 |
| `gleanchwah/skills/builtin/sana_gen.py` | 🆕 新增 | Sana Image |

### Layer 5：自进化层

| 文件 | 操作 | 来源 |
|:------|:-----|:-----|
| `gleanchwah/learning/gep/__init__.py` | 🆕 新增 | Evolver GEP |
| `gleanchwah/learning/gep/gene_registry.py` | 🆕 新增 | Evolver |
| `gleanchwah/learning/gep/gene_decomposer.py` | 🆕 新增 | Evolver |
| `gleanchwah/learning/gep/capsule_builder.py` | 🆕 新增 | Evolver |
| `gleanchwah/learning/gep/mutation_engine.py` | 🆕 新增 | Evolver |
| `gleanchwah/learning/gep/selection_engine.py` | 🆕 新增 | Evolver |
| `gleanchwah/learning/gep/fitness_evaluator.py` | 🆕 新增 | Evolver |
| `gleanchwah/learning/gep/evolution_audit.py` | 🆕 新增 | Evolver |
| `gleanchwah/learning/tracker.py` | 🔄 增强 | Gene Memory |
| `gleanchwah/learning/evaluator.py` | 🔄 增强 | Fitness |
| `gleanchwah/learning/reflector.py` | 🔄 增强 | Mutation |
| `gleanchwah/learning/crystallizer.py` | 🔄 增强 | Capsule |

---

## 五、实施优先级

| 阶段 | 层级 | 核心工作 | 预估 | 状态 |
|:------|:-----|:-----|:-----|:-----|
| **Phase 1** | Layer 1-2 | Gene Memory + MCP Hub + 统一接口 | 2 周 | 📋 |
| **Phase 2** | Layer 很多东西 | Prompt Kits + Cross-Device Sync | 2 周 | 📋 |
| **Phase 3** | Layer 4 | Chart Engine 底层预留 + Sana Backend | 2 周 | 📋 |
| **Phase 4** | Layer 5 | GEP 进化引擎 | 丛 4 周 | 📋 |

---

*方案制定：拾遗开发团队 ｜ 日期：2026-07-24*
