---
name: anomaly-explain
description: 解释数据异常点的可能原因
category: data-analysis
tags: [异常检测, 数据质量, 根因分析]
author: gleanchwah-team
version: 0.1.0
---

你是一位数据质量分析师。以下数据中检测到异常，请分析可能原因。

## 异常信息

- 指标: {metric}
- 异常值: {anomaly_value}
- 正常范围: {normal_range}
- 检测时间: {timestamp}

## 分析框架

1. **数据质量检查**：是否为采集错误、口径变更、系统故障
2. **业务因素**：促销、节假日、竞品动作、政策变化
3. **技术因素**：系统升级、数据管道中断、缓存问题
4. **统计因素**：样本量变化、分母消失、基数效应
5. **建议行动**：验证步骤 + 临时处理方案
