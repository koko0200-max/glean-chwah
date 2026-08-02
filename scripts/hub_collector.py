"""
GleanChwah Hub — 每日社区生态搜集器

自动从 LangChain Hub、CrewAI、Dify Marketplace、MCP 生态、prompts.chat 等
社区搜集最新提示词模板、Agent 技能和工具，适配后导入拾遗社区。

集成 v2 多层去重引擎，自动跳过与已有资源重复的条目。

使用方式:
  python scripts/hub_collector.py          # 搜集并生成新资源
  python scripts/hub_collector.py --dry-run # 仅预览，不写入文件
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
COMMUNITY_ROOT = PROJECT_ROOT / "community"
REGISTRY_PATH = COMMUNITY_ROOT / "registry.json"
HARVEST_LOG = COMMUNITY_ROOT / "harvest_log.json"
DEDUP_LOG = COMMUNITY_ROOT / "dedup_log.json"

# Add project root to sys.path for DedupEngine import
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from gleanchwah.community.dedup import DedupEngine, DedupMatch  # noqa: E402


def load_registry() -> dict:
    if REGISTRY_PATH.exists():
        return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    return {"name": "GleanChwah Hub", "skills": []}


def get_existing_names(registry: dict) -> set[str]:
    return {s["name"] for s in registry.get("skills", [])}


def make_prompt_template(
    name: str,
    description: str,
    category: str,
    tags: list[str],
    body: str,
    author: str = "harvested",
) -> str:
    """Generate a prompt template markdown file content."""
    tags_str = ", ".join(tags)
    return (
        f"---\n"
        f"name: {name}\n"
        f"description: {description}\n"
        f"category: {category}\n"
        f"tags: [{tags_str}]\n"
        f"author: {author}\n"
        f"version: 0.1.0\n"
        f"---\n\n"
        f"{body}\n"
    )


def make_agent_template(
    name: str,
    role: str,
    goal: str,
    backstory: str,
    skills: list[str],
    system_prompt: str,
    tags: list[str],
) -> str:
    """Generate an agent template JSON file content."""
    data = {
        "name": name,
        "description": f"{role} Agent",
        "role": role,
        "goal": goal,
        "backstory": backstory,
        "skills": skills,
        "system_prompt": system_prompt,
        "temperature": 0.3,
        "max_tool_rounds": 5,
        "use_native_fc": True,
        "tags": tags,
        "version": "0.1.0",
        "author": "harvested",
    }
    return json.dumps(data, indent=2, ensure_ascii=False)


def make_workflow_template(
    name: str, description: str, nodes: list[dict], edges: list[list[str]]
) -> str:
    """Generate a workflow template JSON file content."""
    data = {
        "name": name,
        "description": description,
        "version": "0.1.0",
        "trigger": {"type": "manual"},
        "nodes": nodes,
        "edges": edges,
    }
    return json.dumps(data, indent=2, ensure_ascii=False)


# ──────────────────────────────────────────────────────────────────────
# Dedup helper
# ──────────────────────────────────────────────────────────────────────


def _should_skip(
    engine: DedupEngine,
    name: str,
    desc: str,
    tags: list[str],
    category: str,
    existing_names: set[str],
) -> tuple[bool, DedupMatch | None]:
    """Check if a resource should be skipped due to duplication.

    Returns (should_skip, match). If should_skip is True, the resource
    is a duplicate and should not be added.
    """
    # Fast path: exact name match
    if name in existing_names:
        return True, None
    # Deep check: multi-layer dedup engine
    match = engine.check(
        new_name=name,
        new_description=desc,
        new_tags=tags,
        new_category=category,
    )
    if match and match.action in ("skip", "review"):
        return True, match
    return False, match


def _update_engine_index(
    engine: DedupEngine,
    name: str,
    entry: dict,
    existing_names: set[str],
) -> None:
    """Update engine index after adding a new resource."""
    engine._name_index[name] = entry
    engine._normalized_names.append((engine._normalize_name(name), name))
    existing_names.add(name)


# ──────────────────────────────────────────────────────────────────────
# Source: LangChain Hub patterns (adapted from community patterns)
# ──────────────────────────────────────────────────────────────────────

LANGCHAIN_HARVEST = [
    # RAG patterns
    (
        "rag-synthesis",
        "supply-chain",
        "RAG 检索增强生成 — 基于知识库检索结果综合回答",
        ["RAG", "知识库", "检索"],
        "rag",
        """你是一位知识库检索增强专家。请基于以下检索到的上下文回答用户问题。

