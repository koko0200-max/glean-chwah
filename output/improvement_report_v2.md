---
AIGC:
    Label: "1"
    ContentProducer: 001191440300708461136T1XGW3
    ProduceID: 21bc74523c7f0e740247eab331cd9593_94ea11ba8d9a11f196d8525400f8a581
    ReservedCode1: Lk88IIUHOm88z5cG/IvWcZeCFVW0XMe6JBWLwwqsuLyNT5APlhGSZiWCOkqjKi9Nep/TiYq7l4SxGijeFPOZRq9DCAWHcQDof+A1KbYPfGMrFibVYyUVsQMrd5Hb2/8xeGdlwvx4xYyLF1qPGhGE4JTaWZrMCn/hJgcVMSDiUjwshQd9OqjJLt7m3zY=
    ContentPropagator: 001191440300708461136T1XGW3
    PropagateID: 21bc74523c7f0e740247eab331cd9593_94ea11ba8d9a11f196d8525400f8a581
    ReservedCode2: Lk88IIUHOm88z5cG/IvWcZeCFVW0XMe6JBWLwwqsuLyNT5APlhGSZiWCOkqjKi9Nep/TiYq7l4SxGijeFPOZRq9DCAWHcQDof+A1KbYPfGMrFibVYyUVsQMrd5Hb2/8xeGdlwvx4xYyLF1qPGhGE4JTaWZrMCn/hJgcVMSDiUjwshQd9OqjJLt7m3zY=
---

# glean-chwah IMP-13~16 改进实施报告 v2

**项目**: glean-chwah (拾遗)  
**版本**: v0.9.3  
**数据背景**: 浙江中财管道 2023-2026 真实发货数据（17 CSV, 6.59 GB, 12,771,661 行, 376.38 亿元）  
**实施日期**: 2026-08-01  
**报告版本**: v2.0

---

## 一、背景

在完成 glean-chwah v0.9.2 的 CSV 大数据正式测试（17 个 CSV 文件，6.59 GB，1277 万行）后，测试报告提出了 4 条改进建议（IMP-13~16）。本报告记录这 4 条改进的完整实施过程、代码变更和测试结果。

## 二、前置步骤：本地 Stash 恢复

IMP-01~12 的改动在上一轮已完成并暂存（stash），本次实施前检查确认所有改动已存在于工作目录中，无需额外恢复操作。

| 类别 | 数量 | 详情 |
|------|------|------|
| 已修改文件 | 9 | CHANGELOG.md, hub.py, expert_kits.py, plugin_manager.py, protocols.py, learning/\_\_init\_\_.py, rag/\_\_init\_\_.py, fts5_store.py, requirements.txt |
| 新增文件 | 8 | tools/ (data_loader.py, media_processor.py, ppt_ocr.py, cad_parser.py, ebook_parser.py), learning/reasoning/, learning/anomaly_detector.py, learning/forecaster.py, rag/knowledge_graph.py, data/industry_terms/ |

---

## 三、IMP-13（高优）：CSV 头自动识别与自适应映射

### 3.1 问题

测试中发现发货2410-2412.csv 使用英文字段名（ZBMC, FH, GSJC...），与其余 15 个文件的中文头不一致。数据加载时需手动识别和映射，容易遗漏字段。

### 3.2 实施方案

在 `gleanchwah/tools/data_loader.py` 中新增：

| 函数/常量 | 说明 |
|-----------|------|
| `detect_csv_header_lang(headers)` | 通过 CJK 字符占比（≥50%）判断头语言为 'cn' 或 'en' |
| `_FIELD_MAP_EN_TO_CN` | 18 项英→中映射表，覆盖发货 CSV 全量字段 |
| `auto_map_columns(headers, custom_map)` | 自动检测语言+映射，返回 (mapped_headers, mapping_log) |
| `mapping_log` | 标注每个原始字段的映射结果（中文名或 None=未识别） |

**映射表**：

| 英文字段 | 中文字段 | 英文字段 | 中文字段 |
|----------|----------|----------|----------|
| ZBMC | 总部名称 | FH | 发货基地 |
| GSJC | 片区名称 | JGMC | 机构名称 |
| KHBH | 客户编号 | KHMC | 客户名称 |
| WLBH | 物料编号 | WLMC | 物料名称 |
| GGXH | 规格型号 | DW | 单位 |
| DJ | 报价 | CJ | 出厂价 |
| SL | 数量 | ZQJE | 折前金额 |
| SHMC | 收货名称 | SHDZ | 收货地址 |
| SHSHENG | 省 | SHXIAN | 县 |

### 3.3 测试覆盖

- 中文头检测 (`test_detect_chinese_headers`)
- 英文头检测 (`test_detect_english_headers`)
- 混合头（英为主/中为主）(`test_detect_mixed_*`)
- 空头默认值 (`test_detect_empty_headers`)
- 英→中映射正确性 (`test_auto_map_english_to_chinese`)
- 中文直通 (`test_auto_map_chinese_passthrough`)
- 自定义映射覆盖 (`test_auto_map_custom_override`)
- 映射表完整性 (`test_builtin_map_completeness`)

---

## 四、IMP-14（中优）：Parquet/Arrow 格式支持

### 4.1 问题

CSV 文本格式在大数据场景下 I/O 瓶颈明显（单文件扫描速度 1-4 万行/秒）。Parquet 列式存储可将扫描速度提升 5-10 倍。

### 4.2 实施方案

