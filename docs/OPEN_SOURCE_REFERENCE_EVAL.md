# GleanChwah 外部开源项目参考性 / 可移植性评估

> 来源：用户提供的 15 篇微信公众号文章 + MinerU（OpenDataLab）调研。
> 方法：WebFetch 逐篇抓取正文，3 路并行子代理结构化提取项目画像，统一按 GleanChwah 标尺评估。
> 评估标尺（GleanChwah v0.5.0）：Python AI-Agent 框架，双环自进化（L0 觅食→L1 沙箱结晶→L2 合并回滚 LineageAudit）、插件系统、RAG、学习循环、FastAPI + React/Electron 桌面端、计划集成 MinerU、意图路由/多 agent 编排。
> 评级：可参考性 = 架构/设计思路能否借鉴；可移植性 = 代码能否集成进 Python 框架（语言/协议兼容性，AGPL 等传染性协议风险单列）。

---

## 一、项目—来源映射（可追溯）

| 文章 URL（简写） | 对应项目 |
|---|---|
| uh66xy8 | WorkBuddy + academic-research-skills (ARS) |
| Ee1zgSW | nanobot（港大 HKUDS） |
| mCvQAOo | Symphony（OpenAI） |
| KcoYDRx | OpenSpace（自进化 Agent 运行时・概念文，无仓库） |
| x56vrZJ | Hyper Extract（超图 RAG 引擎） |
| lh37xxo | MiroFish（多智能体社会仿真） |
| ybxrkX0 | bb-browser / BadBoy Browser（浏览器即 API） |
| FEo-wFM | GitHub 周榜 10 项：code-review-graph / hallmark / kimi-code / jcode / pi·pi-web / ui-skills / OmniRoute / worldmonitor / DeepTutor / lingbot-map |
| 4AaN07A | ECC（Agent Harness OS） |
| DNDOoHN | Pi + pi-computer-use（桌面自动化） |
| rXp399W | Firecrawl（网页搜索/抓取 API） |
| 8yQnWX | Vermes 2.3.5（自学习自进化 Agent） |
| dQ05H2 | 「知识库进化论」观点综述（无仓库） |
| 3dnKdx | Project N.O.M.A.D（离线知识生存库） |
| MinerU | MinerU（OpenDataLab 文档解析引擎） |

---

## 二、优先级分层总览

### 🟢 第一梯队：高参考性 + 高/中可移植（建议优先吸收）

| 项目 | 定位 | 协议 | 为什么对 GleanChwah 有价值 | 移植方式 |
|---|---|---|---|---|
| **Hyper Extract** | 超图（Hypergraph）替代文本切片的 RAG 引擎 | Apache-2.0 | 正好补强计划中的 RAG/文档解析层；超图保留 N 元关系，优于扁平切分 | 纯 Python，可 `pip` 依赖或参考其超图检索实现直接合入 |
| **code-review-graph** | 本地代码图谱，让 Agent 只读该读的代码 | MIT | 「先建图再精准喂上下文」思路可直接降本提速，呼应学习循环 | 纯 Python + Tree-sitter + SQLite，可直接作为依赖做代码检索/上下文裁剪 |
| **MinerU** | PDF/Office/图片/网页 → LLM-Ready Markdown/JSON | 主代码已转 Apache2 风格许可（模型层仍含 AGPL） | GleanChwah 计划直接集成的文档解析组件，定位高度契合 | 以独立进程 / MCP Server / REST 调用（**隔离 AGPL 模型权重**，不静态链接） |
| **nanobot** | 超轻量自托管个人 Agent（港大） | MIT | 小核心 + 渠道 + 工具/MCP/记忆 架构与双环自进化高度同构；可借鉴 agent loop、微信/飞书渠道接入 | 参考实现重写（Python）；渠道/MCP/记忆设计可直接映射 |
| **OmniRoute** | 免费 AI 网关，290+ 提供商统一端点 + 自动回退 | MIT | 与「意图路由/多模型编排」高度相关 | 参考其路由+故障转移逻辑自实现，或经 HTTP 调其网关 |
| **ECC** | Agent Harness 操作系统（技能/本能/记忆/安全分层） | MIT | 技能分层、记忆优化、安全门禁与插件系统/学习循环理念重合 | 概念映射到 Python 插件系统；代码需重写（Node） |
| **Vermes** | 自学习自进化 Agent（聚类→技能抽取→路由） | 未明（合入前须确权） | 与双环自进化（L1 结晶/L2 LineageAudit）同构 | 纯 Python 易移植；协议确权后参考其技能抽取/Lineage 思路 |

### 🟡 第二梯队：思路可借鉴，代码需重写/桥接

| 项目 | 定位 | 协议 | 借鉴点 | 移植注意 |
|---|---|---|---|---|
| **Symphony** | 语言无关的 Agent 编排规范 + 参考实现 | 待确认 | 「规范与实现分离 + 自进化编排」对齐 L0/L1/L2 | 核心是规范非 Python，需重写编排层 |
| **bb-browser** | 复用真实浏览器登录态当 API | MIT | 「浏览器即工具」扩展联网调研能力 | Node/TS；Python 侧经子进程或 MCP 桥接，自写 CDP 层 |
| **DeepTutor** | 终身个性化导师（用户画像/持续学习） | Apache-2.0 | 个性化/持续学习对照学习循环 | Python 可借鉴，概念层面 |
| **Firecrawl** | 网页搜索/抓取/提取 API（给 Agent 供数据） | AGPL-3.0 | 数据摄取管线 | **仅作外部服务调用**，勿合入代码（AGPL 传染） |
| **Pi / pi-computer-use** | 自主型 Agent + Windows 桌面操作 | Pi: MIT | 「看-想-点」loop 与桌面/GUI 自动化 | 依赖 windows-bridge.exe 二进制 + 视觉模型；JSON 行协议可借鉴 |