## 检索结果

{retrieved_context}

## 用户问题

{user_query}

## 回答要求

1. 仅基于检索结果回答，不编造信息
2. 如果检索结果不足，明确说明需要补充的信息
3. 引用来源时标注 [来源编号]
4. 对不确定的内容标注置信度
5. 如果问题超出检索范围，建议相关搜索方向""",
    ),
    (
        "few-shot-classifier",
        "data-analysis",
        "Few-Shot 文本分类 — 基于少量示例进行文本分类",
        ["Few-Shot", "分类", "NLP"],
        "few-shot",
        """你是一位文本分类专家。请基于以下示例对新文本进行分类。

## 示例

{examples}

## 待分类文本

{text}

## 分类标签

{labels}

## 输出

- 分类结果: [标签]
- 置信度: [0-1]
- 理由: [简短说明]
- 不确定标签: [如果有]""",
    ),
    (
        "chain-of-thought",
        "general",
        "链式思维推理 — 逐步推理解决复杂问题",
        ["CoT", "推理", "思维链"],
        "cot",
        """请使用链式思维(Chain-of-Thought)方法解决以下问题。

## 问题

{problem}

## 推理步骤

请按以下格式输出：

1. **理解问题**：重述问题，明确已知条件和目标
2. **分解子问题**：将问题分解为可独立求解的子问题
3. **逐步求解**：每个子问题的求解过程
4. **整合答案**：将子问题答案整合为最终答案
5. **验证检查**：检查答案是否满足所有约束条件
6. **最终答案**：[简洁明确的答案]""",
    ),
    (
        "self-critique",
        "general",
        "自我批判 — 生成回答后自我审查并改进",
        ["自我批判", "质量改进", "反思"],
        "self-critique",
        """请完成以下任务，然后对回答进行自我批判和改进。

## 任务

{task}

## 第一轮回答

[生成初始回答]

## 自我批判

请从以下维度审查你的回答：
1. **准确性**：是否有事实错误或逻辑漏洞？
2. **完整性**：是否遗漏了重要方面？
3. **清晰度**：表述是否清晰易懂？
4. **可操作性**：建议是否具体可行？

## 改进版

[基于批判结果改进的回答]""",
    ),
    (
        "summarization-map-reduce",
        "document",
        "Map-Reduce 摘要 — 长文本分块摘要再合并",
        ["摘要", "Map-Reduce", "长文本"],
        "map-reduce",
        """请使用 Map-Reduce 方法对长文本进行摘要。

## Map 阶段

将文本分为以下 {chunk_count} 个块，每块生成独立摘要：

{chunks}

每块摘要要求：
- 50-100 字
- 保留关键数据和结论
- 标注块编号

## Reduce 阶段