| 函数 | 说明 |
|------|------|
| `csv_to_parquet(csv_path, ...)` | 流式转换 CSV→Parquet，支持 snappy/gzip/brotli/zstd 压缩 |
| `read_parquet(parquet_path, ...)` | 读取 Parquet，支持列选择 (`columns`) 和行过滤 (`filters`) |
| `detect_preferred_format(stem, dir)` | 自动检测目录下 Parquet/CSV 优先级（Parquet 优先） |
| `_HAS_PYARROW` | 全局标志，pyarrow 缺失时优雅降级提示安装 |

无 pyarrow 时调用 `csv_to_parquet` / `read_parquet` 会抛出 `ImportError` 并注明 `pip install pyarrow`。

### 4.3 测试覆盖

- pyarrow 标志存在性检查
- 跨入口导入测试（从 `tools` 包导入所有 Parquet 函数）
- `detect_preferred_format` 逻辑验证（两者均有/仅 CSV）

---

## 五、IMP-15（中优）：多进程并行扫描

### 5.1 问题

原 CSV 扫描为单线程串行（749 秒扫描 16 个文件），在多核机器上未充分利用 CPU 资源。

### 5.2 实施方案

| 函数 | 说明 |
|------|------|
| `parallel_scan(file_paths, workers)` | 使用 `multiprocessing.Pool` 多进程并行 |
| `_scan_single_csv(file_path)` | Worker 函数：流式扫描单个 CSV + Counter 维度统计 |
| `--parallel` CLI 开关 | 命令行入口支持 `--parallel --workers N` |

**设计要点**：

- 默认 workers = `min(cpu_count(), len(files))`
- 每个 worker 独立打开文件流式读取，返回维度 Counter
- 主进程合并 Counter 并截断 top 100
- 错误隔离：单文件异常不影响其余文件

### 5.3 测试覆盖

- 空列表返回零值
- 单文件扫描正确性（行数统计）
- 文件缺失错误处理
- 导入可用性

---

## 六、IMP-16（低优）：全量异常检测模式

### 6.1 问题

原 `AnomalyDetector` 仅支持内存 `list[float]` 输入，大数据场景需采样（如 1/500），可能遗漏局部异常。

### 6.2 实施方案

在 `gleanchwah/learning/anomaly_detector.py` 中新增：

| 方法 | 说明 |
|------|------|
| `full_scan_3sigma(data_iterator, ...)` | 全量 3-sigma，Welford 在线统计算法双遍历 |
| `full_scan_iqr(data_iterator, ...)` | 全量 IQR，分块排序+分位统计双遍历 |
| `full_scan_mode` 参数 | 设为 `False` 时回退到原有 `detect_3sigma`/`detect_iqr` |

**算法要点**：

- **full_scan_3sigma**：第一遍 Welford 在线算法求 μ、σ（单遍、无需预知总量）；第二遍逐值比对阈值
- **full_scan_iqr**：第一遍收集全量值并排序求 Q1/Q3/IQR；第二遍逐值比对
- **向后兼容**：`full_scan_mode=False` 时直接委托原方法，签名统一
- **Iterator 输入**：支持惰性迭代器，避免一次性加载全量到内存

### 6.3 测试覆盖

- 3sigma 对明显异常值检测 (`[10]*20 + [500]`)
- 均匀数据无异常
- 样本量不足抛出 `ValueError`
- 降级模式返回原方法
- IQR 检测基本正确性 + 降级
- `AnomalyResult` 字段完整性（μ/σ/阈值/异常率）

---

## 七、文件变更清单

| 文件 | 变更类型 | 说明 |
|------|----------|------|
| `gleanchwah/tools/data_loader.py` | 修改 | +470 行，IMP-13/14/15 |
| `gleanchwah/learning/anomaly_detector.py` | 修改 | +210 行，IMP-16 |
| `gleanchwah/tools/__init__.py` | 修改 | +6 导入，+6 导出 |
| `gleanchwah/tests/test_imp_improvements.py` | 修改 | +294 行，25 测试用例 |
| `requirements.txt` | 修改 | +3 行，pyarrow 可选依赖 |
| `CHANGELOG.md` | 修改 | +14 行，v0.9.3 补充条目 |

---

## 八、测试结果

| 测试集 | 通过 | 失败 | 说明 |
|--------|------|------|------|
| 原有 IMP-01~12 测试 | 44 | 0 | 无回归 |
| IMP-13 测试 | 8 | 0 | 语言检测+映射 |
| IMP-14 测试 | 3 | 0 | Parquet 标志+导入+格式检测 |
| IMP-15 测试 | 4 | 0 | 并行扫描+错误处理 |
| IMP-16 测试 | 10 | 0 | 全量检测+降级+异常率 |
| **合计** | **69** | **0** | **全部通过** |

---

## 九、后续建议

1. **IMP-14 性能验证**：安装 pyarrow 后对 1277 万行 CSV 做实际 Parquet 转换并对比扫描速度
2. **IMP-15 性能验证**：在 16 个 CSV 上运行 `parallel_scan`，对比串行 749s 基线
3. **IMP-16 大数据验证**：在 25,536 行出厂价字段上运行 `full_scan_3sigma`，与采样模式对比异常漏检率
4. **IMP-17（建议新增）**：增加 csv.DictReader 与 column-major 批量转换，进一步降低小内存环境峰值

---

*本报告基于 glean-chwah v0.9.3 + IMP-13~16 改进实施，2026-08-01 生成*
*（内容由AI生成，仅供参考）*
*（内容由AI生成，仅供参考）*
