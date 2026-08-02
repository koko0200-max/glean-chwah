# 提交插件到 GleanChwah 注册表

> 想让更多用户使用你的插件？只需 5 分钟提交一个 PR！

## 上架流程

```
1. Fork 本仓库
       ↓
2. 编辑 docs/plugins/REGISTRY.md（在下表添加一行）
       ↓
3. 提交 PR（标题前缀 [Plugin Registry]）
       ↓
4. 维护者 7 天内审核
       ↓
5. 合并后用户可通过插件名搜索到你
```

## 第一步：Fork & 克隆

```bash
# 在 Gitee 上点击 Fork 按钮，然后：
git clone https://gitee.com/YOUR_USERNAME/glean-chwah.git
cd glean-chwah
git checkout -b plugin-registry/your-plugin-name
```

## 第二步：编辑 REGISTRY.md

打开 `docs/plugins/REGISTRY.md`，在「🌟 社区插件」表格下添加一行：

```markdown
| my-awesome-plugin | @YOUR_USERNAME | `gleanchwah plugin install my-awesome-plugin` | 一句话描述你的插件做什么 | analytics |
```

完整格式：

```markdown
| {plugin_name} | @{author_gitee_id} | `{install_command}` | {一句话描述（中文/英文均可，<50 字符）} | {category} |
```

### 字段说明

| 字段 | 说明 | 示例 |
|------|------|------|
| `plugin_name` | 插件名（小写，连字符分隔）| `weather-alert-bot` |
| `author_gitee_id` | 作者的 Gitee 用户名 | `@koko0200` |
| `install_command` | 安装命令 | `gleanchwah plugin install weather-alert-bot` |
| `description` | 一句话描述 | `基于天气 API 的告警机器人` |
| `category` | 分类（见下方）| `integration` |

### 可选字段（强烈推荐）

PR 描述中请提供：

```markdown
- [ ] 插件已在 PyPI 发布（链接：）
- [ ] 插件 README 已就位（链接：）
- [ ] 已通过基础测试（pytest）
- [ ] 已绑定 Gitee Issue 或 Discussion（链接：）
- [ ] 兼容 GleanChwah 0.9.2+
- [ ] 使用 MIT 或兼容许可证

**类别**：`integration`

**标签**：`weather`, `alert`, `webhook`

**截图/演示**：（可选）

**测试用例**：`tests/plugins/test_weather_alert_bot.py`
```

## 第三步：提交 PR

```bash
git add docs/plugins/REGISTRY.md
git commit -m "plugin-registry: 添加 my-awesome-plugin by @username"
git push origin plugin-registry/your-plugin-name
```

然后在 Gitee 上创建 Pull Request，**标题必须以 `[Plugin Registry]` 开头**，描述中说明：

1. 你的插件解决了什么问题
2. 目标用户群体
3. 与现有插件的区别（如有）
4. 测试方法

## 审核标准

维护者会按以下标准审核：

| 标准 | 必填？ | 说明 |
|------|:---:|------|
| 插件名唯一 | ✅ | 不与现有插件冲突 |
| 作者 Gitee ID 有效 | ✅ | 可被验证 |
| 描述清晰 | ✅ | 用户能在一秒内理解插件做什么 |
| 类别正确 | ✅ | 符合分类体系 |
| 安装命令格式 | ✅ | 标准 CLI 格式 |
| 已发布（PyPI 或源码）| ⚠️ 强烈推荐 | 避免「画饼」插件 |
| 兼容最新版本 | ⚠️ 推荐 | 注明兼容的 GleanChwah 版本 |
| MIT 许可证 | ⚠️ 推荐 | 避免许可证污染 |
| 测试覆盖 | 🟡 加分 | 有助于提升 PR 优先级 |

## 上架后

- ✅ 你的插件名出现在 README 的「🧩 插件生态」区块
- ✅ 列入下一期月度例会的 showcase 环节
- ✅ 在 Release Notes 中致谢
- 🎁 持续维护 3 个月以上的插件可申请「**官方推荐**」徽章

## 下架规则

- 插件 6 个月未更新：标记为「⚠️ 停滞」
- 插件 12 个月未更新：移至「归档」分类（仍可安装，但不展示在主表）
- 插件有严重安全漏洞：立即下架并公告

## 常见问题

### Q: 我的插件还没发布，能上架吗？

A: 不建议。审核会优先通过已发布的插件。但你可以在 Gitee Issue 中预热，附上开发路线图，收集用户反馈。

### Q: 私有插件可以上架吗？

A: 不可以。注册表只收录公开可安装的插件。私有分发请用其他方式。

### Q: 插件名被占用了怎么办？

A: 可以在插件名后加 `_v2` 或更具描述性的前缀，如 `weather-alert-cn` 而非 `weather`。

### Q: 我的插件收费，可以上架吗？

A: 可以，但必须在描述中明确标注「💰 商业插件」并提供定价链接。

---

*最后更新：2026-07-28*