### 🔴 第三梯队：低相关 / 协议风险需规避

| 项目 | 定位 | 协议 | 处置 |
|---|---|---|---|
| **MiroFish** | 多智能体社会仿真预测 | **AGPL-3.0** | 强传染，代码勿合入；仅借 L1 沙盘仿真范式 |
| **worldmonitor** | 实时全球情报仪表盘 | **AGPL-3.0** | 强传染，勿合入 |
| **hallmark / ui-skills** | UI 审美门禁 / 设计技能包 | MIT | 前端向，与后端/agent 主线弱相关 |
| **lingbot-map** | 流式 3D 重建基础模型 | Apache-2.0 | 视觉领域，偏离 agent 框架 |
| **kimi-code / jcode / pi-web** | Coding Agent / Rust harness / TS agent 工具集 | MIT | 定位与自研框架重叠或异语言，参考设计即可 |
| **Project N.O.M.A.D** | 离线知识生存库 | Apache-2.0 | 离线工具集，与自进化框架弱相关 |
| **OpenSpace / 知识库进化论** | 概念/综述文 | 无仓库 | 方法论参考，无可移植对象 |
| **ARS (academic-research-skills)** | 学术研究技能集 | 未明 | 特定领域技能，与通用框架弱相关 |
| **WorkBuddy** | AI 工作台（本工具平台） | 闭源平台 | 作为宿主环境参考，非可合入代码 |

---

## 三、协议风险专表（合入前必查）

| 协议 | 传染性 | 代表项目 | 合入策略 |
|---|---|---|---|
| MIT | 无 | nanobot / bb-browser / code-review-graph / OmniRoute / ECC / Pi / kimi-code / jcode / pi-web / ui-skills / hallmark | 可自由合入，保留版权声明 |
| Apache-2.0 | 无（含专利授权） | Hyper Extract / DeepTutor / lingbot-map / N.O.M.A.D / MinerU 主代码 | 可合入，注意 NOTICE 与专利条款 |
| **AGPL-3.0** | **强（网络分发即开源）** | Firecrawl / MiroFish / worldmonitor | **禁止静态合入/链接**；仅以独立服务/进程/API 调用 |
| MinerU 自定义许可（基于 Apache2） | 主代码无传染 | MinerU | 可合入主体；**隔离 DocLayout-YOLO 等 AGPL 模型权重**（独立进程调用） |
| 未明 / 待确认 | 未知 | Symphony / Vermes / ARS | 合入前必须 `git` 查 LICENSE 确权 |

---

## 四、针对 GleanChwah 的移植路线图建议

**阶段 1 — 直接补强核心能力（低风险、高收益）**
1. **RAG 升级**：评估以 Hyper Extract（超图）替换/增强现有扁平切分；复用 code-review-graph 的「图谱→精准上下文」做代码类检索降本。
2. **文档解析管线**：按既定计划以 **MinerU 独立服务/MCP** 接入（隔离 AGPL 模型）；与 Hyper Extract 形成「解析→结构化→超图检索」闭环。
3. **意图路由/模型网关**：参考 OmniRoute 实现统一端点 + 自动回退，强化现有意图路由。

**阶段 2 — 架构借鉴（重写而非合入）**
4. **自进化范式对齐**：吸收 nanobot（小核心+渠道+MCP）、Vermes（技能抽取闭环）、ECC（技能/本能/记忆/安全分层）的设计，反哺 L0/L1/L2 与插件系统——属设计借鉴，代码用 Python 重实现。
5. **Symphony 规范**：把「编排规范与实现分离」思想沉淀为 GleanChwah 的插件/编排契约。

**阶段 3 — 能力扩展（可选，桥接）**
6. **联网调研**：Firecrawl / bb-browser 作为外部工具经 MCP 接入（不碰 AGPL 代码）。
7. **桌面/GUI 自动化**：参考 Pi 的「看-想-点」loop 与 windows-bridge 协议，增强桌面端 agent 工具面。

**红线**：MiroFish / worldmonitor（AGPL）及任何未确权协议项目，在 `git` 确认 LICENSE 前不得静态合入；AGPL 项目一律走「独立服务调用」。

---

## 五、结论

- **最值得立刻吸收**：Hyper Extract（Apache2·Python·直合 RAG）、code-review-graph（MIT·Python·上下文治理）、MinerU（计划内集成·服务化接入）。
- **架构最同构（设计借鉴）**：nanobot、Vermes、ECC、Symphony —— 均与双环自进化/插件/记忆理念高度重合，重写价值高。
- **必须规避代码合入**：Firecrawl、MiroFish、worldmonitor（AGPL-3.0 强传染），仅以服务/API 形态使用。
- 整体看，这批项目共同指向 **「Agent 自进化 + 下一代知识检索 + 工具/渠道/计算机使用补齐」** 的成熟趋势，与 GleanChwah 路线高度一致，参考窗口很好。

> ⚠️ 注：本报告基于文章正文与子代理调研，部分项目 LICENSE 以文章/仓库页为准；任何代码合入前须 `git clone` 后实查根目录 LICENSE 文件，确认无 AGPL/未知协议传染风险。
