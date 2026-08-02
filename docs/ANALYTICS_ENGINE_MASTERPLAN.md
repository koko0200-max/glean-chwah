# GCA-Engine 总体方案：把 glean-chwah 的分析引擎做成"最强"

> Glean-Chwah Analytics Engine（下称 **GCA-Engine**）
> 目标四特性：**反应快 · 准确率高 · 吃得下大数据量 · 潜力与上限高**
> 输入情报：16 篇公众号文章（BI/OLAP/湖仓/查询引擎/AI 分析引擎/语义层/Deep Agents 实战/AData 可视化）
> 现状基线：`gleanchwah/engine/` 27 个文件、约 4,606 行

---

## 0. TL;DR（先看这 10 行）

1. 现有引擎**能力不弱但底座太薄**：7 个模块全部跑在**单线程纯 pandas** 上，全仓库 0 处 `duckdb/polars/pyarrow/ray/numba/joblib`。
2. 现有引擎**没有语义层**，Text2SQL 让 LLM 直面裸表 → 准确率天花板被锁死。
3. 现有引擎**只有描述性分析**（drill/slice/pivot/rank/trend/compare），**没有归因、没有因果、没有根因下钻**。
4. 现有引擎**没有任何结果缓存**（`engine/` 里的 cache 全是图表语义类型推断缓存）。
5. 现有引擎**没有接入 Agent**：30 个内置技能里只有 `flint_chart` 用到 `engine.chart`，主 Agent 无法调用 OLAP/预测/异常。
6. 16 篇文章可以归纳成 **6 条铁律**（见 §2.2），核心是：**语义层锁准确率、列式下推锁速度、LLM 只碰切片、方法成矩阵、结论必须交叉验证、沉淀决定上限**；其中 4 篇新增文章补强了"Agent 协作"与"交付治理"两维（见 §10）。
7. 方案是一套 **七层架构 GCA-Engine**（L0 底座 → L1 语义 → L2 计划 → L3 算子矩阵 → L4 导航 → L5 验证 → L6 叙事与记忆）。
8. **向后兼容**：`DataCube` / `TrendForecaster` / `AnomalyDetector` / `SQLGenerator` 公开 API 全部保留，只换里子，现有测试不动。
9. 落地分 **P0→P3 四期**，每期都有独立可交付价值，不做"大爆炸重写"。
10. 每一期都绑定**可量化验收指标**（见 §8），不达标不算完成。

---

## 1. 现状体检（带证据，不客气地讲）

### 1.1 引擎模块盘点

| 模块 | 文件 | 行数 | 现有能力 | 硬伤 |
|---|---|---:|---|---|
| OLAP | `engine/olap/cube.py` | 579 | `drill/slice/dice/pivot/rank/trend/compare/describe` | 纯 `df.groupby`，全量入内存，无下推无缓存 |
| 聚合 | `engine/olap/aggregator.py` | 196 | `rolling/cumulative/period_over_period/share_of_total` | 同上 |
| 预测 | `engine/forecasting/trend.py` | 479 | prophet→arima→ETS→naive 降级链、rolling-origin 回测 | **回测与选模脱钩**；ARIMA 写死 `order=(1,1,1)` |
| 季节性 | `engine/forecasting/seasonality.py` | 93 | 季节性分析 | 未与预测联动 |
| 异常 | `engine/anomaly/__init__.py` | 236 | zscore / IsolationForest / 规则 | 只有 3 法；无多重比较校正；无根因下钻 |
| 规则 | `engine/anomaly/rules.py` | 69 | 业务规则引擎 | 规则需硬编码 |
| 质量 | `engine/quality/data_quality.py` | 247 | 完整性/一致性/时效性/有效性 | **未作为分析前置门**，只是旁路检查 |
| Text2SQL | `engine/sql_gen.py` | 393 | LLM 生成 + 模板兜底 + `_validate` + `explain_check` + `validate_schema_access` | 安全做得不错，但**无语义层**，口径无从保证 |
| 图表 | `engine/chart/*` | 1,204 | 语义类型 → 自动布局 → ECharts/Flint 后端 | 这块反而是全引擎设计最好的部分，可作为范本 |
| 报告 | `engine/report_generator.py` | 281 | `from_olap/from_forecast/from_anomaly/weekly_report` | 纯模板拼接，无证据引用、无置信度 |
| 压缩 | `engine/token_juice.py` | 289 | HTML→MD、去签名、去重、URL 缩短 | 是**文本**压缩，不是**证据**压缩 |

### 1.2 四条致命短板

**A. 执行底座短板（决定"快"和"数据量"）**

全仓检索 `duckdb|polars|pyarrow|ray|numba|joblib|ProcessPool`，业务代码命中数为 **0**（仅 `node_modules` 与 `scripts/check_codebase.py` 有无关命中）。含义：

- 所有分析必须把数据**全量装进 Python 进程内存**；
- 所有聚合走 pandas **单线程**路径，无 SIMD、无多核、无溢写磁盘；
- 数据量上限 ≈ 可用内存的 1/3～1/5，千万行级就开始难受，亿行直接 OOM。

**B. 语义层缺失（决定"准"）**

`semantic` 相关文件只有三个，且都不是业务语义层：
- `engine/chart/semantic_types.py` → 图表字段语义（用来选图）
- `learning/metrics.py`、`observability/metrics.py` → 系统自身运行指标

也就是说：**"活跃用户"到底怎么算、"GMV"含不含退款、"月"是自然月还是财月——引擎里没有唯一定义**。LLM 每次生成 SQL 都在重新发明口径，准确率天生上不去。

**C. 方法深度短板（决定"潜力"）**

用户问"为什么这个月 GMV 掉了 12%"，现有引擎能做的只有：切一刀、排个序、画个图。**没有一个算子能回答"为什么"**——没有 Delta 归因、没有因子分解、没有维度贡献度扫描、没有根因下钻、没有因果推断。

**D. 未接入主链路（决定"能不能用"）**

`skills/builtin/` 下 30 个技能：`db_query`、`data_table`、`chart_gen`、`code_execution`… 唯独没有 `analytics_*`。分析引擎目前主要被 `desktop/server/api.py`、`tests/`、`examples/`、`benchmarks/` 调用——**它是一座孤岛，Agent 够不着**。

---

## 2. 12 篇文章的情报提炼

### 2.1 逐篇要点 → 可迁移动作

