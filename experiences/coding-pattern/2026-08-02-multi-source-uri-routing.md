---
id: 2026-08-02-multi-source-uri-routing
title: 多源安装语法的统一 URI 路由模式
category: coding-pattern
nature: technique
created_at: 2026-08-02T01:34:00
updated_at: 2026-08-02T01:34:00
tags: [uri-routing, opkg-style, multi-source, cli-parser]
keywords: [openpackage, uri-scheme, dispatch, path-existence, registry]
problem_patterns: [CLI 需要支持多种安装源且用户认知分散]
source_sessions: [unknown]
project: gleanchwah
severity: medium
quality_score: 78
hit_count: 0
last_hit_at: null
low_quality_hit_count: 0
tier: A
related_experiences: []
---

# 多源安装语法的统一 URI 路由模式

## Scenario

CLI 工具需要支持从多个来源安装/加载资源：

- 远程 registry（如 GitHub/Gitee 上的索引）
- 本地目录（开发者调试自己的技能）
- 本地 zip（打包发布）
- 已知的命名简写（与 registry 中条目同名）

如果让用户为每种来源记忆不同的子命令（如 `install-remote`、`install-local`、`install-zip`），UX 很差；如果全部硬塞到 `install <path>` 又无法表达来源。

## Key Signals

- 用户问"我本地有一个 zip 怎么装？"
- 多个独立子命令挤占 CLI 帮助文档空间
- 用户错误地用 `install ./local-path` 期望自动识别远程失败

## Essence

**统一 URI 语法 + 特征检测分发**：用类 URL 的前缀语法显式表达来源意图，其他情况用路径/扩展名检测隐式路由。借鉴 opkg（OpenWrt 包管理器）的 `opkg-style` 命名约定。

路由优先级（**先看语法、再看特征、最后退化**）：

1. **显式前缀** → 远程 registry（`openpackage://`、`npm://`、`pip://`）
2. **本地路径存在** → 看是目录还是 `.zip`/`.tar.gz` 文件
3. **纯名字** → 退化到远程 registry（兼容老用户）

## Approach

```python
def install(self, target: str) -> InstallResult:
    # 1. URI 前缀检测
    if target.startswith("openpackage://"):
        return self._install_from_registry(target[len("openpackage://"):])

    # 2. 本地路径检测
    path = Path(target)
    if path.exists():
        if path.is_dir():
            return self._install_local_dir(path)
        if path.suffix.lower() == ".zip":
            return self._install_local_zip(path)
        return InstallResult(success=False, message=f"不支持的格式: {path.suffix}")

    # 3. 纯名字 → 远程
    return self._install_from_registry(target)
```

**设计要点**：
- **前缀须可注册**：未来可扩展 `npm://`、`git+https://` 等
- **特征检测不可过度启发**：仅看存在性和扩展名，不做内容嗅探
- **退化路径必须有明确错误信息**：纯名字未找到时报"registry 中未找到"，便于用户切换到显式 URI
- **统一返回结构**：无论哪条路由都返回相同 dataclass，便于上层 CLI 统一处理

## Faster Next Time

- **借鉴成熟工具的命名约定**：opkg、pip（VCS 支持）、npm（scoped packages）都有可借鉴的语法
- **不要让用户思考**：纯名字能工作时不要要求 URI 前缀；显式 URI 仅在歧义时必需
- **CLI 帮助文档优先展示语法**：第一行就是 `gleanchwah skill install <openpackage://name|path|name>`，让用户一眼看到支持的形式
- **测试矩阵覆盖所有路由**：为每个分支写至少 1 个单元测试，防止重构时回归

## Applicability Boundaries

**适用**：
- CLI 工具需要从多个异构来源加载资源
- 来源语义有显著差异（远程 vs 本地、解压 vs 下载）
- 用户既可能用正式路径，也可能用临时路径

**不适用**：
- 只有单一来源（直接做）
- 来源差异仅是协议（HTTP/HTTPS/FTP），用更底层客户端处理即可
- 资源本身在多种来源下语义不同（应让用户显式选择子命令）

## Evidence or Examples

**实现位置**：`gleanchwah/skills/manager.py` 的 `install()` 方法（约 15 行核心逻辑）

**支持的语法**：

```bash
gleanchwah skill install openpackage://data-analysis    # 远程 registry
gleanchwah skill install ./my-skill/                   # 本地目录
gleanchwah skill install my-skill.zip                  # 本地 zip
gleanchwah skill install data-analysis                 # 纯名字 → 退化到远程
gleanchwah skill install --force openpackage://xxx     # 强制覆盖
```

**测试覆盖**（`tests/test_skill_manager.py`）：
- `TestOpkgStyle.test_opkg_prefix_triggers_registry`
- `TestInstallLocalDir.test_install_local_dir`
- `TestInstallLocalDir.test_install_nonexistent_path_treats_as_registry`

**用户视角收益**：一个 `install` 子命令支持 4 种场景，README 中只需 1 个示例块而非 4 个。