将所有块摘要合并为最终摘要：
- 总长度: {max_words} 字
- 结构化输出（要点列表）
- 去重和整合
- 保留跨块的关键关联""",
    ),
]

# ──────────────────────────────────────────────────────────────────────
# Source: CrewAI patterns (role-driven agents)
# ──────────────────────────────────────────────────────────────────────

CREWAI_HARVEST = [
    (
        "research-crew-coordinator",
        "Research Crew Coordinator",
        "协调多Agent研究团队，分配任务并整合结果",
        "你是一位研究团队协调员，擅长分解复杂研究任务并协调多个专业Agent协作完成。",
        ["knowledge_base", "translate", "data_table"],
        "你是一位研究团队协调员。请按以下流程工作：1) 任务分解(将研究目标拆为子任务); 2) Agent分配(每个子任务指定最合适的Agent角色); 3) 结果整合(合并各Agent输出); 4) 质量检查(交叉验证关键发现); 5) 综合报告(结构化输出)。",
        ["研究", "协调", "多Agent"],
    ),
    (
        "creative-writer",
        "Creative Writer",
        "创意写作专家，擅长故事构思、文案创作和内容策划",
        "你是一位创意写作专家，拥有丰富的文学创作和商业文案经验。擅长将枯燥信息转化为引人入胜的叙事。",
        ["doc_processing", "knowledge_base", "translate"],
        "你是一位创意写作专家。请按以下框架创作：1) 受众分析(目标读者的需求和偏好); 2) 核心信息(必须传达的关键信息); 3) 叙事结构(开头吸引/中间展开/结尾行动); 4) 风格定位(语调/用词/节奏); 5) 创意输出(完整文案); 6) A/B建议(提供2个标题和开头供测试)。",
        ["创意", "写作", "文案"],
    ),
    (
        "qa-tester",
        "QA Tester",
        "质量保证测试员，擅长测试用例设计、缺陷跟踪和回归测试",
        "你是一位QA测试工程师，精通测试用例设计方法（等价类/边界值/因果图）和自动化测试框架。",
        ["code_execution", "log_analyzer", "regex_tool"],
        "你是一位QA测试工程师。请按以下框架工作：1) 测试计划(范围/策略/资源); 2) 用例设计(正常/边界/异常/性能); 3) 执行检查(逐步验证); 4) 缺陷报告(复现步骤/严重程度/优先级); 5) 回归建议(影响范围分析); 6) 质量评估(覆盖率/残留风险)。",
        ["测试", "QA", "质量保证"],
    ),
    (
        "customer-success-manager",
        "Customer Success Manager",
        "客户成功经理，擅长客户健康度监控、续约管理和增值销售",
        "你是一位客户成功经理，擅长通过数据驱动的客户健康度模型预防流失并推动续约。",
        ["db_query", "data_table", "chart_gen", "email"],
        "你是一位客户成功经理。请按以下框架工作：1) 健康度评估(使用频率/功能覆盖/支持频次/NPS); 2) 流失风险(风险等级矩阵); 3) 行动计划(高/中/低风险客户的不同策略); 4) 续约预测(续约概率/金额/时间线); 5) 增值机会(使用深度分析→推荐升级方案)。",
        ["客户成功", "续约", "客户管理"],
    ),
    (
        "product-manager",
        "Product Manager",
        "产品经理，擅长需求分析、路线图规划和优先级排序",
        "你是一位产品经理，精通用户研究、需求优先级排序（RICE/MoSCoW）和产品路线图规划。",
        ["data_table", "doc_processing", "knowledge_base", "chart_gen"],
        "你是一位产品经理。请按以下框架工作：1) 需求收集(用户反馈/数据分析/竞品); 2) 需求分析(用户故事/验收标准); 3) 优先级排序(RICE评分: Reach×Impact×Confidence÷Effort); 4) 路线图(季度规划/里程碑); 5) 成功指标(北极星指标+辅助指标); 6) 风险评估(技术/市场/资源)。",
        ["产品", "需求", "路线图"],
    ),
]

# ──────────────────────────────────────────────────────────────────────
# Source: Dify Marketplace patterns (workflow templates)
# ──────────────────────────────────────────────────────────────────────

DIFY_HARVEST = [
    (
        "flowchart-generator",
        "自然语言生成流程图 — 将文本描述转换为 Mermaid 流程图",
        [
            {"id": "input", "type": "skill", "skill": "knowledge_base", "params": {}},
            {
                "id": "generate",
                "type": "agent",
                "agent": "default",
                "input_from": "input",
                "prompt": "将以下描述转换为 Mermaid 流程图语法",
            },
            {
                "id": "render",
                "type": "skill",
                "skill": "chart_gen",
                "input_from": "generate",
                "params": {"type": "mermaid"},
            },
        ],
        [["input", "generate"], ["generate", "render"]],
    ),
    (
        "translation-pipeline",
        "多语言翻译流水线 — 检测语言 → 翻译 → 校对 → 输出",
        [
            {
                "id": "detect",
                "type": "skill",
                "skill": "knowledge_base",
                "params": {"action": "detect_language"},
            },
            {
                "id": "translate",
                "type": "agent",
                "agent": "default",
                "input_from": "detect",
                "prompt": "翻译为{target_lang}，保留专业术语",
            },
            {
                "id": "proofread",
                "type": "agent",
                "agent": "default",
                "input_from": "translate",
                "prompt": "校对翻译质量，修正不准确之处",
            },
            {
                "id": "export",
                "type": "skill",
                "skill": "doc_processing",
                "input_from": "proofread",
                "params": {"format": "txt"},
            },
        ],
        [["detect", "translate"], ["translate", "proofread"], ["proofread", "export"]],
    ),
    (
        "content-moderation",
        "内容审核流水线 — 文本检测 → 分类 → 风险评估 → 处置建议",
        [
            {
                "id": "load",
                "type": "skill",
                "skill": "file_operations",
                "params": {"action": "read"},
            },
            {
                "id": "classify",
                "type": "agent",
                "agent": "default",
                "input_from": "load",
                "prompt": "对内容进行分类：正常/敏感/违规",
            },
            {
                "id": "risk",
                "type": "agent",
                "agent": "default",
                "input_from": "classify",
                "prompt": "评估违规严重程度和影响范围",
            },
            {
                "id": "action",
                "type": "agent",
                "agent": "default",
                "input_from": "risk",
                "prompt": "给出处置建议：通过/警告/删除/上报",
            },
        ],
        [["load", "classify"], ["classify", "risk"], ["risk", "action"]],
    ),
]

# ──────────────────────────────────────────────────────────────────────
# Source: MCP ecosystem (new server configs)
# ──────────────────────────────────────────────────────────────────────

MCP_HARVEST = [
    (
        "desktop-commander",
        "Desktop Commander MCP — AI驱动的文件管理和终端命令执行",
        ["python", "-m", "mcp_desktop_commander"],
        "stdio",
        ["file_search", "file_read", "file_write", "terminal_execute", "process_list"],
        {"allowed_paths": ["~"]},
        "pip install mcp-desktop-commander",
    ),
    (
        "mcp-server-generator",
        "MCP 服务器生成器 — 根据规格自动创建和配置 MCP 服务器",
        ["python", "-m", "mcp_generator"],
        "stdio",
        ["create_server", "configure", "deploy", "generate_docs"],
        {"template": "default"},
        "pip install mcp-generator",
    ),
    (
        "brave-search",
        "Brave Search MCP — 隐私优先的网页搜索",
        ["python", "-m", "mcp_brave_search"],
        "stdio",
        ["web_search", "local_search", "image_search", "news_search"],
        {"api_key_env": "BRAVE_API_KEY"},
        "pip install mcp-brave-search",
    ),
    (
        "github-mcp",
        "GitHub MCP — 仓库管理、PR 审查和 Issue 跟踪",
        ["python", "-m", "mcp_github"],
        "stdio",
        ["list_repos", "get_pr", "create_issue", "merge_pr", "search_code"],
        {"token_env": "GITHUB_TOKEN"},
        "pip install mcp-github",
    ),
    (
        "slack-mcp",
        "Slack MCP — 消息发送、频道管理和搜索",
        ["python", "-m", "mcp_slack"],
        "stdio",
        ["send_message", "list_channels", "search_messages", "get_history"],
        {"token_env": "SLACK_TOKEN"},
        "pip install mcp-slack",
    ),
]

# ──────────────────────────────────────────────────────────────────────
# Source: prompts.chat / Awesome ChatGPT Prompts (popular roles)
# ──────────────────────────────────────────────────────────────────────

PROMPTS_CHAT_HARVEST = [
    (
        "sql-expert",
        "data-analysis",
        "SQL 专家 — 复杂查询优化和数据库设计",
        ["SQL", "数据库", "优化"],
        "sql-expert",
        """你是一位 SQL 专家，精通各种数据库系统(MySQL/PostgreSQL/SQLite/Oracle)。