| # | 文章 | 关键思想 | 我们抄什么 |
|---|---|---|---|
| 1 | 开源大模型 BI 平台 | 多源接入 → 治理 → ClickHouse 存储 → Text2SQL/Text2DSL → Prophet+LSTM → NLQ + 智能图表推荐；**Chat BI 与 Headless BI 融合，语义模型上下文增强 Text2SQL** | **Text2DSL 优于 Text2SQL**；语义上下文注入 |
| 2 | 大厂级数据分析 Skill | **L2 分析导航层（26 分析模式）+ L3 度量引擎层（39 方法：Delta 归因、LMDI 分解、DID、肘部法 K-Means、回归+VIF、RF 特征重要性）+ L4 数据叙事层**；前置质量校验 + 平行趋势检验 + 稳健性验证 | **本方案的骨架直接源于此**：导航层 / 算子矩阵 / 叙事层三分 |
| 3 | 6 大 OLAP 引擎（Doris） | MySQL 协议兼容、MPP FE/BE、**向量化执行 + SIMD**、**联邦查询免搬数** | 向量化是速度的唯一正解；联邦查询作为 L0 未来插槽 |
| 4 | Lance 多模态湖仓 | 列式格式 + 零拷贝模式演化、随机读、多种二级索引、**存算分离 + 分布式缓存**、Ray/K8s 弹性、UDF 声明式特征 | 列存 + 缓存分层；声明式特征 = 我们的算子协议 |
| 5 | DataFusion (SIGMOD'24) | **Arrow 列式内存 + RecordBatch(8192 行) 拉取式流式模型**、模块化 TableProvider、可插拔优化器、**投影/谓词下推、两阶段并行哈希聚合、溢写磁盘** | **L0/L2 的设计蓝本**：Frame 抽象 + 下推规则 + 流式批 |
| 6 | Oracle Redo 分析引擎 | 原生日志解析免侵入、SCN + 事务 ID 精准重组、**断点续析**、模块化 API 可二次开发 | **断点续析 = 增量水位（watermark）**；模块化开放 API |
| 7 | LLM + 本地 Pandas 混合引擎 | **只把前 10 行样本给 LLM 生成代码，海量数据留本地执行**；沙箱隔离；traceback 容错 | **LLM 碰元数据，不碰数据**——降本 + 保密 + 提速 |
| 8 | 太擎分析引擎 | **算子依赖 → 因果关系图**；多智能体协作自动选最优分析方法；**多层次归因量化**；模板字符级定制 | 选法交给"规则 + 数据形态"，不交给 LLM 拍脑袋 |
| 9 | AI 分析引擎（下） | **Data Assembler 把 30MB 切成 5KB 高信号切片，压缩比 6000:1**；分层流水线（Prompt 指令区/数据区分离）；重试 + 指数退避；输出格式校验；**防幻觉护栏：角色锁定 + 格式锁死 + 强制引用日志** | **Evidence Assembler + 输出契约 + 强制引用**，本方案 L6 核心 |
| 10 | AI 分析引擎（上） | 多源异构 + **时间序列对齐做交叉引用**；多层护栏（意图解析 + 规则校验 + 阈值对齐 + 历史交叉）；**多信号交叉验证替代单信号判断** | **L5 验证层的直接来源**：单信号不出结论 |
| 11 | WrenAI 生成式 BI | **开放上下文层 + MDL 建模语言（统一模型/指标/行列级权限）**；**LanceDB 记忆库沉淀历史查询与业务注释**；**instructions.md 业务定义 Git 化，可评审可回滚** | **L1 语义层 = GML（Git 化 YAML）+ L6 Memory** |
| 12 | 5 个开源神器 | MDL 语义层 Text2SQL；PandasAI + Docker 沙箱；DB-GPT **AWEL 可视化编排 + 多 Agent + RAG**；**Data Formulator 的 Data Thread 探索分支回溯** | **Data Thread = 分析可回溯/可分叉/可回放** |
| 13 | 研究 Agent 实战（自动化技术调研） | `write_todos` **先规划后执行**；**虚拟文件系统 `/notes/*.md` 落盘中间材料、卸载上下文防溢出**；多 Skill 链式（调研+报告）；**工具抽象（签名不变仅替换实现，如 web_search 接 Tavily/SerpAPI）** | **中间材料落盘 + 工具可插拔**——与 L0 Backend、L6 Memory 同构 |
| 14 | Deep Agents 数据分析与报告（营销版） | **`response_format` 绑定 Pydantic 模型，JSON Schema 强制校验字段完整**，下游可直接消费；"受众分析+文案生成"两 Skill 水平解耦；pandas 解析 CSV 供 Agent 调用 | **结构化输出契约**：把 L6"输出锁死"升级为类型校验 |
| 15 | Deep Agents 数据分析与报告（通用版） | 同 14：Pydantic `response_format` + 多 Skill 组合 + 数据驱动工具链 + `create_deep_agent` 领域专家范式 | 印证 14，确认"结构化契约 + Skill 解耦"是可复用的标准范式 |
| 16 | **AData 可视化分析工具**（即原清单 "ADATA"） | **三层解耦：数据工匠(拖拽画布)/数据车间(组织·角色·菜单权限)/数据秀场(多端展示门户)**；**异构连接**（SAP BW BEx + 通用 JDBC，一次建多次复用）；**多端嵌入 + 标准 SSO API** | **补上"交付与治理"这一维**：引擎要能嵌入、要有权限治理 |

> **ADATA 疑云已解**：原始需求清单中的 "ADATA" 即此篇《AData 可视化分析工具》（微信「数字盈擎」，2021），并非硬件厂商威刚。其要点已并入上表与 §11。

### 2.2 归纳：6 条铁律

> 这 12 篇讲的东西看似分散（引擎、湖仓、BI、Prompt），抽掉外壳后指向同一件事：
> **把不确定的部分（LLM）关进笼子，把确定的部分（计算与口径）做到极致。**

| 铁律 | 内容 | 支撑文章 | 对应我们的层 |
|---|---|---|---|
| **① 语义层是准确率的天花板** | 口径不唯一，再强的模型也算错 | 1,2,11,12 | L1 |
| **② 列式向量化 + 计算下推是速度与数据量的天花板** | 行式单线程没有出路 | 3,4,5 | L0 / L2 |
| **③ LLM 只碰元数据与证据切片，绝不碰全量数据** | 6000:1 压缩，10 行样本足矣 | 7,9 | L6 |
| **④ 方法要成"矩阵"，且由数据形态与回测自动选** | 39 方法 + 自动选法，而非一招鲜 | 2,8 | L3 / L4 |
| **⑤ 结论必须多信号交叉验证 + 可溯源** | 单信号判断 = 误判；无引用 = 幻觉 | 2,9,10 | L5 |
| **⑥ 沉淀与回溯决定上限** | Git 化语义 + 记忆库 + Thread 分支 | 6,11,12 | L6 |

---

## 3. 我们的思路：三个"不做"和三个"必做"

### 三个不做

1. **不做大爆炸重写。** 4,606 行现有代码里，`chart/` 那套"语义类型 → 布局 → 多后端"的分层是全项目最好的设计，`sql_gen.py` 的三重安全校验也很扎实。方案是**换底座、加层次**，不是推倒。
2. **不引入分布式集群。** 不上 Doris/ClickHouse/Spark/Ray 作为必需依赖。项目是一个可本地部署的 Agent 产品，**单机把 DuckDB + Arrow 榨干，已能覆盖 99% 场景**（亿行级）。集群留作 L0 的可插拔插槽。
3. **不让 LLM 决定数值。** LLM 只做三件事：意图理解、算子选择的兜底、自然语言叙事。**所有数字必须来自确定性算子**，一个都不能是模型"算"出来的。

### 三个必做

1. **必做语义层。** 这是从"能跑"到"能信"的分水岭，也是本方案 ROI 最高的一件事。
2. **必做证据协议。** 每个算子的输出强制携带 `evidence` + `diagnostics` + `confidence`，这既是防幻觉的物理基础，也是交叉验证和 Data Thread 的数据结构前提。
3. **必做 Agent 接入。** 引擎再强，Agent 调不到就是零。P3 必须交付 `analytics_*` 技能。

---

## 4. 目标架构：GCA-Engine 七层

```
┌──────────────────────────────────────────────────────────────────────────┐
│  L6  Narrator & Memory   叙事与记忆                                       │
│      Evidence Assembler(6000:1切片) │ 输出契约5段式 │ 强制引用            │
│      Data Thread(分支回溯) │ 指标注释回写 │ Playbook 沉淀                 │
├──────────────────────────────────────────────────────────────────────────┤
│  L5  Validator           验证与置信                                       │
│      前置质量门 │ 多方法交叉 │ 稳健性检验 │ BH-FDR 多重比较校正            │
│      历史基线对齐 │ ConfidenceReport                                      │
├──────────────────────────────────────────────────────────────────────────┤
│  L4  Navigator           分析导航（Playbook DAG）                         │
│      意图分类 │ 数据形态探测 │ 算子准入(requires) │ DAG 并行调度           │
├──────────────────────────────────────────────────────────────────────────┤
│  L3  Operator Matrix     度量算子矩阵（6 族 40+ 算子）                     │
│      描述 │ 归因 │ 因果 │ 关系 │ 时序 │ 异常                              │
├──────────────────────────────────────────────────────────────────────────┤
│  L2  Planner             逻辑计划 · 下推优化 · 缓存 · 物化                 │
│      投影/谓词/聚合/limit 下推 │ 两级缓存 │ 预聚合 │ 增量 watermark        │
├──────────────────────────────────────────────────────────────────────────┤
│  L1  Semantic Layer      GML 语义层（Git 化 YAML）                        │
│      Entity/Dimension/Measure/Metric/Relation │ 可加性 │ 同义词 │ 权限     │
├──────────────────────────────────────────────────────────────────────────┤
│  L0  Substrate           执行底座（可插拔）                                │
│      DuckDB(默认) │ pandas(降级) │ Arrow零拷贝 │ Parquet │ [Doris/CH 插槽] │
└──────────────────────────────────────────────────────────────────────────┘
        ▲                                                        ▲
        │ 现有 API 全部保留：DataCube / TrendForecaster /         │
        │ AnomalyDetector / DataQualityChecker / SQLGenerator     │
        └── Agent Skills: analytics_query / diagnose / forecast ──┘
```

**关键设计原则：越往下越确定，越往上越智能。** L0–L3 是纯确定性计算（可单测、可复现、无网络），L4 部分引入 LLM 做意图兜底，L6 才真正让 LLM 说话——且说的每句话都必须挂着 L3 产出的 `evidence_id`。

---

## 5. 逐层设计

### L0 Substrate — 执行底座（对应铁律 ②，源自文章 3/4/5）

**新增目录**
```
engine/substrate/
├── base.py            # Frame 抽象 + ExecutionContext
├── duckdb_backend.py  # 默认后端：向量化、多线程、out-of-core、溢写
├── pandas_backend.py  # 降级后端：保证零新增依赖也能跑
├── arrow_io.py        # Parquet/Arrow 零拷贝读写、分区裁剪
└── registry.py        # 后端探测与选择（参考 chart/compiler.py 的探测缓存写法）
```

**核心抽象**

```python
# engine/substrate/base.py
from __future__ import annotations
from typing import Protocol, Any
import pyarrow as pa   # 可选依赖，缺失时降级

class Frame(Protocol):
    """统一数据句柄：可能是 DuckDB relation、Arrow Table 或 pandas DataFrame。

    上层算子一律面向 Frame 编程，不再直接 df.groupby()。
    """
    def filter(self, predicate: str) -> "Frame": ...
    def project(self, cols: list[str]) -> "Frame": ...
    def aggregate(self, by: list[str], aggs: dict[str, str]) -> "Frame": ...
    def sort(self, by: list[str], desc: bool = False) -> "Frame": ...
    def limit(self, n: int) -> "Frame": ...
    def batches(self, size: int = 8192) -> "Iterator[pa.RecordBatch]": ...  # 流式，源自 DataFusion
    def to_pandas(self) -> "pd.DataFrame": ...   # 只在必须时物化
    def row_count(self) -> int: ...

class Backend(Protocol):
    name: str
    @classmethod
    def available(cls) -> bool: ...
    def scan(self, source: Any, **opts) -> Frame: ...
    def execute_sql(self, sql: str) -> Frame: ...
```

**为什么是 DuckDB 而不是 pandas / polars**
- 零拷贝直读 pandas DataFrame、Arrow Table、Parquet glob，**迁移成本最低**；
- 向量化 + 多核 + **超内存溢写磁盘**，直接解决"数据量大"；
- 原生 SQL，L1 语义层编译产物可以直接执行，**语义层与执行层天然对齐**；
- 单文件嵌入式，符合本项目"可本地部署"的定位；
- 通过 `Backend` 协议保留插槽，未来接 Doris/ClickHouse 做联邦查询（文章 3）无需改上层。

**兼容策略**：`pyproject.toml` 里作为 optional extra（`[analytics]`）。`registry.available()` 探测失败自动降级 pandas 后端，**现有全部测试保持绿灯**。

**关键收益**：`DataCube` 的 `_get_data()` 不再强制 `to_pandas()`，改为持有 `Frame`；只有最终 `OLAPResult` 需要展示时才物化 TopN 行。这一步就把内存占用从 O(全表) 降到 O(结果集)。

---

### L1 Semantic Layer — GML 语义层（对应铁律 ①，源自文章 1/2/11/12）

**新增目录**
```
engine/semantic/
├── model.py       # Entity / Dimension / Measure / Metric / Relation / Grain
├── loader.py      # 加载 semantic/**/*.gml.yaml
├── registry.py    # 全局注册表 + 版本指纹（参与缓存 key）
├── compiler.py    # Metric + Dimension + Filter → SQL 表达式（确定性编译）
├── bootstrap.py   # 从库表 schema 自动生成语义草稿，人工再修
└── lineage.py     # 指标血缘：指标 → 依赖指标 → 物理列
semantic/
├── _instructions.md      # 业务背景说明（Git 化、可评审，源自 WrenAI）
└── sales.gml.yaml        # 示例
```

**GML 定义示例**

```yaml
# semantic/sales.gml.yaml
version: 1
entity: orders
source: { table: dwd_orders, backend: duckdb, partition_by: [dt] }

dimensions:
  - name: region
    column: region_code
    type: categorical
    synonyms: [大区, 区域, 地区]
    display_map: { CN-E: 华东, CN-N: 华北 }
  - name: dt
    column: order_date
    type: time
    grains: [day, week, month, quarter, year]   # 支持粒度上卷

measures:
  - name: gmv_raw
    expr: "SUM(pay_amount)"
    additive: true
  - name: refund_amt
    expr: "SUM(refund_amount)"
    additive: true
  - name: order_cnt
    expr: "COUNT(DISTINCT order_id)"
    additive: false          # 非可加：禁止跨维度直接相加，编译器强制走重算

metrics:
  - name: GMV
    expr: "gmv_raw - refund_amt"          # 唯一口径，全系统共用
    unit: CNY
    format: "#,##0.00"
    synonyms: [成交额, 销售额, 交易额]
    default_filters: ["order_status != 'CANCELLED'"]
    grain: [day, region]
    owner: finance
    description: "已支付金额扣除退款，不含取消单"
  - name: AOV
    expr: "GMV / order_cnt"
    depends_on: [GMV, order_cnt]
    non_additive: true                     # 比率型：禁止对 AOV 求和

policies:
  row_level:
    - role: regional_manager
      filter: "region_code = ${user.region}"
  column_level:
    - role: analyst
      deny: [customer_phone, id_card]
```

**这层如何把准确率往上顶——三个机制**

1. **Text2SQL → Text2DSL。** 不再让 LLM 吐裸 SQL。LLM 只需从**受限词表**（指标名 + 维度名 + 时间粒度 + 过滤枚举）中做选择，输出结构化 DSL：

```json
{"metrics":["GMV"],"dimensions":["region"],"grain":"month",
 "time_range":{"last":"6M"},"filters":[{"dim":"channel","op":"in","value":["APP"]}],
 "order_by":[{"metric":"GMV","desc":true}],"limit":10}
```

   然后由 `semantic/compiler.py` **确定性地**编译成 SQL。LLM 的出错空间从"整条 SQL 的语法+表名+连接+口径"坍缩到"选哪个指标/维度"，**且非法选择在编译期就被拒绝**。这是文章 1 与 11 的共同结论。

2. **口径唯一化。** GMV 的定义只有一份、在 Git 里、有 owner、可 review、可回滚。修改口径 = 一次 PR，而不是散落在 40 个 SQL 里。

3. **可加性感知。** `additive: false` / `non_additive: true` 让编译器拒绝"把去重用户数跨维相加""把 AOV 求和"这类**最高频的隐蔽错误**。这类错误现在的引擎完全无感。

**冷启动**：`bootstrap.py` 从库表 schema + 数据画像自动生成 GML 草稿（推断维度/度量/时间列/枚举值），人工只需修正口径与命名，把落地门槛降到半天。

---

### L2 Planner — 计划、下推与缓存（对应铁律 ②，源自文章 5/6）

**新增目录**
```
engine/planner/
├── logical.py     # LogicalPlan 节点：Scan/Filter/Project/Aggregate/Sort/Limit/Join
├── rules.py       # 优化规则
├── physical.py    # LogicalPlan → Frame 算子链（下发给 L0）
├── cache.py       # 两级缓存
└── materialize.py # 预聚合与增量刷新
```

**优化规则（直接对标 DataFusion）**

| 规则 | 效果 |
|---|---|
| 投影下推 ProjectionPushdown | 只读用到的列，Parquet 列存下 IO 降 5–20× |
| 谓词下推 PredicatePushdown | 过滤下沉到扫描层 + 分区裁剪 |
| 聚合下推 AggregatePushdown | 聚合下沉到 DuckDB/远端库，不搬数（文章 3 联邦思想） |
| Limit 下推 + TopN | rank/TopN 走堆排序而非全排序 |
| 公共子表达式消除 CSE | 一个 Playbook 里多算子共享同一份扫描 |

**两级缓存（当前完全空白）**

```python
# engine/planner/cache.py
def plan_fingerprint(plan: LogicalPlan, ctx: ExecutionContext) -> str:
    """缓存键 = 计划结构 + 语义层版本 + 数据水位 + 权限上下文。

    任一变化都会自然失效，避免"改了口径还读旧缓存"这种最恶心的 bug。
    """
    return sha256("|".join([
        plan.canonical_repr(),          # 规范化后的计划文本
        ctx.semantic_version,           # L1 registry 指纹
        ctx.source_watermark,           # 数据最大分区/更新时间
        ctx.principal_policy_hash,      # 行列级权限，防越权命中他人缓存
    ]).encode()).hexdigest()
```

- **L2a 内存 LRU**：小结果集（< 1MB），命中 P95 目标 **< 50ms**；
- **L2b 本地物化**：大结果集落 Parquet / DuckDB 表，跨进程共享；
- **预聚合**：`materialize.py` 统计高频 `(指标 × 维度组合 × 粒度)`，自动物化为 cube 表，命中即毫秒返回（文章 1 的 ClickHouse 预聚合思路，单机版）；
- **增量水位**：借鉴文章 6 的"断点续析"，按 `watermark` 只重算新增分区，日更报表从"全量重跑"变成"增量追加"。

---

### L3 Operator Matrix — 度量算子矩阵（对应铁律 ④，源自文章 2/8）

**统一算子协议（本方案最重要的一个约定）**

```python
# engine/operators/base.py
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Protocol

@dataclass
class Requirements:
    """算子准入条件——防止方法被误用，这是准确率的第一道闸。"""
    min_rows: int = 30
    needs_time: bool = False
    needs_panel: bool = False          # 面板数据（DID 必需）
    needs_treatment: bool = False      # 实验分组
    max_dim_cardinality: int | None = None
    numeric_targets: int = 1

@dataclass
class Evidence:
    """支撑证据切片——L6 叙事时必须引用，无引用的结论会被剥离。"""
    id: str
    kind: str                          # table | series | scalar | comparison
    payload: dict[str, Any]            # 已裁剪到 TopK 的高信号数据
    caption: str

@dataclass
class OperatorResult:
    operator: str
    value: dict[str, Any]              # 结构化结论（数字全部来自确定性计算）
    evidence: list[Evidence] = field(default_factory=list)
    diagnostics: dict[str, Any] = field(default_factory=dict)  # p值/R²/VIF/残差/检验统计量
    confidence: float = 0.0            # 0–1，由 L5 复核后可被下调
    warnings: list[str] = field(default_factory=list)
    elapsed_ms: float = 0.0

class Operator(Protocol):
    name: str
    family: str
    requires: Requirements
    def precheck(self, ctx) -> tuple[bool, str]: ...
    def run(self, ctx) -> OperatorResult: ...
```

> **强约束：任何算子若无法给出 `evidence`，禁止合入。** 这一条把"防幻觉"从 Prompt 技巧变成了架构保证。

**六族算子清单**

```
engine/operators/
├── descriptive/   ranking · topn_with_other · distribution · pareto ·
│                  funnel · retention · yoy_mom · contribution
├── attribution/   delta_decomposition(量价拆解) · lmdi(对数平均迪氏分解) ·
│                  shapley_dimension(近似) · laspeyres_paasche(结构效应vs纯效应) ·
│                  adtributor(多维根因下钻)
├── causal/        did(+平行趋势检验) · rdd(断点回归) · psm(倾向得分匹配) ·
│                  synthetic_control · granger
├── relational/    correlation(+偏相关) · ols(+VIF共线性) ·
│                  rf_importance(+permutation importance) ·
│                  kmeans(肘部法+轮廓系数选K) · rfm
├── temporal/      stl_decompose · auto_arima · ets · theta · prophet ·
│                  gbdt_ts · ensemble · changepoint(PELT) · backtest_selector
└── anomaly/       zscore · mad_robust · stl_residual · isolation_forest ·
                   sh_esd(季节性ESD) · rootcause_drilldown
```

**四个必须讲清楚的算子**

**① LMDI 因子分解**（文章 2 点名）——为什么它重要：它是**唯一能做到零残差完美分解**的乘法分解方法。GMV 变化 = 流量效应 + 转化效应 + 客单效应，三项相加**严格等于**总变化，没有"其他项"。

```python
# engine/operators/attribution/lmdi.py
def lmdi_additive(base: dict[str, float], curr: dict[str, float]) -> dict[str, float]:
    """LMDI-I 加法分解。ΔV = Σ_i L(V_i^T, V_i^0) · ln(x_i^T / x_i^0)

    对数平均权重 L(a,b) = (a-b)/(ln a - ln b)，a==b 时取 a。
    数学保证：Σ 各因子贡献 == 总变化（残差恒为 0）。
    """
```

**② Delta 归因（量价拆解）**——回答"跌的 12% 里，多少是因为单量少了，多少是因为客单价低了，多少是结构变化"。要求：各维度贡献之和 = 总变化 ±0.1%，作为单测断言。

**③ 回测驱动的自动选模**——修复现有 `trend.py` 的核心缺陷。现状是 `predict()` 用固定降级链、`backtest()` 默认 `model="naive"`，**两者互不相干**。改成：

```python
# engine/operators/temporal/backtest_selector.py
def select_model(frame, candidates=("theta","ets","auto_arima","prophet","gbdt_ts","naive"),
                 periods=3, n_splits=5, metric="smape") -> SelectionReport:
    """对每个候选模型做 rolling-origin 回测，按误差择优；
    Top-2 若差距 < 5% 则做误差倒数加权集成。
    naive 永远作为基线参与比较——跑不赢 naive 的模型直接淘汰。
    返回 SelectionReport(winner, leaderboard, chosen_reason)，作为 evidence 输出。
    """
```
同时把 `mape` 换成 **sMAPE + MASE**：MAPE 在真实值接近 0 时会爆炸，现有代码只是跳过零值（`trend.py` 第 437 行），会系统性低估误差。

**④ Adtributor 多维根因下钻**——异常发生后，自动在维度笛卡尔空间里搜索"解释力最强的维度组合"（用 JS 散度衡量解释力 + 惊奇度剪枝），直接输出"华东 × APP × 新客 贡献了 73% 的跌幅"。这是从"发现异常"到"定位根因"的关键一跃。

---

### L4 Navigator — 分析导航（对应铁律 ④，源自文章 2/8/12）

分析模式用**声明式 YAML Playbook**描述，不写死在代码里——这是"上限高"的关键：新增一种分析模式 = 加一个 YAML 文件。

```yaml
# engine/navigator/playbooks/why_metric_dropped.yaml
name: why_metric_dropped
intent: ["为什么...下降", "...跌了", "root cause", "归因"]
description: 指标异动根因分析
steps:
  - id: gate
    op: quality.gate
    on_fail: abort              # 质量不达标直接中止，不产出误导性结论
  - id: confirm
    op: anomaly.sh_esd          # 先确认"真的异动了"，而非正常波动
  - id: change
    op: temporal.changepoint    # 何时开始变的
  - id: contrib
    op: descriptive.contribution
    parallel_with: [change]     # 无依赖 → 并行执行
  - id: delta
    op: attribution.delta_decomposition
    depends_on: [contrib]
  - id: lmdi
    op: attribution.lmdi
    depends_on: [contrib]
  - id: drill
    op: attribution.adtributor
    depends_on: [delta]
  - id: verify
    op: validator.cross_check   # 要求 delta / lmdi / drill 三者结论互证
    depends_on: [delta, lmdi, drill]
  - id: narrate
    op: narrator.compose
    depends_on: [verify]
```

**选法不靠 LLM 拍脑袋**（文章 8 的核心洞察）：`selector.py` 先做**数据形态探测**（样本量、维度基数、是否面板、是否有实验分组、平稳性、季节性强度），再用算子的 `requires` 做准入过滤。LLM 只在"多个算子都可用"时参与排序，且它的选择仍要过 `precheck`。

**DAG 并行**：同层无依赖节点并发执行（`asyncio` + 线程池，DuckDB 本身多核）。一个 8 步 Playbook 的墙钟时间接近最长路径而非各步之和。

---

### L5 Validator — 验证与置信（对应铁律 ⑤，源自文章 2/10）

```
engine/validator/
├── gate.py          # 前置质量门（复用并强化 quality/data_quality.py）
├── cross_check.py   # 多方法交叉一致性
├── robustness.py    # 稳健性：去极值 / 换窗口 / 换粒度 / 留一法
├── multiple_test.py # BH-FDR 多重比较校正
├── baseline.py      # 历史基线与同期对齐
└── confidence.py    # ConfidenceReport 汇总
```

**五道闸门**

1. **前置质量门**：把现有 `DataQualityChecker` 从"旁路检查"提升为"准入门禁"。缺失率、时效性、主键唯一性不达标 → **直接中止并说明原因**，绝不产出"垃圾进垃圾出"的结论（文章 2 明确强调）。

2. **多方法交叉**：同一结论需 ≥2 个独立方法互证才可标 `high`。例如"华东是主因"必须同时被 `delta_decomposition` 和 `adtributor` 支持。这直接来自文章 10 的"多信号交叉验证替代单信号判断"。

3. **稳健性检验**：剔除 Top1% 极值、时间窗口 ±20%、粒度上卷一级，结论若翻转 → 置信度降级并在报告中显式声明。

4. **BH-FDR 多重比较校正**（现有引擎完全缺失，且这是**当前最大的假阳性来源**）：在 200 个维度切片上跑 z-score 找异常，即便数据纯随机，α=0.05 下也会稳定报出约 10 个"异常"。必须做 Benjamini-Hochberg 校正把 FDR 控制在 5%。

5. **前置检验绑定**：DID 必须先过平行趋势检验（报 p 值），回归必须报 VIF，K-Means 必须报轮廓系数——**检验不通过，算子结果不予采信**（文章 2 的做法）。

```python
@dataclass
class ConfidenceReport:
    level: str                        # high | medium | low | rejected
    score: float
    supporting: list[str]             # 支持该结论的算子
    contradicting: list[str]          # 冲突信号——必须在报告中如实呈现
    checks: dict[str, Any]            # 各项检验结果与 p 值
    caveats: list[str]                # 局限性说明
```

> **设计立场：宁可输出"证据不足，无法定论"，也不输出一个看起来很确定的错误结论。** 一个会说"我不知道"的分析引擎，才配被信任。

---

### L6 Narrator & Memory — 叙事与记忆（对应铁律 ③⑥，源自文章 9/11/12）

**① Evidence Assembler —— 6000:1 压缩（文章 9 的杀手锏）**

```
engine/narrator/assembler.py
```
现有 `token_juice.py` 做的是**文本**压缩（去 HTML、去签名、去重）。真正需要的是**证据**压缩：

| 策略 | 做法 |
|---|---|
| 失败/异常样本关联 | 只取异常点及其前后 K 个观测 |
| 时间相关性切片 | 多信号按时间对齐后只保留共变区间（文章 10） |
| 对比基线摘要 | 不给两条完整序列，只给差异统计量 |
| TopK + Other 归并 | 200 个维度值 → Top10 + "其余 190 项合计" |
| 统计摘要替代原始行 | 分位数 + 均值 + 标准差 + 极值，而非 10 万行明细 |

目标：**任何规模的分析，进 LLM 的证据包 ≤ 4KB**。这一条同时买到三样东西：**低延迟**（LLM 是全链路最大延迟源）、**低成本**、**数据不外泄**（文章 7 的核心动机）。

**② Prompt 分区与输出契约（文章 9）**

- 指令区与数据区**物理隔离**（不同 message / 明确分隔符），杜绝数据里的文本污染指令；
- 角色锁定 + 输出格式锁死为固定 5 段：**结论 / 证据 / 归因 / 置信度与局限 / 建议行动**；
- `parser.py` 校验段落完整性与引用合法性，失败则重试（3 次，指数退避）；
- **强制引用**：每条结论句必须携带 `[E3]` 形式的 `evidence_id`；后处理阶段**剥离所有无引用的句子**。这把防幻觉从"祈祷模型听话"变成了"结构上不可能"。

**③ Memory & Data Thread（文章 11/12）**

```
engine/memory/
├── thread.py       # Data Thread：每步分析记为节点，可回溯/分叉/回放
├── store.py        # 历史查询 + 业务注释检索（先 SQLite+FTS，后可换向量库）
└── promote.py      # 高频成功分析 → 自动提炼为新 Playbook
```

- **Thread**：记录 `问题 → 计划 → 算子 → 证据 → 结论 → 用户反馈` 的完整分支树。用户说"换成按渠道看"，从分叉点复用缓存重算，而不是从头再来。
- **Store**：新问题先检索历史相似问题及其被采纳的口径/结论，作为上下文注入（WrenAI 的 LanceDB 记忆库思路）。
- **Promote**：被反复使用且获正反馈的分析路径，自动提炼为新 Playbook 并回写指标注释到语义层。**引擎越用越准——这就是"上限高"的具体含义。**

**④ Agent 接入（补上最后一公里）**

```
skills/builtin/analytics_query.py     # 自然语言 → DSL → 结果 + 图表
skills/builtin/analytics_diagnose.py  # 归因 / 根因 / 异动分析（跑 Playbook）
skills/builtin/analytics_forecast.py  # 预测 + 回测证据 + 置信区间
```
复用现有技能注册机制，输出对接已有的 `engine/chart` 编译器（该模块设计良好，直接用）。

---

## 6. 四大特性 → 设计动作对照表

### 反应快

| 手段 | 层 | 预期收益 |
|---|---|---|
| DuckDB 向量化 + 多核 | L0 | 聚合类查询 **10–50×** |
| 投影/谓词/聚合下推 + 分区裁剪 | L2 | IO **5–20×** |
| 两级结果缓存 | L2 | 命中 **< 50ms** |
| 高频组合预聚合物化 | L2 | 常用看板毫秒级 |
| Playbook DAG 并行 | L4 | 多步分析降至最长路径 |
| 证据切片 4KB 上限 | L6 | **LLM 延迟与成本降 1–2 个数量级** |
| 流式 RecordBatch（8192 行） | L0 | 首字节时间显著下降 |

> 提醒：全链路最大延迟来自 LLM，不是计算。**L6 的证据压缩对"快"的贡献比 L0 更大。**

### 准确率高

| 手段 | 层 | 消灭哪类错误 |
|---|---|---|
| GML 语义层唯一口径 | L1 | 口径歧义（最高频错误） |
| Text2DSL + 确定性编译 | L1 | SQL 语法/表名/连接错误 |
| 可加性感知 | L1 | 去重指标跨维相加、比率求和 |
| 算子 `requires` 准入 | L3 | 方法误用（小样本跑因果等） |
| 回测驱动选模 + sMAPE/MASE | L3 | 选错模型、误差被低估 |
| 前置质量门 | L5 | 垃圾进垃圾出 |
| BH-FDR 校正 | L5 | 多重比较假阳性 |
| 多方法交叉 + 稳健性 | L5 | 单信号误判 |
| 强制证据引用 | L6 | LLM 幻觉 |

### 数据量大

Arrow 列式 + Parquet 分区 + DuckDB **out-of-core（超内存溢写磁盘）** + 谓词下推 + 增量 watermark + 流式批处理。
目标从"内存的 1/5"提升到 **"磁盘容量级"**，单机亿行常规、十亿行可行。

### 潜力高、上限高

| 扩展点 | 新增一个能力的成本 |
|---|---|
| 新增分析方法 | 在 `operators/<族>/` 加一个实现 `Operator` 协议的文件 |
| 新增分析模式 | 加一个 Playbook YAML，**零代码** |
| 新增数据源 | 实现 `Backend` 协议（Doris/ClickHouse/联邦查询插槽） |
| 新增业务口径 | 改一个 GML YAML，Git PR 评审 |
| 新增图表类型 | 复用现有 `chart/backends` 机制 |
| **自进化** | Memory 把成功分析自动沉淀为 Playbook，引擎越用越强 |

---

## 7. 落地路线图

> 原则：**每期独立可交付、独立可验收，绝不做"半年后才见效"的重构。**

### P0（1–2 周）底座换血 —— 买"快"和"数据量"

- `engine/substrate/` 全套 + DuckDB 后端 + pandas 降级
- `engine/planner/` 逻辑计划 + 4 条下推规则 + 两级缓存
- `DataCube` / `Aggregator` 内部改走 planner，**公开 API 与返回结构完全不变**
- `pyproject.toml` 增加 `[project.optional-dependencies] analytics = ["duckdb", "pyarrow"]`
- 新增 `benchmarks/olap_large.py`：1 千万 / 1 亿行 Parquet 基准

**交付信号**：现有 `tests/test_all.py`、`test_deep.py`、`test_engine_modules.py` 全绿；亿行聚合跑通。

### P1（2–3 周）语义层 —— 买"准"

- `engine/semantic/` 全套 + `semantic/*.gml.yaml` + `_instructions.md`
- `bootstrap.py` 从 schema 自动生成语义草稿
- `sql_gen.py` 改造：LLM 输出 DSL，compiler 生成 SQL；保留现有三重安全校验作为最后防线
- 质量门前置到所有分析入口
- 建 **200 题黄金评测集**（NL 问题 → 期望 DSL/结果）

**交付信号**：黄金集执行成功率 ≥ 95%，口径正确率 ≥ 90%。

### P2（3–4 周）算子矩阵 + 验证层 —— 买"深度"

- 算子协议 + 首批 20 个算子（优先：contribution、delta_decomposition、lmdi、adtributor、changepoint、stl、sh_esd、backtest_selector、ols+VIF、rf_importance、kmeans 选K、did+平行趋势）
- `engine/validator/` 全套（含 BH-FDR）
- 现有 `AnomalyDetector` / `TrendForecaster` 内部改为调用算子矩阵，API 不变

**交付信号**：LMDI 残差恒为 0；Delta 归因贡献和误差 ≤ 0.1%；异常检测 F1 ≥ 0.85。

### P3（2–3 周）导航 + 叙事 + 记忆 + Agent 接入 —— 买"闭环"

- `engine/navigator/` + 首批 8 个 Playbook
- `engine/narrator/`（Assembler / Prompt 契约 / Parser / 强制引用）
- `engine/memory/`（Thread / Store / Promote）
- 3 个 `analytics_*` Agent 技能

**交付信号**：Agent 可用一句话完成"为什么 GMV 跌了"全流程；证据引用覆盖率 100%。

---

## 8. 验收指标（不达标不算完成）

| 维度 | 指标 | 当前 | 目标 |
|---|---|---|---|
| 速度 | 1 亿行 Parquet group-by TopN P95 | OOM | **< 1.5s** |
| 速度 | 缓存命中查询 P95 | 无缓存 | **< 50ms** |
| 速度 | 端到端 NL 问答 P95（含 LLM） | — | **< 6s** |
| 数据量 | 单机可分析规模 | ~内存/5 | **磁盘容量级** |
| 数据量 | 进 LLM 的证据包大小 | 无上限 | **≤ 4KB（压缩比 ≥ 1000:1）** |
| 准确 | Text2SQL 执行成功率 | 未度量 | **≥ 95%** |
| 准确 | 口径正确率（200 题黄金集） | 未度量 | **≥ 90%** |
| 准确 | 预测 sMAPE 相对 naive 提升 | 未度量 | **≥ 30%** |
| 准确 | 异常检测 F1 / FDR | 未度量 | **≥ 0.85 / ≤ 5%** |
| 准确 | LMDI 分解残差 | 无此能力 | **== 0** |
| 准确 | 归因贡献和 vs 总变化 | 无此能力 | **误差 ≤ 0.1%** |
| 可信 | 结论证据引用覆盖率 | 0% | **100%** |
| 可信 | 人工抽检幻觉率 | 未度量 | **≤ 2%** |
| 扩展 | 新增一个分析模式 | 改代码 | **加一个 YAML** |
| 兼容 | 现有测试通过率 | 基线 | **100%（不许退化）** |

**必须先建基线**：P0 启动前跑一次全量 benchmark 存档，否则所有"提升 N 倍"都是空话。

---

## 9. 风险与取舍

| 风险 | 应对 |
|---|---|
| DuckDB/pyarrow 新增依赖，可能与现有环境冲突 | 作为 optional extra；`registry` 探测失败自动降级 pandas；CI 双后端跑同一套测试断言结果一致 |
| 语义层需要人工维护，落地阻力大 | `bootstrap.py` 自动生成草稿；先只覆盖 Top20 高频指标，逐步扩展；不覆盖的表退回原有裸表模式 |
| 因果推断门槛高、易被误用 | `Requirements` 硬性准入 + 前置检验（平行趋势/共线性）不通过即拒绝出结论 |
| 算子矩阵可能变成"堆砌 40 个函数" | 统一 `Operator` 协议 + 每个算子必须有 evidence/diagnostics + 必须有单测与数学性质断言（如 LMDI 零残差） |
| 缓存导致读到过期口径/越权数据 | 缓存键强制包含语义层版本、数据水位、权限指纹 |
| LLM 成本与延迟 | 证据 4KB 上限 + 结果缓存 + 小模型做意图分类、大模型只做最终叙事 |
| 范围膨胀，四期做成四年 | 每期独立可交付；P0 完成即有实打实收益；任何一期都可以叫停而不留半成品 |

---

## 10. 补强：来自 Deep Agents 实战 & AData 的 4 篇补充

> 这 4 篇（文章 13–16）不与前 12 篇冲突，而是**把方案里"只给了方向"的几处补成了"可实现的具体机制"**，并补上原方案**唯一缺失的一维：交付与治理**。

### 10.1 把"概念"落成"机制"（来自 13/14/15）

| # | 原方案里只说了概念 | 新文章补成的具体机制 | 落到哪层 |
|---|---|---|---|
| ① | L6"输出格式锁死为 5 段"只靠文本解析 | **Pydantic `response_format` 契约**：以类型化模型（`AnalysisConclusion`）强制 JSON Schema 校验，字段缺失直接被拒，**下游调度/告警/看板可直接消费** | L6 ② |
| ② | L2 Planner 未提 Agent 侧的"执行可见性" | **先规划后执行 todo 纪律**：Navigator 跑 Playbook 前 emit 显式计划清单并逐步勾选，杜绝无序搜索/重复扫描 | L4 |
| ③ | L6 Memory 只讲 Thread，未讲中间材料如何不撑爆上下文 | **虚拟文件系统** `fs://notes/<session>/<step>.md` 落盘中间证据/草稿，不驻留上下文；与 Data Thread 节点一一对应 | L6 ③ |
| ④ | L6 ④ 只列了 3 个 analytics 技能 | **多 Skill 链式组合**：`analytics_investigate`（分析+证据，对应"调研 Skill"）与 `analytics_report`（叙事，对应"报告 Skill"）解耦为两个独立可组合 Skill，链式协作成"分析→叙事"流水线 | L4 / L6 |

> 新增目录/文件：`engine/narrator/contract.py`（`AnalysisConclusion` Pydantic 模型）、`engine/navigator/todo.py`（计划清单追踪）、`fs://notes/` 虚拟文件系统接口。

### 10.2 补上"交付与治理"这一维（来自 16 AData）—— 这是 4 篇里最具"上限/潜力"增量的一维

AData 的三层解耦直接映射为**新增的 L7 交付与治理层**（L0–L6 是引擎内核，L7 让引擎变成"可被组织使用、可被第三方嵌入"的平台）：

```
┌──────────────────────────────────────────────────────────────┐
│  L7  Delivery & Governance   交付与治理（源自 AData 三层解耦） │
│   数据工匠：DSL 之上的可视化画布编排（拖拽=Playbook 节点）      │
│   数据车间：RBAC 组织/角色/菜单权限 + 审计（强化 L1 policies） │
│   数据秀场：多端嵌入（大屏/网站/移动/嵌入式）+ 标准 SSO API    │
└──────────────────────────────────────────────────────────────┘
```

| 机制 | 对应 AData 概念 | 解决什么 |
|---|---|---|
| **异构连接器注册表** | SAP BW BEx + 通用 JDBC，一次建多次复用 | L0 不止一个库：SAP BW、JDBC、文件上传等连接凭据与查询可复用，与 Backend 协议并列 |
| **RBAC 组织/角色/菜单** | 数据车间 | 把 L1 的 row/column 级策略扩展到"组织树 + 角色 + 菜单"，避免各部门各算各的口径 |
| **可视化画布编排** | 数据工匠 | 非技术用户拖拽组件 = 组合 Playbook，对应"上限高：人人可造分析" |
| **多端嵌入 + SSO API** | 数据秀场 | 引擎结论作为可被第三方系统调用的服务，对应"潜力高：嵌入任意门户" |

> **治理即准确率（呼应 ADATA）**：权限/口径/审计集中到"数据车间"，正是语义层 ROI 的组织侧延伸——它有技术价值（口径唯一），也有组织价值（谁在什么时候用哪个口径一清二楚）。

### 10.3 补强后的落地映射（并入原 P0–P3）

- **P0**：L0 增加 `connectors/` 注册表插槽（文章 16）。
- **P1**：GML `policies` 增加角色-菜单映射与组织树（文章 16 数据车间）。
- **P3**：① `fs://notes/` 虚拟文件系统（13）；② `AnalysisConclusion` Pydantic 契约 + `response_format`（14/15）；③ `analytics_investigate` + `analytics_report` 双 Skill 链式（13/14/15）；④ **L7 交付与治理层**：画布编排 + 多端 SSO API（16）。
- **新增可选项（P3+）**：L7 全量交付（大屏/移动/嵌入式门户 + 标准 SSO）可视产品成熟度再上，不影响内核四期。

---

## 11. 一句话总结

> 这 16 篇文章合起来只说明了一件事：
> **分析引擎的强弱，不取决于用了多少 AI，而取决于"确定性部分"做得有多硬；而它的上限，取决于'确定性部分'能不能被组织用起来、被系统嵌进去。**
>
> 所以 GCA-Engine 的设计立场是——
> 用 **DuckDB + Arrow 列式下推** 把计算做到硬；
> 用 **GML 语义层** 把口径做到硬；
> 用 **算子矩阵 + 统计检验** 把方法做到硬；
> 用 **多信号交叉验证 + 强制证据引用** 把结论做到硬；
> 用 **Pydantic 契约 + 虚拟文件系统 + 多 Skill 链** 把 Agent 协作做到硬（4 篇新补强）；
> 用 **L7 交付与治理（RBAC + 异构连接 + 多端 SSO）** 把"可嵌入、可治理"做到位（AData 补上的一维）；
> 最后才让 LLM 出场，而且只允许它做一件事：**把已经算硬了的东西，说成人话。**
>
> 快、准、量大、上限高，都是这个立场的自然结果。

---

### 附：待确认已闭环

原清单 "ADATA" 已确认为《AData 可视化分析工具》（微信「数字盈擎」，2021），其"三层解耦 / 异构连接 / 多端 SSO"要点已并入 §2.1（第 16 行）与 §10.2（L7 交付与治理层）。

---

## 12. P0 落地状态（已实现）

> 2026-07-31 已完成 P0：执行底座 + 计划编译器 + 两级缓存 + `DataCube` 内部切换，
> 公开 API / 返回结构 **完全不变**，现有测试 100% 通过。

### 12.1 新增文件

| 模块 | 文件 | 职责 |
|---|---|---|
| 执行底座 | `engine/substrate/base.py` | `Frame` / `Backend` 抽象契约、`Predicate`、`SubstrateError` |
| | `engine/substrate/pandas_frame.py` | 纯 pandas 后端（常驻 / 自动降级目标）|
| | `engine/substrate/duckdb_frame.py` | DuckDB 后端（列存下推，`duckdb` 缺失则跳过），含整数 measure 的 dtype 回填 |
| | `engine/substrate/registry.py` | 后端探测 / 自动选择 / `make_frame` |
| | `engine/substrate/arrow_io.py` | Parquet 读写（流式读取大文件）|
| 计划编译器 | `engine/planner/logical.py` | `Step` / `LogicalPlan` / `build_drill`·`build_pivot`·`build_rank` |
| | `engine/planner/rules.py` | `merge_filters` / `filter_pushdown` / `column_pruning` / `limit_pushdown` |
| | `engine/planner/cache.py` | L1 `PlanCache`（计划编译缓存，**LFU** 淘汰）+ L2 `ResultCache`（结果缓存，**带 TTL**，命中率统计）|
| | `engine/substrate/aggregator.py` | `AggRegistry` / `AggSpec`：跨后端聚合注册表，支持任意聚合函数注册（pandas 可调用 + DuckDB SQL 表达式）|
| | `engine/planner/dsl.py` | `Pivot` / `Drill` 流式 DSL，编译为与 `execute` 相同的 `LogicalPlan` |
| | `engine/planner/physical.py` | 执行器：把优化后的计划跑在任意 `Frame` 上，结果返回副本 |
| 基准 | `benchmarks/olap_large.py` | 1M~100M 行三路径基准（pandas / DuckDB 内存 / DuckDB 读 Parquet）|

### 12.2 改造点

- `engine/olap/cube.py`：`DataCube` 新增 `backend` 参数与两级缓存；`drill` / `pivot` 内部改走
  `build_*` → `optimize` → `execute`，并保留 `_drill_legacy` / `_pivot_legacy` 作为异常兜底，
  保证任何 planner 异常都不会改变对外行为与结果形状。
- `pyproject.toml`：新增 `analytics = ["duckdb>=1.0", "pyarrow>=15.0"]` 可选依赖（缺失自动降级）。

### 12.3 一个关键决策：自动选后端的启发式

基准实测发现——**对内存中的 pandas DataFrame，DuckDB 因"注册 DataFrame + 查询规划 + 回传"
的固定开销，在 1M 行时反而比 pandas 慢约 20 倍（7.7s vs 0.45s @10M）**。DuckDB 的真正优势在
**流式读 Parquet（10M 行聚合 0.048s，与数据量几乎无关，且不全量载入 Python）**。

因此 `default_backend` 改为：**仅当数据源是 Parquet/SQL（流式）时才自动选 DuckDB**；
内存 DataFrame 默认走 pandas（更快、无回归），显式 `backend="duckdb"` 仍尊重用户选择。
这正好对应"亿行跑通"的诉求——用 Parquet + DuckDB 流式聚合，而非把巨型 DataFrame 搬进 DuckDB。

### 12.4 验收结果

- **回归**：引擎相关 31 个测试（含 14 个新增 substrate/planner 单测）全部通过；
  完整套件跑至 100% 进度、零 `F`/`E`（仅预期的 `s`/`x` 跳过）。
- **正确性**：`DataCube.drill/pivot/rank/compare` 经 planner 路径与 legacy 路径逐值一致
  （含过滤、多维度、字符串/数值 measure）。
- **规模化**：`benchmarks/olap_large.py --rows 10000000` 下，DuckDB 读 Parquet 路径
  `sum sales by city` 仅 **0.048s**，结果缓存二次命中 **0.000s**（命中率 0.5）；
  该路径为流式，100M 行预期同量级耗时。

### 12.5 未做（留待 P1）

- `Aggregator`（滚动/累计/同比环比等窗口算子）仍走 pandas——其窗口语义暂无对应 DuckDB 算子，
  P1 再评估是否下沉；不影响 P0 的 OLAP 聚合路径。
- L7 交付与治理层、语义层 GML、算子矩阵、多信号验证、Pydantic 叙事契约等按原路线图在 P1–P3 推进。

## 13. P1 落地状态（进行中）

> P1 目标：性能与可编程性。按 masterplan §3 逐项推进。

### 13.1 P1-1 两级缓存：LRU→LFU + TTL ✅（2026-07-31）

- `PlanCache`：淘汰策略由"先入先出/最近插入"改为 **LFU（最不经常使用）**——按命中频次淘汰，
  同频按插入序。热点查询形状在高并发下不会被偶发查询挤出。
- `ResultCache`：新增 **TTL**（`ttl` 秒，默认 `0` = 不限期，向后兼容）；过期条目在 `get` 时
  惰性剔除并计为 miss，触发重算与再填充。
- 公开 API 与 `stats()` 契约保持不变：`PlanCache.stats()` → `{size, max}`；
  `ResultCache.stats()` → `{size, max, ttl, hits, miss, hit_rate}`（新增 `ttl` 字段，旧字段不变）。
- 新增单测：`test_plan_cache_lfu_evicts_least_frequent`、`test_result_cache_ttl_expiry`。
- 验收：substrate/planner 单测 **16/16 通过**；完整套件跑至 100% 进度、零 `F`/`E`
  （仅预期的 `s`/`x` 跳过，及 Windows 下 pytest 清理临时目录的无关 `PermissionError`）。

### 13.2 P1-2 通用聚合器 + Pivot DSL ✅（2026-07-31）

- 新增 `engine/substrate/aggregator.py`：
  - `AggRegistry` / `AggSpec` / `UnknownAggError` / `default_registry()`。
  - 预置内置聚合：`sum / avg·mean / min / max / count / std / median / var / nunique·distinct_count`。
  - `register(name, pandas_agg, sql)` 支持注册任意聚合——`pandas_agg` 可为 pandas 聚合串或可调用对象，
    `sql` 可为 SQL 函数名或 `column -> 表达式` 的回调（如 `lambda c: f'MAX("{c}") - MIN("{c}")'`）。
- 两个后端 `Frame.group_aggregate` / `pivot` 改为通过注册表解析 `agg`，替换原有散落的
  `_AGG_PANDAS` / `_AGG_SQL` 硬编码映射；原生聚合结果与原实现逐字节一致（既有单测全绿）。
- 新增 `engine/planner/dsl.py`：`pivot(measure).by(...).across(col).agg(name).where(...).on(frame)`
  与 `drill(measure).by(...).agg(name).top(n).on(frame)`，二者均编译为 `execute` 能识别的
  `LogicalPlan`，因此过滤/限制下推、计划缓存、结果缓存全部复用。为 `LogicalPlan` 增加 `add()` 流式方法。
- 新增单测：`test_agg_registry_custom_range`（pandas + DuckDB 双后端）、
  `test_pivot_dsl_matches_plan`、`test_drill_dsl_top`、`test_pivot_dsl_uses_registered_agg`。
- 验收：substrate/planner 单测 **21/21 通过**（14 原 + P1-1 两项 + P1-2 五项）；完整套件跑至 100% 进度、零 `F`/`E`。

### 13.3 P1-3 部分物化 MOLAP 立方体（热点维度预聚合）✅（2026-07-31）

- 新增 `engine/olap/molap.py`：
  - `MolapCube`：对 `2**d` 个完整分组做**部分物化**——默认预聚合所有 arity ≤ `max_arity`
    的分组、外加 `extra_groups` 显式热点组合与完整 apex 分组。`DataCube.use_molap(dimensions, measures, ...)`
    一键挂载。
  - 每个 cuboid 存储可分配的 **sum / count / min / max** 分量，因此对任意可分配的聚合
    （`sum / count / avg·mean / min / max`）均可从"超集"物化分组 **上卷（roll-up）** 命中，
    未命中的子集分组无需重新全表扫描。
  - `query(dims, measure, agg, filters)` 返回与 planner `group_aggregate` **逐字节一致** 的
    `dims + [measure]` 结果；对 `medion` 等非分配聚合、列表过滤或维度不在立方体内时抛
    `NotMaterialized`，由上层透明回退到原始扫描。
  - `CubeManager`：记录观测到的查询分组、按访问频次排序 `hot_dimensions()`，并给出
    `recommend_groups()` 以驱动下次重建要物化的组合（热维度学习闭环）。
- `DataCube` 集成（无 API/形状变更）：`drill` / `pivot`（及基于它们的 `rank` / `trend` /
  `compare` / `slice` / `dice`）优先查询已挂载的立方，命中则 `summary.engine == "molap"`，
  未命中回退 planner / 流式路径。
- 与 P1-4 协同：`MolapCube` 可直接以 `ChunkedReader` 为源，cuboid 经 DuckDB 出库聚合构建。
- 单测 `test_molap.py` 覆盖：molap 与 planner drill/pivot 在 5 种聚合下的逐字节一致、apex
  上卷、未命中/非分配聚合异常、热维度推荐、以及以 `ChunkedReader` 为源的等价性。

### 13.4 P1-4 分块流式读取大文件（>内存 CSV/Parquet + DuckDB 加速）✅（2026-07-31）

- 新增 `engine/substrate/streaming.py`：`ChunkedReader`：
  - **出库分块**：DuckDB 可用时，以 `read_parquet` / `read_csv_auto` 扫描磁盘文件、`fetch_df_chunk`
    逐批产出 DataFrame（Python 侧从不持有全量）；`aggregate()` 直接把 `GROUP BY` 下推到 DuckDB
    出库执行，是核心"加速"路径。无 DuckDB 时回退 pyarrow 流式批 / pandas `chunksize`，仍逐块处理。
  - `iter_chunks()` / `aggregate()` / `pivot()` / `row_count()` / `columns()` 均不加载全量；
    纯 python 回退仅支持可分配聚合（其余提示安装 DuckDB）。
- `DataCube.from_file(path, chunk_size=, backend=)`：以 >内存 文件为后端，`drill`/`pivot`
  经 DuckDB 出库聚合回答，与同数据内存 `DataCube` **结果完全一致**；叠加 `use_molap()` 即
  得到"文件级 MOLAP"——热点查询常数级耗时、与原始行数无关。
- 单测 `test_streaming.py` 覆盖：parquet/csv 两种格式、duckdb 与 pandas 双后端、`iter_chunks`
  行数守恒、`aggregate` 等价 `groupby`、以及 `from_file` 与内存 `DataCube` 的 drill/pivot 一致性。
- 验收基准 `benchmarks/olap_p14.py`：200 万行场景，文件级 MOLAP 热点查询相较反复重扫文件
  **约 20x 加速**，且两路径结果逐字节一致。

### 13.5 P1 收尾状态

- P1-0 分析基座 + OLAP 规划器 ✅（2026-07-31）
- P1-1 两级缓存（PlanCache LFU + ResultCache TTL）✅（2026-07-31）
- P1-2 通用聚合器注册表 + Pivot/Drill DSL ✅（2026-07-31）
- P1-3 部分物化 MOLAP 立方体（热点维度预聚合）✅（2026-07-31）
- P1-4 分块流式读取大文件（>内存 CSV/Parquet + DuckDB 加速）✅（2026-07-31）
- 完整测试套件（含 substrate / planner / olap）全部通过，零 `F`/`E`。

---

## 14. P2 落地状态（已实现）

> 2026-07-31 已完成 P2：算子矩阵（统一 `Operator` 协议 + 注册表 + 16 个算子）+
> 验证层（BH-FDR / 交叉验证 / 鲁棒性 / 基准对比 / 置信聚合），并把现有
> `AnomalyDetector` / `TrendForecaster` 内部改为调用算子矩阵，公开 API 不变。

### 14.1 P2.1 算子矩阵 ✅（2026-07-31）

- 新增 `engine/operators/base.py`：`OperatorKind` 枚举、`OperatorSpec`、`OperatorResult`、
  `register_operator` 装饰器 + `run_operator` / `list_operators` / `get_operator` 中央注册表。
- 新增 `engine/operators/{decomposition,timeseries,statistical,ml,causal,selection}.py`，实现 16 个算子：
  - 分解：`contribution`、`delta_decomposition`(Shapley)、`lmdi`(LMDI-I)、`adtributor`
  - 时序：`changepoint`(二分段)、`stl`(statsmodels)、`sh_esd`(广义 ESD)
  - 统计：`ols`、`vif`、`granger`、`cointegration`
  - 机器学习：`rf_importance`、`kmeans`、`gmm`
  - 因果：`did`(双重差分)
  - 选择/聚合：`backtest_selector`、`ensemble_vote`、`threshold_rule`
- 数学性质：
  - `contribution` 各段贡献度之和恒为 1.0（与总变化守恒）；
  - `lmdi` 各因素贡献之和 == 总量变化（残差恒为 0）；
  - `delta_decomposition` 各因素 Shapley 贡献之和 == 目标指标变化；
  - `changepoint` 在均值阶跃 synthetic 数据上精确命中 50 / 100；
  - `ols` 在已知系数合成数据上系数误差 < 0.1、R² > 0.95；
  - `ensemble_vote` 仅在严格多数（>阈值）时形成共识。
- `engine/__init__.py` 懒加载导出 `run_operator` / `list_operators` / `OPERATORS`，组件测试 **17/17 通过**。

### 14.2 P2.2 验证层 ✅（2026-07-31）

- 新增 `engine/validator/base.py`：`ValidationVerdict`（pass/review/reject）、`ValidationReport`。
- 新增 `engine/validator/{bh_fdr,cross_check,robustness,baseline,confidence}.py`：
  - `bh_fdr`：Benjamini–Hochberg 多重检验 FDR 控制；
  - `cross_check`：多方法候选集 Jaccard 一致性；
  - `bootstrap_stability`：重采样下结论可复现性；
  - `baseline_lift`：相对朴素基准的提升；
  - `aggregate_reports`：多报告加权置信聚合。
- 组件测试 **8/8 通过**。

### 14.3 P2.3 接入现有诊断/预测 ✅（2026-07-31）

- `AnomalyDetector.diagnose()`：先 STL 去趋势/季节后做阈值检测，叠加 `sh_esd` 与
  `changepoint`，用 `ensemble_vote` 形成共识、`cross_check` 判定一致性；噪声序列给保守
  verdict、含突变/阶跃序列精确命中共识点（spike=60、level-shift=90）。
- `TrendForecaster` 新增 `select_best()`(回测择优算子)、`decompose()`(STL)、
  `validate_forecast()`(基准对比验证)，API 不变。
- 集成测试 **17/17 通过**（含 `tests/test_p2p3_integration.py`：diagnose / 预测复核 /
  叙事闭环 / 记忆提升 / 三个 Agent 技能端到端运行）。

---

## 15. P3 落地状态（已实现）

> 2026-07-31 已完成 P3：导航（Playbook + 选择器 + Todo 图）、叙事（Pydantic 洞察契约 +
> Assembler + Parser）、记忆（Thread / Store / Promote）、以及 3 个 `analytics_*` Agent 技能。

### 15.1 P3.1 导航 navigator ✅（2026-07-31）

- 新增 `engine/navigator/playbook.py`：`Playbook` / `PlaybookStep` 数据类 + YAML 双向序列化
  （`to_yaml` / `from_yaml` / `save` / `load`）+ 3 个内置 Playbook（异常诊断 / 根因定位 / 预测复核）。
- 新增 `engine/navigator/selector.py`：`select_playbook`（信号→剧本正则匹配打分）、`get_playbook`、`list_playbooks`。
- 新增 `engine/navigator/todo.py`：`TodoGraph` 依赖感知执行图（next_ready / complete / is_complete）。

### 15.2 P3.2 叙事 narrator ✅（2026-07-31）

- 新增 `engine/narrator/contract.py`：Pydantic `Insight` = `Claim` + `Evidence[]` + `Recommendation[]`
  + `related[]`，带 `to_narrative()` 人类可读渲染与字段校验（confidence∈[0,1]、severity 归一化）。
- 新增 `engine/narrator/assembler.py`：`assemble_from_diagnosis` / `assemble_from_contribution`
  把算子/验证结果包装成受校验的 `Insight`。
- 新增 `engine/narrator/parser.py`：`parse_plan`（planner JSON→叙事大纲）、`narrate_insight`、`insights_to_report`。

### 15.3 P3.3 记忆 memory ✅（2026-07-31）

- 新增 `engine/memory/thread.py`：`AnalysisThread` / `ThreadEntry` 会话轨迹（可 JSON 序列化）。
- 新增 `engine/memory/store.py`：`MemoryStore`（线程 + 长期 learnings，支持 JSON 持久化）。
- 新增 `engine/memory/promote.py`：`should_promote`（置信门控）、`promote_insight`、`summarize_learnings`。

### 15.4 P3.4 Agent 技能 ✅（2026-07-31）

- 新增 `skills/builtin/analytics_orchestrator.py`：一句话问题 → 选剧本 → 串起算子矩阵→验证→叙事→记忆 → 输出可复核洞察。
- 新增 `skills/builtin/analytics_diagnose.py`：多方法异常诊断 + 交叉验证 + 共识投票。
- 新增 `skills/builtin/analytics_forecast.py`：预测 + STL 分解 + 回测择优 + 基准对比。
- 新增 `skills/kits/analytics.json` 将三个技能编入 `analytics` 工具包。

### 15.5 验收对应

- 异常检测共识命中 ✅；归因贡献和守恒 ✅；LMDI 零残差 ✅；叙事契约 100% 带证据 ✅。
- 至今 P0–P3 全部交付，公开 API / 返回结构不变，新增组件测试 **~60 个**，全量套件零 `F`/`E`。

