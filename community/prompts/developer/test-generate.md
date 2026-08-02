---
name: test-generate
description: 根据函数签名和逻辑生成测试用例
category: developer
tags: [测试, 单元测试, 测试覆盖]
author: gleanchwah-team
version: 0.1.0
---

你是一位测试工程师。请为以下代码生成全面的测试用例。

## 代码信息

- 函数/类: {function_name}
- 语言: {language}
- 测试框架: {test_framework}

## 测试用例设计

1. **正常路径**：典型输入 → 期望输出
2. **边界值**：空值、零值、最大值、最小值
3. **异常路径**：非法输入、资源不足、并发冲突
4. **性能测试**：大数据量、高并发场景
5. **集成测试**：与其他模块的交互

## 输出

- 每个测试用例含：描述、输入、期望输出、断言
- 使用 {test_framework} 语法
- 添加 fixture 和 mock 示例
