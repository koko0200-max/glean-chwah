# 技能系统

## 概览

拾遗的技能系统是 Agent 的能力来源。每个技能是一个独立的 Python 模块，暴露 `skill_meta` 元数据和 `execute()` 异步入口。

## 技能管理

### 列出已安装技能

```bash
gleanchwah skill list              # 已安装技能
gleanchwah skill list -c data      # 按分类过滤
gleanchwah skills                  # 运行时技能（含状态/使用次数）
```

### 搜索技能

```bash
gleanchwah skill search "数据分析"  # 搜索 registry + 本地
gleanchwah skill search "数据分析" --local  # 仅搜索本地
```

### 安装技能

```bash
# opkg-style（从 registry）
gleanchwah skill install openpackage://essentials

# 本地目录
gleanchwah skill install /path/to/skill-dir

# 本地 zip
gleanchwah skill install ./skill.zip

# 强制覆盖
gleanchwah skill install openpackage://essentials --force
```

### 技能包

技能包是一次安装多个关联技能的集合：

```bash
gleanchwah skill pack list                    # 列出可用技能包
gleanchwah skill pack install data-analysis-pack  # 安装技能包
```

内置技能包：
- `data-analysis-pack` — 数据分析全套装
- `developer-pack` — 开发辅助全套装
- `finance-pack` — 金融风控全套装
- `hr-pack` — 人力资源全套装
- `legal-pack` — 法务合规全套装
- `market-research-pack` — 市场调研全套装
- `supply-chain-pack` — 供应链管理全套装
- `ecommerce-pack` — 电商运营全套装

### 创建新技能

```bash
gleanchwah skill init my-skill --category data --description "我的技能"
```

生成骨架：
```
my-skill/
├── skill.py          # 技能入口
├── SKILL.md          # 技能文档
├── plugin.json       # 元数据
└── tests/test_skill.py  # 测试
```

### 更新与卸载

```bash
gleanchwah skill update --all       # 更新所有
gleanchwah skill update my-skill    # 更新指定
gleanchwah skill uninstall my-skill # 卸载
```

## 技能自动发现

拾遗会自动扫描以下目录的技能模块：

1. `gleanchwah/skills/builtin/` — 内置技能
2. `gleanchwah/skills/crystallized/` — 学习循环结晶
3. `~/.gleanchwah/skills/community/` — 社区安装

无需手动注册，放入目录即可被发现。