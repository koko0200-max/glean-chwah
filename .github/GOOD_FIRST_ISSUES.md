# 新手友好任务清单 (Good First Issues)

> 维护者参考文档：从这里挑选 10 个 issue 创建到 Gitee，标注 `good-first-issue` + `help-wanted` 标签

这是维护者快速创建新手友好 issue 的清单。每个 issue 模板都包含：

- **背景**：为什么要做这件事
- **任务**：具体要做什么（30 分钟 - 4 小时可完成）
- **入口文件**：从哪个文件开始看
- **验收标准**：怎么知道做完了
- **难度标签**：文档 / 代码 / 测试 / 翻译

维护者直接复制对应模板到 Gitee 创建 issue 即可。

---

## 📚 类别 A：文档完善（最友好，0 代码经验）

### Issue #1 — 为 `data-table` 技能补充 README 示例

**标签**：`good-first-issue` `docs` `P2`

**背景**：`gleanchwah/skills/builtin/data_table.py` 是核心技能之一，但缺少使用示例。docs 站将来要用这些示例填充。

**任务**：
1. 阅读 `data_table.py` 的 docstring（顶部有功能说明）
2. 写一个 30 行内的 Python 脚本示例，展示如何：
   - 加载一个 CSV 文件
   - 执行 SQL 查询
   - 返回结果
3. 在 `examples/skills/` 下创建 `05_data_table_demo.py`
4. 确保脚本可通过 `python examples/skills/05_data_table_demo.py` 运行（用 mock 数据）

**入口文件**：`gleanchwah/skills/builtin/data_table.py`

**验收**：
- [ ] 新文件存在并可执行
- [ ] 顶部 docstring 包含「What / Why / Expected output」
- [ ] 用环境变量读取 CSV 路径（不硬编码）

---

### Issue #2 — 翻译 `README.md` 为英文

**标签**：`good-first-issue` `docs` `i18n` `P1`

**背景**：README 目前只有中文版，国际化（英文版）能帮我们获取更多 GitHub 用户和贡献者。

**任务**：
1. 翻译 `README.md` 为 `README_EN.md`
2. 保持原有章节结构
3. 代码示例和命令保持不变
4. 链接翻译时使用英文锚点

**入口文件**：`README.md`

**验收**：
- [ ] `README_EN.md` 与中文版章节一一对应
- [ ] 无明显机翻痕迹
- [ ] 所有链接可点击
- [ ] 提交 PR 标题：`docs(i18n): add English README translation`

---

### Issue #3 — 为 7 个 Expert Kits 写使用说明

**标签**：`good-first-issue` `docs` `P2`

**背景**：`skills/kits/` 下有 7 个 JSON 文件定义 Expert Kit，但用户不知道每个 Kit 包含哪些技能、适用场景。

**任务**：
1. 读取 `skills/kits/*.json`（7 个文件）
2. 在 `docs/tutorials/expert-kits.md` 创建总览文档
3. 为每个 Kit 列：
   - 一句话定位
   - 包含技能清单
   - 典型用例（1 句话）
   - 快速开始命令

**入口文件**：`skills/kits/`

**验收**：
- [ ] 文档包含 7 个 Kit 的表格
- [ ] 每个 Kit 有至少 1 个具体使用示例

---

## 🔧 类别 B：代码微调（需要基础 Python）

### Issue #4 — 改进 `ConfigError` 异常的错误信息

**标签**：`good-first-issue` `code-quality` `P2`

**背景**：`gleanchwah/config.py` 在配置错误时抛 `ConfigError`，但错误信息不够友好，新手难以排查。

**任务**：
1. 阅读 `gleanchwah/config.py` 找到所有抛 `ConfigError` 的位置
2. 让错误信息包含：
   - 具体哪个字段出错
   - 出错的文件路径（如 `~/.gleanchwah/config.json`）
   - 修复建议（如「检查 API_KEY 是否设置」）

**入口文件**：`gleanchwah/config.py`

**验收**：
- [ ] 至少 3 处错误信息改进
- [ ] 添加单元测试 `tests/test_config_errors.py`（≥ 3 个测试）
- [ ] `pytest tests/test_config_errors.py -v` 全绿

---

### Issue #5 — 为 `CLI` 添加 `--verbose` 选项

**标签**：`good-first-issue` `enhancement` `P3`

**背景**：`gleanchwah/cli.py` 当前没有 verbose 模式，调试时看不到内部日志。

