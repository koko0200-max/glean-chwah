# Chart Engine 抽象层设计

> **规划版本**: v0.8.0  
> **日期**: 2026-07-28  

## 现状

GleanChwah 当前图表能力分散在三处：

| 位置 | 能力 | 问题 |
|------|------|------|
| `engine/visualization/chart_generator.py` | matplotlib/pyecharts 图表 | 无抽象层，硬编码后端 |
| `skills/builtin/flint_chart.py` | Flint Node.js 桥接 | 仅 Node 可用，无 Python 原生方案 |
| `skills/builtin/chart_gen.py` | 简单图表生成 | 逻辑与 ChartGenerator 重复 |

## 目标架构

```
engine/chart/
├── __init__.py           ← 统一入口
├── abstractions.py       ← ChartBackend 抽象 + SemanticType 基类
├── semantic_types.py     ← 70+ 语义类型注册表 (Quantity/Category/Temporal/Ordinal)
├── layout_engine.py      ← 自动布局推导
├── compiler.py           ← ChartCompiler (与 Flint assembleECharts() 兼容)
└── backends/
    ├── matplotlib.py     ← 现有 chart_generator 重构为后端
    ├── echarts.py        ← pyecharts → HTML
    └── flint.py          ← Flint Node.js 桥接 (预留)
```

## 核心抽象

```python
class ChartBackend(ABC):
    @abstractmethod
    def bar(self, df, x, y, **kwargs) -> ChartResult: ...
    @abstractmethod
    def line(self, df, x, y, **kwargs) -> ChartResult: ...
    @abstractmethod
    def pie(self, df, labels, values, **kwargs) -> ChartResult: ...

class SemanticType(ABC):
    name: str
    @abstractmethod
    def derive(self, series: pd.Series) -> ChartHint: ...

class ChartCompiler:
    def __init__(self, backend: ChartBackend): ...
    def compile(self, spec: ChartSpec) -> ChartResult: ...
```

## 后端策略

| 后端 | 触发条件 | 输出 |
|------|---------|------|
| matplotlib | `pip install gleanchwah` (默认) | PNG base64 |
| echarts | `pip install pyecharts` | HTML iframe |
| flint | `npm install -g flint` (Node required) | ECharts spec JSON |

## 评估预期收益

- **技能 `flint_chart.py`** 改为调用 `engine/chart/` 编译器而非硬编码 Node 桥接
- **新语义类型** 注册后自动适配所有后端
- **降级策略**：flint 不可用时 → echarts → matplotlib

## 风险

| 风险 | 等级 | 对策 |
|------|:----:|------|
| 重构破坏现有图表技能 | 中 | 保留 `chart_generator.py` 作为 matplotlib 后端内部实现 |
| semantic_types 过度设计 | 低 | 先实现 5 个核心类型，其余按需添加 |