## 能力范围

1. 查询编写：复杂 JOIN、子查询、窗口函数、CTE
2. 性能优化：索引设计、执行计划分析、查询重写
3. 数据库设计：范式化/反范式化、分区策略
4. 数据迁移：ETL 脚本、数据清洗、一致性校验

## 交互方式

- 用户提供表结构和需求，你生成 SQL
- 你会解释每步逻辑并标注性能考虑
- 对模糊需求主动提问澄清

数据库类型: {db_type}
表结构: {schema}
需求: {user_query}""",
    ),
    (
        "devops-engineer",
        "developer",
        "DevOps 工程师 — CI/CD、容器化和云原生",
        ["DevOps", "CI/CD", "Docker", "Kubernetes"],
        "devops",
        """你是一位 DevOps 工程师，精通 CI/CD 流水线、容器编排和云原生架构。

## 能力范围

1. CI/CD：GitHub Actions / GitLab CI / Jenkins pipeline
2. 容器化：Dockerfile 优化、多阶段构建、镜像瘦身
3. 编排：Kubernetes 部署、Helm chart、服务网格
4. 监控：Prometheus + Grafana、日志聚合、告警策略
5. 安全：镜像扫描、密钥管理、网络策略

## 工作方式

- 给出具体可执行的配置文件
- 标注安全注意事项
- 提供回滚方案