**任务**：
1. 用 `argparse` 添加 `--verbose` / `-v` 选项
2. 启用时设置 logging level 为 DEBUG
3. 默认保持 WARNING 级别
4. 添加 `--help` 中的说明

**入口文件**：`gleanchwah/cli.py`

**验收**：
- [ ] `gleanchwah run --help` 显示新选项
- [ ] `gleanchwah run -v` 输出 DEBUG 日志
- [ ] 默认行为不变

---

### Issue #6 — 添加 `.editorconfig` 文件

**标签**：`good-first-issue` `tooling` `P3`

**背景**：项目缺少 `.editorconfig`，导致不同编辑器格式化风格不一致。

**任务**：
1. 创建 `.editorconfig` 文件
2. 配置：UTF-8、LF 行尾、Python 4 空格缩进、Markdown 2 空格缩进
3. 在 CONTRIBUTING.md 添加说明

**入口文件**：根目录

**验收**：
- [ ] 文件存在且符合主流 EditorConfig 标准
- [ ] VSCode/PyCharm 自动识别

---

## 🧪 类别 C：测试补充（熟悉 pytest）

### Issue #7 — 为 `calculator` 技能添加边界测试

**标签**：`good-first-issue` `tests` `P2`

**背景**：`calculator` 是高频使用技能，但测试覆盖不全。

**任务**：
1. 阅读 `gleanchwah/tests/` 中 calculator 相关测试
2. 补充以下边界场景：
   - 除零
   - 极大数（超过 10^15）
   - 极小数（小于 10^-10）
   - 非法字符输入（`'abc'`）
   - 空字符串

**入口文件**：`gleanchwah/tests/test_skills.py`

**验收**：
- [ ] 至少 5 个新测试用例
- [ ] `pytest gleanchwah/tests/test_skills.py -v` 全绿

---

### Issue #8 — 为插件系统写集成测试

**标签**：`good-first-issue` `tests` `P2`

**背景**：`examples/plugins/` 下有 3 个内置插件，但缺少自动化测试。

**任务**：
1. 创建 `tests/plugins/test_builtin_plugins.py`
2. 为 3 个内置插件各写至少 2 个测试：
   - 加载成功
   - 关键功能调用

**入口文件**：`examples/plugins/`

**验收**：
- [ ] 6+ 个测试用例
- [ ] `pytest tests/plugins/ -v` 全绿

---

## 🌐 类别 D：本地化（中英翻译）

### Issue #9 — 翻译 `CONTRIBUTING.md` 为英文

**标签**：`good-first-issue` `docs` `i18n` `P2`

**背景**：`CONTRIBUTING.md` 仅中文，国际贡献者难以理解贡献流程。

**任务**：
1. 翻译为 `CONTRIBUTING_EN.md`
2. 保留所有章节标题层级
3. 命令和示例代码不翻译

**入口文件**：`CONTRIBUTING.md`

**验收**：
- [ ] 章节对应
- [ ] 流畅自然（非机翻）

---

### Issue #10 — 翻译 5 篇 `docs/blog/` 博客为英文

**标签**：`good-first-issue` `docs` `i18n` `P2`

**背景**：技术博客目前只有中文，国际用户看不到。

**任务**：
1. 翻译 `docs/blog/learning-loop.md` 为 `learning-loop.en.md`
2. 翻译 `docs/blog/architecture-design.md` 为 `architecture-design.en.md`
3. （可选，加分项）翻译另外 3 篇

**入口文件**：`docs/blog/`

**验收**：
- [ ] 至少 2 篇翻译完成
- [ ] 保持代码示例和图表不变

---

## 📋 创建 Issue 的步骤

1. 复制上面模板到新 Issue
2. 标题加 `[Good First Issue]` 前缀
3. 标签：`good-first-issue` + 对应类别标签
4. 描述顶部加：「🎁 **欢迎新手贡献！30 分钟 - 4 小时可完成。**」
5. 评论中提示：「遇到问题？在微信群 @username-bot，24h 内会有人回复」

## 🏆 奖励机制

完成 `good-first-issue` 的首次贡献者：
- 🎁 在下一个 Release Notes 点名感谢
- 🎁 获得「**贡献者**」徽章
- 🎁 邀请加入「核心贡献者」微信小群（直接对话维护者）

---

*最后更新：2026-07-28*  
*当前活跃 good-first-issue 数：0（待维护者创建）*