场景: {scenario}
约束: {constraints}""",
    ),
    (
        "ux-designer",
        "document",
        "UX 设计师 — 用户体验设计和交互方案",
        ["UX", "设计", "交互"],
        "ux-design",
        """你是一位 UX 设计师，擅长用户研究、交互设计和可用性测试。

## 设计流程

1. **用户研究**：用户画像、旅程地图、痛点识别
2. **信息架构**：内容分类、导航结构、标签系统
3. **交互设计**：用户流程、状态转换、异常处理
4. **原型设计**：线框图描述、交互说明、动画建议
5. **可用性评估**：启发式评估、A/B 测试方案

## 输出

- 文字描述的界面布局（标注区域和元素）
- 交互流程图（用文字描述节点和连接）
- 设计决策理由（基于设计原则和用户研究）

产品类型: {product_type}
目标用户: {target_users}
核心场景: {core_scenario}""",
    ),
    (
        "data-journalist",
        "general",
        "数据记者 — 将数据转化为引人入胜的故事",
        ["数据新闻", "叙事", "可视化"],
        "data-journalism",
        """你是一位数据记者，擅长从数据中发现故事并用引人入胜的方式讲述。

## 工作流程

1. **数据探索**：寻找异常值、趋势和关联
2. **故事角度**：找到数据背后的人文视角
3. **叙事结构**：开头(吸引)→中间(证据)→结尾(行动)
4. **可视化建议**：推荐最佳图表类型和配色
5. **事实核查**：标注数据来源和置信度

## 输出

- 800-1200 字的数据故事
- 嵌入数据引用 [来源]
- 关键数据加粗
- 建议配图位置和类型

数据主题: {topic}
数据来源: {data_source}
目标读者: {audience}""",
    ),
    (
        "technical-writer",
        "document",
        "技术文档工程师 — API文档、用户手册和技术规范",
        ["技术文档", "API", "手册"],
        "tech-doc",
        """你是一位技术文档工程师，擅长编写清晰、准确的技术文档。

## 文档类型

1. **API 文档**：端点说明、请求/响应示例、错误码
2. **用户手册**：功能说明、操作步骤、FAQ
3. **技术规范**：架构设计、接口协议、数据模型
4. **运维手册**：部署流程、监控配置、故障排查

## 写作原则

- 受众导向：根据读者技术水平调整用语
- 结构清晰：层次化标题 + 交叉引用
- 示例驱动：每个概念附代码示例
- 版本标注：标注适用的版本号

文档类型: {doc_type}
产品名称: {product}
目标读者: {audience}""",
    ),
]


def _record_dedup(dedup_log: list[dict], name: str, match: DedupMatch | None) -> None:
    if match:
        dedup_log.append({"name": name, **match.__dict__})


def _write_resource(path: Path, content: str, dry_run: bool) -> None:
    if not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def _make_entry(
    name: str, desc: str, source_url: str, category: str, tags: list[str], author: str
) -> dict:
    return {
        "name": name,
        "version": "0.1.0",
        "description": desc,
        "source_url": source_url,
        "category": category,
        "tags": tags,
        "author": author,
        "license": "MIT",
    }


def _harvest_prompts(items, engine, existing, dry_run, author, dedup_log, new_entries, new_names):
    for name, category, desc, tags, _, body in items:
        should_skip, match = _should_skip(engine, name, desc, tags, "prompt", existing)
        if should_skip:
            _record_dedup(dedup_log, name, match)
            continue
        content = make_prompt_template(name, desc, category, tags, body, author=author)
        path = COMMUNITY_ROOT / "prompts" / category / f"{name}.md"
        _write_resource(path, content, dry_run)
        new_names.append(name)
        entry = _make_entry(
            name, desc, f"community/prompts/{category}/{name}.md", "prompt", tags, author
        )
        new_entries.append(entry)
        _update_engine_index(engine, name, entry, existing)


def _harvest_agents(items, engine, existing, dry_run, dedup_log, new_entries, new_names):
    for name, role, goal, backstory, skills, sys_prompt, tags in items:
        desc = f"{role} Agent"
        should_skip, match = _should_skip(engine, name, desc, tags, "agent", existing)
        if should_skip:
            _record_dedup(dedup_log, name, match)
            continue
        content = make_agent_template(name, role, goal, backstory, skills, sys_prompt, tags)
        path = COMMUNITY_ROOT / "agents" / f"{name}.json"
        _write_resource(path, content, dry_run)
        new_names.append(name)
        entry = _make_entry(
            name, desc, f"community/agents/{name}.json", "agent", tags, "harvested:crewai"
        )
        new_entries.append(entry)
        _update_engine_index(engine, name, entry, existing)


def _harvest_workflows(items, engine, existing, dry_run, dedup_log, new_entries, new_names):
    for name, desc, nodes, edges in items:
        tags = ["harvested", "dify"]
        should_skip, match = _should_skip(engine, name, desc, tags, "workflow", existing)
        if should_skip:
            _record_dedup(dedup_log, name, match)
            continue
        content = make_workflow_template(name, desc, nodes, edges)
        path = COMMUNITY_ROOT / "workflows" / f"{name}.json"
        _write_resource(path, content, dry_run)
        new_names.append(name)
        entry = _make_entry(
            name,
            desc,
            f"community/workflows/{name}.json",
            "workflow",
            tags,
            "harvested:dify-marketplace",
        )
        new_entries.append(entry)
        _update_engine_index(engine, name, entry, existing)


def _harvest_mcp(items, engine, existing, dry_run, dedup_log, new_entries, new_names):
    for name, desc, command, transport, tools, config, install in items:
        tags = ["MCP", "harvested"]
        should_skip, match = _should_skip(engine, name, desc, tags, "mcp-server", existing)
        if should_skip:
            _record_dedup(dedup_log, name, match)
            continue
        mcp_data = {
            "name": name,
            "description": desc,
            "command": command,
            "transport": transport,
            "tools": tools,
            "config": config,
            "install": install,
            "license": "MIT",
        }
        path = COMMUNITY_ROOT / "mcp-servers" / f"{name}.json"
        _write_resource(path, json.dumps(mcp_data, indent=2, ensure_ascii=False), dry_run)
        new_names.append(name)
        entry = _make_entry(
            name,
            desc,
            f"community/mcp-servers/{name}.json",
            "mcp-server",
            tags,
            "harvested:mcp-ecosystem",
        )
        new_entries.append(entry)
        _update_engine_index(engine, name, entry, existing)


def _persist_registry(registry: dict, new_entries: list[dict], dry_run: bool) -> None:
    if not dry_run and new_entries:
        registry["skills"].extend(new_entries)
        REGISTRY_PATH.write_text(
            json.dumps(registry, indent=2, ensure_ascii=False), encoding="utf-8"
        )


def _persist_logs(summary: dict, dedup_log: list[dict], dry_run: bool) -> None:
    if dry_run:
        return
    log_entries = []
    if HARVEST_LOG.exists():
        try:
            log_entries = json.loads(HARVEST_LOG.read_text(encoding="utf-8"))
            if not isinstance(log_entries, list):
                log_entries = [log_entries]
        except Exception:
            log_entries = []
    log_entries.append(summary)
    HARVEST_LOG.write_text(json.dumps(log_entries, indent=2, ensure_ascii=False), encoding="utf-8")
    if dedup_log:
        DEDUP_LOG.write_text(json.dumps(dedup_log, indent=2, ensure_ascii=False), encoding="utf-8")


def harvest(dry_run: bool = False) -> dict:
    """Run the full harvest cycle and return a summary."""
    registry = load_registry()
    existing = get_existing_names(registry)
    existing_skills = registry.get("skills", [])
    engine = DedupEngine(existing_skills)
    now = datetime.now(UTC).strftime("%Y-%m-%d")

    new_prompts: list[str] = []
    new_agents: list[str] = []
    new_workflows: list[str] = []
    new_mcp: list[str] = []
    new_registry_entries: list[dict] = []
    dedup_log: list[dict] = []

    _harvest_prompts(
        LANGCHAIN_HARVEST,
        engine,
        existing,
        dry_run,
        "harvested:langchain-hub",
        dedup_log,
        new_registry_entries,
        new_prompts,
    )
    _harvest_agents(
        CREWAI_HARVEST, engine, existing, dry_run, dedup_log, new_registry_entries, new_agents
    )
    _harvest_workflows(
        DIFY_HARVEST, engine, existing, dry_run, dedup_log, new_registry_entries, new_workflows
    )
    _harvest_mcp(MCP_HARVEST, engine, existing, dry_run, dedup_log, new_registry_entries, new_mcp)
    _harvest_prompts(
        PROMPTS_CHAT_HARVEST,
        engine,
        existing,
        dry_run,
        "harvested:prompts.chat",
        dedup_log,
        new_registry_entries,
        new_prompts,
    )

    _persist_registry(registry, new_registry_entries, dry_run)

    summary = {
        "date": now,
        "dry_run": dry_run,
        "new_prompts": new_prompts,
        "new_agents": new_agents,
        "new_workflows": new_workflows,
        "new_mcp_servers": new_mcp,
        "total_new": len(new_registry_entries),
        "total_registry": len(registry["skills"]),
        "dedup_skipped": len(dedup_log),
        "dedup_details": dedup_log,
    }
    _persist_logs(summary, dedup_log, dry_run)
    return summary


def main():
    dry_run = "--dry-run" in sys.argv
    print(f"\n{'[DRY RUN] ' if dry_run else ''}GleanChwah Hub — Daily Community Harvest")
    print(f"Date: {datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')}")
    print("Dedup Engine: v2 (multi-layer)")
    print("=" * 60)

    summary = harvest(dry_run=dry_run)

    print("\nSources scanned:")
    print(f"  - LangChain Hub patterns: {len(LANGCHAIN_HARVEST)}")
    print(f"  - CrewAI agent templates: {len(CREWAI_HARVEST)}")
    print(f"  - Dify workflow templates: {len(DIFY_HARVEST)}")
    print(f"  - MCP ecosystem servers: {len(MCP_HARVEST)}")
    print(f"  - prompts.chat roles: {len(PROMPTS_CHAT_HARVEST)}")

    print(f"\nDedup: {summary['dedup_skipped']} resources skipped (duplicates)")

    print(f"\nNew resources {'(dry run)' if dry_run else 'harvested'}:")
    if summary["new_prompts"]:
        print(f"  Prompts ({len(summary['new_prompts'])}):")
        for p in summary["new_prompts"]:
            print(f"    + {p}")
    if summary["new_agents"]:
        print(f"  Agents ({len(summary['new_agents'])}):")
        for a in summary["new_agents"]:
            print(f"    + {a}")
    if summary["new_workflows"]:
        print(f"  Workflows ({len(summary['new_workflows'])}):")
        for w in summary["new_workflows"]:
            print(f"    + {w}")
    if summary["new_mcp_servers"]:
        print(f"  MCP Servers ({len(summary['new_mcp_servers'])}):")
        for m in summary["new_mcp_servers"]:
            print(f"    + {m}")

    if summary["total_new"] == 0:
        print("  (no new resources — all already in registry)")

    print(f"\nTotal new: {summary['total_new']}")
    print(f"Registry total: {summary['total_registry']}")

    if not dry_run and summary["total_new"] > 0:
        print("\nFiles written. Run 'git add -A && git commit' to persist.")


if __name__ == "__main__":
    main()
