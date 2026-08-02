# GleanChwah 四大升级落地方案

> 基于 v0.7.0 现有代码基础，对标 WorkBuddy 桌面 Agent 能力
> 制定日期：2026-07-28
> 更新日期：2026-07-28（深度全景检查 + 提升空间分析）

---

## 现有基础盘点

在制定方案前，先明确项目已有的代码基础——四个方向都不是从零开始：

| 方向 | 已有代码 | 成熟度 | 差距 |
|------|---------|--------|------|
| 技能注册中心 | `community/registry.py`（SkillEntry + 验证器）、`core/skills.py`（SkillSystem SQLite 持久化，873行）、`core/plugin_manager.py`（PluginManager + 安全扫描 + 隔离 venv，637行）、`plugin/mcp_manager.py`（MCP Server 发现/连接/工具注册）、`multi_tenant/skill_market.py`（org-scoped 技能市场：发布/发现/安装/评分） | 60% | 缺少在线注册中心服务、技能搜索/安装 CLI、前端技能市场 UI；**应复用 skill_market.py 而非新建** |
| 桌面操控 | `core/uia/backend.py`（DesktopBackend Protocol）、`core/uia/controller.py`（UIAController + VisualRecognizer + HybridController）、`core/virtual_desktop.py`、`core/fsm/puppeteer.py`（FSM 执行控制器，预留 pywinauto 插槽） | 40% | Windows UIA 可用但 Linux/macOS 是占位；缺少 pyautogui 回退层、屏幕截图、键盘快捷键、操作预览/确认机制；**SafetyGate 应复用 security/ 模块而非新建** |
| Agent 思考链 | `core/fsm/state_machine.py`（6 状态 FSM + 转换记录）、`core/planner/speculative.py`（SpeculativePlanner 多步规划）、`core/orchestrator.py`（任务 DAG）、`learning/dag_viz.py`（DAG 可视化 JSON）、`observability/tracing.py`（trace 装饰器 + OpenTelemetry）、`agent.py._publish_event()`（已集成 EventBus） | 50% | 后端有状态机/规划器，但前端无思考链可视化面板；**desktop server 使用 SSE 而非 WebSocket**；思考链应复用 observability/tracing.py |
| 多通道输入 | `im_gateway/`（IMAdapter 基类 + 企业微信适配器）、`core/sync_client.py`（SyncHub WebSocket）、前端 ChatPanel + SkillsStore、`enterprise/sso.py`（企业微信/飞书 OAuth2）、`enterprise/webhooks.py`（企业微信/钉钉/飞书/Slack 推送） | 45% | 企业微信适配器有骨架但缺完整流程；前端缺图形化技能按钮面板；微信远程调度未打通；**可复用 enterprise/sso.py 和 webhooks.py** |

---

## 方案一：技能注册中心

### 1.1 目标

建立"本地注册 + 远程索引 + 一键安装"的三层架构，让社区开发者能发布技能，用户能搜索和安装。

### 1.2 架构设计

```
┌─────────────────────────────────────────────────────┐
│                  技能注册中心架构                      │
├─────────────────────────────────────────────────────┤
│                                                     │
│  [社区开发者]                                        │
│      │                                              │
│      ▼                                              │
│  gleanchwah-skill init    →  生成技能骨架            │
│  gleanchwah-skill publish →  推送到注册中心           │
│      │                                              │
│      ▼                                              │
│  ┌─────────────────────────────────────────┐        │
│  │       Registry Server (FastAPI)          │        │
│  │  ├── POST /api/v1/skills (注册)          │        │
│  │  ├── GET  /api/v1/skills (搜索)          │        │
│  │  ├── GET  /api/v1/skills/{name} (详情)   │        │
│  │  ├── POST /api/v1/skills/{name}/rate     │        │
│  │  └── GET  /api/v1/skills/trending        │        │
│  │       │                                 │        │
│  │       ▼                                 │        │
│  │  registry.json (Git 仓库, CI 校验)       │        │
│  └─────────────────────────────────────────┘        │
│      │                                              │
│      ▼                                              │
│  [终端用户]                                          │
│  gleanchwah skill search "数据分析"                  │
│  gleanchwah skill install supply-chain-analyzer     │
│  gleanchwah skill list                               │
│  gleanchwah skill update --all                       │
│                                                     │
│  [前端 UI]                                           │
│  SkillsStore.tsx → 搜索 / 详情 / 安装 / 评分          │
│                                                     │
└─────────────────────────────────────────────────────┘
```

### 1.3 实施步骤

#### Phase 1: CLI 工具（2 周）

新建 `gleanchwah/cli/skill_cli.py`：

```python
# 技能骨架生成
gleanchwah-skill init my-skill --category data --author "your-name"
# → 生成目录结构：
#   my-skill/
#   ├── SKILL.md          # 带 frontmatter 的技能说明
#   ├── skill.py          # execute() 函数
#   ├── plugin.json       # 清单文件
#   └── tests/test_skill.py

# 搜索
gleanchwah-skill search "数据分析"
# → 从注册中心 API 查询，表格展示

# 安装
gleanchwah-skill install supply-chain-analyzer
# → 1. 下载到 ~/.gleanchwah/plugins/
#   2. 安全扫描（复用 PluginManager._scan_plugin_safety）
#   3. 安装到隔离 venv（复用 _install_into_isolated_venv）
#   4. 注册到 SkillSystem

# 更新
gleanchwah-skill update --all
# → 检查 SemVer 版本，增量更新
```

#### Phase 2: 注册中心服务（2 周）

新建 `gleanchwah/registry_server/` 模块：

```python
# gleanchwah/registry_server/app.py
# FastAPI 服务，数据后端为 Git 仓库中的 registry.json

# 核心路由：
# - POST /api/v1/skills/submit  — 提交新技能（触发 CI 校验）
# - GET  /api/v1/skills         — 搜索（支持 category/tags/keyword）
# - GET  /api/v1/skills/{name}  — 详情（含版本历史、评分）
# - POST /api/v1/skills/{name}/rate — 评分（1-5 星）
# - GET  /api/v1/skills/trending    — 热门技能（按安装量/评分排序）
# - GET  /api/v1/skills/categories  — 分类列表
```

利用已有的 `community/registry.py` 中的 `validate_registry()` 和 `SkillEntry` 数据结构，注册中心服务只需包装为 HTTP API。

#### Phase 3: 前端技能市场（2 周）

升级 `desktop/ui/src/components/SkillsStore.tsx`：

```
SkillsStore 页面布局：
┌─────────────────────────────────────────────────┐
│  🔍 搜索框                    [分类▾] [排序▾]    │
├─────────────────────────────────────────────────┤
│  ┌──────────┐  ┌──────────┐  ┌──────────┐      │
│  │ 技能卡片  │  │ 技能卡片  │  │ 技能卡片  │      │
│  │ 名称      │  │ 名称      │  │ 名称      │      │
│  │ 描述      │  │ 描述      │  │ 描述      │      │
│  │ ⭐4.5     │  │ ⭐4.2     │  │ ⭐3.8     │      │
│  │ [安装]    │  │ [已安装]  │  │ [安装]    │      │
│  └──────────┘  └──────────┘  └──────────┘      │
├─────────────────────────────────────────────────┤
│  已安装技能列表                                   │
│  • supply-chain-analyzer  v1.2.0  [启用] [卸载]  │
│  • pdf-processor          v2.0.1  [启用] [卸载]  │
└─────────────────────────────────────────────────┘
```

API 对接：在 `desktop/server/api.py` 中新增路由：

```python
@app.get("/api/skills/marketplace")
async def marketplace_search(q: str = "", category: str = "", limit: int = 20):
    """搜索远程技能市场"""
    # 调用注册中心 API

@app.post("/api/skills/install/{name}")
async def install_skill(name: str):
    """安装远程技能"""
    # 调用 CLI 的 install 逻辑

@app.get("/api/skills/installed")
async def installed_skills():
    """列出已安装技能"""
    # 从 SkillSystem 查询
```

### 1.4 技能 SDK 规范

```python
# 每个社区技能的标准结构

# SKILL.md frontmatter
---
name: supply-chain-analyzer
version: 1.2.0
description: 供应链数据分析与缺货预警
category: data
author: your-name
license: MIT
tags: [supply-chain, analysis, forecasting]
compatibility: ">=0.7.0"
---

# skill.py
from gleanchwah.core.skills import SkillBase

class SupplyChainAnalyzer(SkillBase):
    """技能实现"""
    
    async def execute(self, args: dict, context: dict) -> str:
        # 业务逻辑
        return result

# plugin.json
{
    "name": "supply-chain-analyzer",
    "version": "1.2.0",
    "entry_point": "skill.SupplyChainAnalyzer",
    "depends_on": [],
    "min_gleanchwah_version": "0.7.0"
}
```

---

## 方案二：桌面操控能力升级

### 2.1 目标

从"间接操作"（文件读写、子进程）升级为"直接操控"（鼠标点击、键盘输入、窗口管理、屏幕识别），达到 WorkBuddy 级别的桌面全域操控能力。

### 2.2 现有基础

项目已有 `core/uia/` 模块，包含：
- `DesktopBackend` Protocol（跨平台抽象）
- `UIAController`（Windows UIA，基于 pywinauto）
- `VisualRecognizer`（OpenCV 模板匹配，占位实现）
- `HybridController`（UIA + 视觉融合）
- `LinuxATSPIBackend`（Linux AT-SPI 占位）

### 2.3 升级架构

```
┌──────────────────────────────────────────────────────┐
│              桌面操控架构（升级后）                      │
├──────────────────────────────────────────────────────┤
│                                                      │
│  Agent / Skill 层                                     │
│      │                                               │
│      ▼                                               │
│  ┌──────────────────────────────────────────┐       │
│  │       DesktopAutomationSkill              │       │
│  │  (新增 skill: desktop_automation)          │       │
│  │  ├── click(element)                       │       │
│  │  ├── type_text(text)                      │       │
│  │  ├── screenshot() → base64                │       │
│  │  ├── find_window(title)                   │       │
│  │  ├── scroll(direction, amount)            │       │
│  │  ├── hotkey(keys)                         │       │
│  │  └── get_screen_text(OCR)                 │       │
│  └──────────────┬───────────────────────────┘       │
│                 │                                    │
│      ┌──────────┴──────────┐                        │
│      ▼                     ▼                        │
│  ┌────────┐         ┌────────────┐                  │
│  │  UIA   │         │ pyautogui   │                  │
│  │(精准)  │         │ (通用回退)  │                  │
│  └────────┘         └────────────┘                  │
│      │                     │                        │
│      ▼                     ▼                        │
│  Windows: pywinauto    全平台: pyautogui             │
│  Linux:   pyatspi      截图: Pillow                  │
│  macOS:   AppScript    OCR: pytesseract              │
│                                                      │
│  ┌──────────────────────────────────────────┐       │
│  │       Safety Gate（安全门禁）              │       │
│  │  ├── 操作预览（截图 + 标注目标元素）        │       │
│  │  ├── 用户确认（前端弹窗 / IM 通知）         │       │
│  │  ├── 权限白名单（允许/禁止的应用列表）      │       │
│  │  ├── 操作录制（全程截图 + 操作日志）        │       │
│  │  └── 紧急停止（Ctrl+Shift+Esc 全局快捷键）  │       │
│  └──────────────────────────────────────────┘       │
│                                                      │
└──────────────────────────────────────────────────────┘
```

### 2.4 实施步骤

#### Phase 1: pyautogui 通用回退层（1 周）

在 `core/uia/controller.py` 中新增 `PyAutoGuiBackend`：

```python
class PyAutoGuiBackend:
    """通用桌面操控后端——基于 pyautogui。
    
    作为 UIA 的回退方案，在所有平台上可用。
    不依赖 Accessibility API，通过坐标和截图操作。
    """
    
    def __init__(self):
        self._available = False
        try:
            import pyautogui
            pyautogui.FAILSAFE = True  # 鼠标移到左上角触发异常
            pyautogui.PAUSE = 0.5      # 每次操作后暂停 0.5s
            self._pyautogui = pyautogui
            self._available = True
        except ImportError:
            logger.info("pyautogui not installed; universal backend disabled")
    
    @property
    def available(self) -> bool:
        return self._available
    
    def screenshot(self) -> str:
        """截取全屏，返回 base64 编码的 PNG"""
        img = self._pyautogui.screenshot()
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode()
    
    def click_at(self, x: int, y: int, button: str = "left") -> bool:
        """在指定坐标点击"""
        self._pyautogui.click(x, y, button=button)
        return True
    
    def type_text(self, text: str, interval: float = 0.02) -> bool:
        """输入文本"""
        self._pyautogui.typewrite(text, interval=interval)
        return True
    
    def hotkey(self, *keys: str) -> bool:
        """模拟快捷键"""
        self._pyautogui.hotkey(*keys)
        return True
    
    def scroll(self, direction: str, amount: int = 3) -> bool:
        """滚动鼠标滚轮"""
        if direction == "up":
            self._pyautogui.scroll(amount)
        else:
            self._pyautogui.scroll(-amount)
        return True
    
    def find_on_screen(self, image_path: str, confidence: float = 0.9) -> tuple[int, int] | None:
        """通过模板匹配在屏幕上找元素位置"""
        try:
            location = self._pyautogui.locateCenterOnScreen(
                image_path, confidence=confidence
            )
            return (location.x, location.y) if location else None
        except Exception:
            return None
```

#### Phase 2: 三层操控策略（1 周）

升级 `HybridController` 为三层策略：

```python
class HybridController:
    """三层桌面操控：UIA → pyautogui → 视觉识别"""
    
    def __init__(self):
        self._uia = UIAController()           # 第一层：精准 UIA
        self._pyauto = PyAutoGuiBackend()      # 第二层：通用 pyautogui
        self._visual = VisualRecognizer()      # 第三层：视觉兜底
    
    async def find_and_click(self, name: str = "", control_type: str = "",
                              image_path: str = "") -> bool:
        """三层降级策略"""
        # Layer 1: UIA 精准查找
        if self._uia.available:
            element = self._uia.find_element(name=name, control_type=control_type)
            if element:
                return self._uia.click(element)
        
        # Layer 2: pyautogui 模板匹配
        if self._pyauto.available and image_path:
            pos = self._pyauto.find_on_screen(image_path)
            if pos:
                return self._pyauto.click_at(*pos)
        
        # Layer 3: 视觉识别（OpenCV）
        if self._visual.available and image_path:
            rect = self._visual.find_element(image_path)
            if rect:
                cx, cy = (rect[0]+rect[2])//2, (rect[1]+rect[3])//2
                return self._pyauto.click_at(cx, cy)
        
        return False
```

#### Phase 3: 安全门禁系统（2 周）

这是达到 WorkBuddy 水平的关键差异点——**不是能不能操控，而是敢不敢操控**。

新建 `core/uia/safety_gate.py`：

```python
class SafetyGate:
    """桌面操控安全门禁系统。
    
    所有操控操作必须经过 SafetyGate 审批。
    审批流程：操作预览 → 用户确认 → 执行 → 记录。
    """
    
    # 权限级别
    PERMISSION_LEVELS = {
        "read_only": ["screenshot", "get_control_tree", "get_screen_text"],
        "interactive": ["click", "type_text", "scroll", "hotkey"],
        "destructive": ["delete_file", "modify_system", "install_software"],
    }
    
    # 应用白名单/黑名单
    APP_WHITELIST = {"explorer.exe", "notepad.exe", "excel.exe", "chrome.exe"}
    APP_BLACKLIST = {"regedit.exe", "cmd.exe", "powershell.exe"}
    
    async def request_permission(
        self,
        action: str,
        target: str,
        screenshot_before: str | None = None,
    ) -> bool:
        """请求用户许可
        
        流程：
        1. 截取当前屏幕
        2. 标注目标元素位置
        3. 通过 SSE 推送到前端
        4. 等待用户确认（超时 30s 自动拒绝）
        5. 记录操作日志
        """
        # 截图 + 标注
        screenshot = self._take_screenshot()
        annotated = self._annotate_target(screenshot, target)
        
        # 推送到前端等待确认
        approved = await self._push_confirmation(
            action=action,
            target=target,
            screenshot=annotated,
            timeout=30,
        )
        
        if approved:
            self._log_operation(action, target, "approved")
        else:
            self._log_operation(action, target, "denied")
        
        return approved
```

#### Phase 4: DesktopAutomation 技能（1 周）

新建 `gleanchwah/skills/builtin/desktop_automation.py`：

```python
skill_meta = {
    "name": "desktop_automation",
    "description": "桌面操控——点击、输入、截图、窗口管理",
    "category": "system",
    "version": "1.0.0",
}

async def execute(args: dict, context: dict) -> str:
    """桌面操控技能入口
    
    支持的操作：
    - screenshot: 截取屏幕
    - click: 点击元素（通过名称或坐标）
    - type: 输入文本
    - hotkey: 快捷键
    - find_window: 查找窗口
    - scroll: 滚动
    """
    action = args.get("action", "screenshot")
    
    # 获取 HybridController 实例
    from gleanchwah.core.uia.controller import HybridController
    controller = HybridController()
    
    # 安全门禁检查
    from gleanchwah.core.uia.safety_gate import SafetyGate
    gate = SafetyGate()
    
    if not await gate.request_permission(action, args.get("target", "")):
        return "操作被用户拒绝"
    
    # 执行操作
    if action == "screenshot":
        return controller.screenshot()
    elif action == "click":
        # ... 执行点击
        pass
```

---

## 方案三：Agent 思考链面板

### 3.1 目标

在前端实时展示 Agent 的任务拆解树、执行步骤、状态转换和中间结果，让用户"看见 Agent 在想什么、做什么"。

### 3.2 现有基础

- 后端：`FSM`（6 状态 + 转换记录）、`SpeculativePlanner`（多步规划 PlanStep）、`OrchestratorAgent`（TaskGraph DAG）
- 前端：**SSE 实时推送**（`/api/chat/stream` → `text/event-stream`）、`OrchestratorDAG.tsx` 组件（已有 DAG 展示骨架）
- 缺失：FSM 事件 → SSE 推送 → 前端思考链面板的完整链路
- **注意**：desktop server 使用 Server-Sent Events (SSE) 而非 WebSocket；WebSocket 仅用于 `core/sync_client.py` 跨设备同步。思考链应复用现有 SSE 通道

### 3.3 架构设计

```
┌──────────────────────────────────────────────────────┐
│              Agent 思考链架构                          │
├──────────────────────────────────────────────────────┤
│                                                      │
│  后端 (Python)                                        │
│  ┌──────────────────────────────────────────┐       │
│  │  FSM State Machine                        │       │
│  │  IDLE → PARSING → DISPATCHING → EXECUTING │       │
│  │       → COMPLETED                         │       │
│  └──────────────┬───────────────────────────┘       │
│                 │ 状态转换事件                         │
│                 ▼                                    │
│  ┌──────────────────────────────────────────┐       │
│  │  SpeculativePlanner                       │       │
│  │  PlanStep: {step_id, type, target,        │       │
│  │             status, result, duration}     │       │
│  └──────────────┬───────────────────────────┘       │
│                 │ 步骤状态变更                         │
│                 ▼                                    │
│  ┌──────────────────────────────────────────┐       │
│  │  ThinkingChainEmitter (新增)              │       │
│  │  ├── emit_thinking(message)               │       │
│  │  ├── emit_step_update(step)               │       │
│  │  ├── emit_state_change(from, to)          │       │
│  │  └── emit_progress(current, total)        │       │
│  └──────────────┬───────────────────────────┘       │
│                 │ SSE (text/event-stream)             │
│                 ▼                                    │
│  前端 (React)                                         │
│  ┌──────────────────────────────────────────┐       │
│  │  ThinkingChainPanel.tsx (新增)            │       │
│  │  ┌────────────────────────────────────┐  │       │
│  │  │  🧠 Agent 思考过程                  │  │       │
│  │  │                                    │  │       │
│  │  │  ○ 理解任务  [完成 0.3s]           │  │       │
│  │  │  │                                │  │       │
│  │  │  ├─○ 拆解步骤  [完成 1.2s]        │  │       │
│  │  │  │  ├─ Step 1: 读取数据 [完成]    │  │       │
│  │  │  │  ├─ Step 2: 分析趋势 [执行中]  │  │       │
│  │  │  │  ├─ Step 3: 生成图表 [待执行]  │  │       │
│  │  │  │  └─ Step 4: 发送邮件 [待执行]  │  │       │
│  │  │  │                                │  │       │
│  │  │  ○ 执行任务  [执行中]              │  │       │
│  │  │  ○ 总结交付  [待执行]              │  │       │
│  │  │                                    │  │       │
│  │  │  当前状态: EXECUTING               │  │       │
│  │  │  耗时: 3.5s / 预估 8s             │  │       │
│  │  └────────────────────────────────────┘  │       │
│  └──────────────────────────────────────────┘       │
│                                                      │
└──────────────────────────────────────────────────────┘
```

### 3.4 实施步骤

#### Phase 1: 后端事件发射器（1 周）

新建 `gleanchwah/core/thinking_chain.py`：

```python
"""Agent 思考链事件发射器。

将 FSM 状态转换、Planner 步骤更新、Orchestrator 任务进度
统一为结构化事件，通过 EventBus 推送到 SSE 通道。
"""

from __future__ import annotations
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from gleanchwah.core.event_bus import EventBus


class ThinkingEventType(str, Enum):
    TASK_RECEIVED = "task_received"      # 收到用户任务
    TASK_DECOMPOSED = "task_decomposed"  # 任务拆解完成
    STEP_STARTED = "step_started"        # 步骤开始执行
    STEP_COMPLETED = "step_completed"    # 步骤完成
    STEP_FAILED = "step_failed"          # 步骤失败
    STATE_CHANGED = "state_changed"      # FSM 状态转换
    THINKING = "thinking"                # Agent 中间思考
    PROGRESS = "progress"                # 进度更新
    TASK_COMPLETED = "task_completed"    # 任务完成
    TASK_FAILED = "task_failed"          # 任务失败


@dataclass
class ThinkingEvent:
    """思考链事件"""
    event_type: ThinkingEventType
    timestamp: float = field(default_factory=time.time)
    task_id: str = ""
    step_id: int | None = None
    title: str = ""
    detail: str = ""
    status: str = "info"  # info / success / warning / error
    duration_ms: float = 0.0
    progress: tuple[int, int] = (0, 0)  # (current, total)
    metadata: dict[str, Any] = field(default_factory=dict)


class ThinkingChainEmitter:
    """思考链事件发射器——连接后端引擎与前端可视化"""

    def __init__(self, event_bus: EventBus):
        self._event_bus = event_bus
        self._task_id: str = ""
        self._events: list[ThinkingEvent] = []

    def start_task(self, query: str) -> str:
        """开始新任务"""
        self._task_id = str(uuid.uuid4())[:8]
        self._events.clear()
        self._emit(ThinkingEvent(
            event_type=ThinkingEventType.TASK_RECEIVED,
            task_id=self._task_id,
            title=f"收到任务: {query[:80]}",
        ))
        return self._task_id

    def emit_decomposition(self, steps: list[dict]) -> None:
        """发射任务拆解事件"""
        self._emit(ThinkingEvent(
            event_type=ThinkingEventType.TASK_DECOMPOSED,
            task_id=self._task_id,
            title=f"任务已拆解为 {len(steps)} 个步骤",
            detail="\n".join(f"  {i+1}. {s.get('action', '')}" for i, s in enumerate(steps)),
            progress=(0, len(steps)),
        ))

    def emit_step_started(self, step_id: int, action: str) -> None:
        """步骤开始"""
        self._emit(ThinkingEvent(
            event_type=ThinkingEventType.STEP_STARTED,
            task_id=self._task_id,
            step_id=step_id,
            title=f"开始执行: {action}",
        ))

    def emit_step_completed(self, step_id: int, duration_ms: float, result: str = "") -> None:
        """步骤完成"""
        self._emit(ThinkingEvent(
            event_type=ThinkingEventType.STEP_COMPLETED,
            task_id=self._task_id,
            step_id=step_id,
            title=f"步骤完成 ({duration_ms:.0f}ms)",
            detail=result[:200] if result else "",
            duration_ms=duration_ms,
            status="success",
        ))

    def emit_thinking(self, message: str) -> None:
        """Agent 中间思考"""
        self._emit(ThinkingEvent(
            event_type=ThinkingEventType.THINKING,
            task_id=self._task_id,
            title="思考中",
            detail=message,
        ))

    def emit_state_change(self, from_state: str, to_state: str) -> None:
        """FSM 状态转换"""
        self._emit(ThinkingEvent(
            event_type=ThinkingEventType.STATE_CHANGED,
            task_id=self._task_id,
            title=f"状态: {from_state} → {to_state}",
        ))

    def emit_progress(self, current: int, total: int) -> None:
        """进度更新"""
        self._emit(ThinkingEvent(
            event_type=ThinkingEventType.PROGRESS,
            task_id=self._task_id,
            progress=(current, total),
        ))

    def complete_task(self, summary: str = "") -> None:
        """任务完成"""
        self._emit(ThinkingEvent(
            event_type=ThinkingEventType.TASK_COMPLETED,
            task_id=self._task_id,
            title="任务完成",
            detail=summary[:200] if summary else "",
            status="success",
        ))

    def _emit(self, event: ThinkingEvent) -> None:
        """通过 EventBus 发射事件"""
        self._events.append(event)
        self._event_bus.publish("thinking_chain", event)

    @property
    def events(self) -> list[ThinkingEvent]:
        return list(self._events)
```

#### Phase 2: 集成到现有引擎（1 周）

在 `core/agent.py` 的执行流程中嵌入 ThinkingChainEmitter：

```python
# core/agent.py 中的修改（伪代码，展示集成点）

class UnifiedAgent:
    def __init__(self, ..., thinking_emitter: ThinkingChainEmitter):
        self._thinking = thinking_emitter
    
    async def execute(self, query: str) -> str:
        # 1. 通知任务开始
        self._thinking.start_task(query)
        
        # 2. FSM 状态转换 → 通知
        self._fsm.transition(State.PARSING)
        self._thinking.emit_state_change("IDLE", "PARSING")
        
        # 3. 规划
        plan = await self._planner.plan(query)
        self._thinking.emit_decomposition([
            {"action": s.action} for s in plan.steps
        ])
        
        # 4. 逐步执行
        for step in plan.steps:
            self._thinking.emit_step_started(step.step_id, step.action)
            t0 = time.monotonic()
            try:
                result = await self._execute_step(step)
                duration = (time.monotonic() - t0) * 1000
                self._thinking.emit_step_completed(step.step_id, duration, str(result))
            except Exception as e:
                self._thinking.emit_step_failed(step.step_id, str(e))
                raise
        
        # 5. 完成
        self._thinking.complete_task()
        return final_result
```

在 `desktop/server/api.py` 中增加 SSE 端点（复用现有 `/api/chat/stream` 模式）：

```python
from fastapi.responses import StreamingResponse

@app.get("/api/thinking/stream")
async def thinking_stream():
    """思考链 SSE 端点——复用 text/event-stream 模式"""
    import asyncio
    queue = asyncio.Queue()
    
    async def on_thinking_event(event_name: str, event: ThinkingEvent):
        await queue.put(event)
    
    event_bus.subscribe("thinking_chain", on_thinking_event)
    
    async def generate():
        try:
            while True:
                event = await queue.get()
                yield f"event: {event.event_type.value}\n"
                yield f"data: {json.dumps({
                    'task_id': event.task_id,
                    'step_id': event.step_id,
                    'title': event.title,
                    'detail': event.detail,
                    'status': event.status,
                    'duration_ms': event.duration_ms,
                    'progress': {'current': event.progress[0], 'total': event.progress[1]},
                    'timestamp': event.timestamp,
                }, ensure_ascii=False)}\n\n"
        finally:
            event_bus.unsubscribe("thinking_chain", on_thinking_event)
    
    return StreamingResponse(generate(), media_type="text/event-stream")
```

#### Phase 3: 前端思考链面板（2 周）

新建 `desktop/ui/src/components/ThinkingChainPanel.tsx`：

```tsx
// 组件结构
interface ThinkingEvent {
  type: string;
  taskId: string;
  stepId?: number;
  title: string;
  detail?: string;
  status: 'info' | 'success' | 'warning' | 'error';
  durationMs?: number;
  progress?: { current: number; total: number };
  timestamp: number;
}

// 面板布局：
// ┌─────────────────────────────────────────┐
// │  🧠 Agent 思考过程            [折叠]    │
// ├─────────────────────────────────────────┤
// │  ● 收到任务: 分析Q2销售数据              │
// │  │                                      │
// │  ● 任务拆解 (4 步骤)                    │
// │  ├─ ✅ Step 1: 读取数据 (120ms)         │
// │  ├─ ⏳ Step 2: 分析趋势 [执行中...]     │
// │  ├─ ⬜ Step 3: 生成图表                  │
// │  └─ ⬜ Step 4: 发送邮件                  │
// │  │                                      │
// │  💭 思考: "需要对比去年同期数据..."      │
// │  │                                      │
// │  状态: EXECUTING  |  进度: 1/4 (25%)   │
// │  ██████░░░░░░░░░░░░ 25%                 │
// └─────────────────────────────────────────┘

function ThinkingChainPanel() {
  const [events, setEvents] = useState<ThinkingEvent[]>([]);
  const [collapsed, setCollapsed] = useState(false);

  useEffect(() => {
    const es = new EventSource('/api/thinking/stream');
    es.onmessage = (e) => {
      const event = JSON.parse(e.data);
      setEvents(prev => [...prev, event]);
    };
    return () => es.close();
  }, []);

  // 渲染事件树、进度条、状态指示器
  // ...
}
```

集成到 `ChatPanel.tsx` 中，作为对话区域的折叠面板。

---

## 方案四：多通道输入

### 4.1 目标

打通三条输入通道：自然语言对话、图形化技能按钮、微信远程调度。

### 4.2 现有基础

- `im_gateway/wechat_work.py`：企业微信适配器骨架
- `core/sync_client.py`：SyncHub WebSocket 同步
- 前端 `ChatPanel.tsx`：自然语言对话
- 前端 `SkillsStore.tsx`：技能列表展示（但非快捷操作入口）

### 4.3 实施步骤

#### Phase 1: 图形化技能快捷面板（1 周）

新建 `desktop/ui/src/components/QuickActions.tsx`：

```tsx
// 在 ChatPanel 底部添加技能快捷按钮栏
// 布局：
// ┌───────────────────────────────────────────┐
// │  对话消息区域...                           │
// ├───────────────────────────────────────────┤
// │  [📊 图表] [📅 日程] [📧 邮件] [📁 文件]  │
// │  [🔍 搜索] [💻 代码] [📄 文档] [⚙️ 更多]  │
// ├───────────────────────────────────────────┤
// │  [输入框]                    [发送]        │
// └───────────────────────────────────────────┘

// 点击技能按钮 → 展开参数表单 → 提交执行
// 或点击技能按钮 → 在输入框插入 /skill_name 触发

interface QuickAction {
  name: string;
  icon: string;
  category: string;
  description: string;
  params?: ParamField[];
}

function QuickActions({ skills, onExecute }) {
  const [expanded, setExpanded] = useState<string | null>(null);
  
  return (
    <div className="flex gap-2 flex-wrap p-2 border-t">
      {skills.map(skill => (
        <button
          key={skill.name}
          onClick={() => setExpanded(expanded === skill.name ? null : skill.name)}
          className="px-3 py-1.5 rounded-lg bg-gray-100 hover:bg-gray-200 text-sm"
        >
          {skill.icon} {skill.name}
        </button>
      ))}
      {expanded && (
        <SkillParamForm
          skill={skills.find(s => s.name === expanded)}
          onSubmit={(params) => onExecute(expanded, params)}
        />
      )}
    </div>
  );
}
```

#### Phase 2: 微信远程调度打通（2 周）

完善 `im_gateway/wechat_work.py`，实现完整流程：

```
用户微信发消息 → 企业微信回调 → IMGateway → MessageRouter
    → Agent 执行任务 → 结果回传 → 企业微信消息推送 → 用户微信
```

需要实现的关键环节：

```python
# gleanchwah/im_gateway/wechat_work.py 升级

class WeChatWorkAdapter(IMAdapter):
    """企业微信适配器——完整实现"""
    
    async def handle_callback(self, request: Request) -> Response:
        """处理企业微信消息回调"""
        # 1. 验证签名
        # 2. 解密消息
        # 3. 路由到 Agent
        # 4. 异步返回（先回 200，结果通过主动推送发送）
    
    async def send_message(self, msg: OutgoingMessage) -> bool:
        """主动推送消息到企业微信"""
        # 调用企业微信 API 发送应用消息
    
    async def send_rich_message(self, msg: OutgoingMessage) -> bool:
        """发送富文本消息（Markdown 卡片）"""
        # 长结果拆分为多条消息
        # 图片/文件通过素材上传接口发送
```

在 `desktop/server/api.py` 中新增回调路由：

```python
@app.post("/api/im/wechat/callback")
async def wechat_callback(request: Request):
    """企业微信消息回调端点"""
    adapter = WeChatWorkAdapter(config=wechat_config)
    return await adapter.handle_callback(request)
```

#### Phase 3: 统一消息路由（1 周）

升级 `im_gateway/base.py` 中的 `MessageRouter`：

```python
class MessageRouter:
    """统一消息路由——连接 IM 平台与 Agent"""
    
    def __init__(self, agent: UnifiedAgent, thinking: ThinkingChainEmitter):
        self._agent = agent
        self._thinking = thinking
        self._adapters: dict[str, IMAdapter] = {}
    
    def register_adapter(self, platform: str, adapter: IMAdapter):
        """注册 IM 平台适配器"""
        self._adapters[platform] = adapter
    
    async def route(self, incoming: IncomingMessage) -> OutgoingMessage:
        """路由消息到 Agent 并返回结果"""
        # 1. 识别来源平台
        # 2. 通过 ThinkingChainEmitter 记录
        # 3. 调用 Agent 执行
        # 4. 格式化结果为平台适配的消息
        # 5. 如果执行时间长，先发送"正在处理"通知
        # 6. 执行完成后推送结果
        
        platform = incoming.platform
        user_id = incoming.user_id
        text = incoming.text
        
        # 发送"正在处理"
        await self._adapters[platform].send_message(OutgoingMessage(
            platform=platform,
            user_id=user_id,
            text="收到，正在处理...",
            type=MessageType.TEXT,
        ))
        
        # 执行 Agent
        result = await self._agent.execute(text)
        
        # 格式化并推送结果
        if len(result) > 2000:
            # 长文本拆分
            for chunk in self._split_message(result, 2000):
                await self._adapters[platform].send_message(OutgoingMessage(
                    platform=platform,
                    user_id=user_id,
                    text=chunk,
                    type=MessageType.MARKDOWN,
                ))
        else:
            await self._adapters[platform].send_message(OutgoingMessage(
                platform=platform,
                user_id=user_id,
                text=result,
                type=MessageType.MARKDOWN,
            ))
        
        return OutgoingMessage(platform=platform, user_id=user_id, text=result)
```

---

## 总体实施时间线

```
Week 1-2:  ┌─ 技能注册中心 Phase 1 (CLI)
           ├─ 桌面操控 Phase 1 (pyautogui 回退层)
           └─ 思考链 Phase 1 (事件发射器)

Week 3-4:  ┌─ 技能注册中心 Phase 2 (注册服务)
           ├─ 桌面操控 Phase 2 (三层策略)
           ├─ 思考链 Phase 2 (集成引擎)
           └─ 多通道 Phase 1 (图形化面板)

Week 5-6:  ┌─ 技能注册中心 Phase 3 (前端市场)
           ├─ 桌面操控 Phase 3 (安全门禁)
           ├─ 思考链 Phase 3 (前端面板)
           └─ 多通道 Phase 2 (微信调度)

Week 7-8:  ┌─ 桌面操控 Phase 4 (DesktopAutomation 技能)
           ├─ 多通道 Phase 3 (统一路由)
           ├─ 集成测试
           └─ 文档与发布
```

### 依赖关系

```
思考链 Phase 1 (事件发射器)
    │
    ├──→ 思考链 Phase 2 (集成引擎) ──→ 思考链 Phase 3 (前端)
    │
    └──→ 多通道 Phase 3 (统一路由)    ←── 多通道 Phase 2 (微信)
                                         ←── 多通道 Phase 1 (面板)

桌面操控 Phase 1 (pyautogui) → Phase 2 (三层) → Phase 3 (安全) → Phase 4 (技能)

技能注册中心 Phase 1 → Phase 2 → Phase 3 (独立链路)
```

### 优先级建议

如果资源有限，按以下顺序推进：
1. **思考链 Phase 1-3**（3 周）—— 用户感知最直接，信任感提升最大
2. **多通道 Phase 1**（1 周）—— 前端图形化按钮，开发成本低、用户体验好
3. **桌面操控 Phase 1-2**（2 周）—— pyautogui 回退层 + 三层策略，快速形成能力
4. **技能注册中心 Phase 1-2**（4 周）—— CLI + 服务端，社区生态基础
5. **桌面操控 Phase 3-4**（3 周）—— 安全门禁是差异化核心
6. **多通道 Phase 2-3**（3 周）—— 微信调度打通，需要企业微信配置

---

## 预期成果对比

| 能力维度 | 当前状态 | 升级后 | WorkBuddy 水平 |
|---------|---------|--------|---------------|
| 技能数量 | 29 内置 | 29 + 社区贡献 | 5000+ |
| 技能安装 | 手动 | CLI 一键 + 前端市场 | ClawHub 市场 |
| 桌面操控 | UIA 仅 Windows | UIA + pyautogui + 视觉，全平台 | 全域操控 |
| 安全管控 | 子进程沙箱 | 操作预览 + 用户确认 + 录制 | 安全沙箱 + 熔断 |
| 执行可视化 | SSE 流式推送 | 思考链面板 + DAG + 进度条 | 执行步骤展示 |
| 输入方式 | 自然语言 | 自然语言 + 按钮 + 微信 | 自然语言 + 微信 |
| 微信调度 | 骨架代码 | 完整流程 | 已落地 |

---

## 附录 A：项目全景深度检查报告

> 2026-07-28 完成，覆盖全部 289 个 Python 文件（43,673 行）和 22 个前端文件（3,529 行）

### A.1 总体规模

| 维度 | 数量 |
|------|------|
| Python 文件 | 289 个 |
| Python 代码行 | ~43,673 行 |
| 前端文件 (TS/TSX) | 22 个 |
| 前端代码行 | ~3,529 行 |
| 测试文件 | 67 个 |
| 内置技能 | 29 个 |
| 前端组件 | 15 个 |

### A.2 全模块清单与成熟度评估

| 模块 | 行数 | 核心功能 | 成熟度 | 关键发现 |
|------|------|---------|--------|---------|
| **core/** | 6,662 | UnifiedAgent + AgentManager + Bootstrap + EventBus + Memory + Models + LLMFallback + Orchestrator + Skills + PluginManager | 85% | agent.py 950行，执行流程清晰：prepare→run_fc/text_tools→finalize→learning_loop；EventBus 已集成 |
| **core/fsm/** | 896 | 6状态FSM + Blackboard + Puppeteer | 70% | 状态机完整，Puppeteer 预留 pywinauto 插槽但未实现 |
| **core/planner/** | 256 | SpeculativePlanner 多步规划 | 65% | PlanStep/ExecutePlan 结构完善，但与 agent.py 的集成是松耦合 |
| **core/uia/** | 483 | UIAController + VisualRecognizer + HybridController + LinuxATSPI | 40% | Windows UIA 可用，Linux AT-SPI 占位，无 macOS 支持 |
| **engine/chart/** | 1,444 | 语义类型系统 + 布局引擎 + ChartCompiler + 双后端 | 80% | 已优化编译流水线，17.3x 推断提速 |
| **engine/anomaly/** | 305 | Z-score + Isolation Forest + 业务规则 | 70% | 多方法检测+严重度评分，功能完整 |
| **engine/forecasting/** | 597 | TrendForecaster + SeasonalityAnalyzer | 70% | 分解+回测+置信区间，无外部依赖 |
| **engine/olap/** | 768 | DataCube + Aggregator | 70% | drill/slice/dice/pivot 完整，滚动聚合+对比分析 |
| **engine/quality/** | 281 | DataQualityChecker | 65% | 完整性/一致性/时效性/有效性四维检查 |
| **engine/visualization/** | 378 | ChartGenerator + CJK字体配置 | 60% | 基础图表生成，与 chart/ 模块有功能重叠 |
| **rag/** | 1,955 | KBManager + VectorStore + Embedder + Retriever + Splitter + Hypergraph + Reranker + Evaluation | 80% | **最成熟的子系统**：Chroma向量存储+FTS5降级+混合检索+超图增强+评估指标 |
| **security/** | 1,678 | RBAC + PromptGuard + HardenedSandbox + AuditLogger + SecureVault + JWT + SecretResolver + SafeSubprocess | 80% | **企业级安全栈**：AES-256-GCM加密、seccomp系统调用过滤、prompt注入检测、完整审计链 |
| **enterprise/** | 2,374 | SSO + Billing + Backup + Webhooks + Health + AuditMiddleware + Quota/RateLimit + SecurityHeaders | 75% | SSO支持企业微信/飞书/Google/Azure四平台；计费+配额+限流完整 |
| **learning/** | 6,375 | Tracker→Evaluator→Reflector→Crystallizer→Nudge + SelfTuner + RealMetrics + GEP七件套 + L0/L1/L2外循环 | 75% | **最复杂的子系统**：完整的自进化闭环，GEP基因变异+选择+审计，L1沙箱验证+L2自动合并 |
| **multi_tenant/** | 2,581 | Isolation + RLS + Orgs + Users + RateLimit + SkillMarket + SharedMemory + AgentTemplates + CollabDashboard | 75% | 完整多租户：PostgreSQL RLS+应用层隔离+组织级技能市场+共享记忆+协作看板 |
| **observability/** | 990 | DegradationGuard + 结构化日志 + Prometheus + OpenTelemetry + 连接池 | 70% | **零依赖优雅降级设计**：所有组件缺失时自动降级而非崩溃 |
| **plugin/** | 1,497 | PluginSDK + Installer + EventBus + MCPManager + MCP/Sana适配器 | 65% | MCP管理器已实现发现/连接/工具注册，是技能生态的关键资产 |
| **document/** | 847 | DocLoader + DocParser + PostProcessor | 65% | MinerU AGPL隔离设计正确，LLM后处理提取结构化字段 |
| **integrations/** | 433 | MinerUClient + Ingest桥接 | 60% | CLI/REST双模式，ingest桥接RAG+L0 foraging |
| **im_gateway/** | 357 | IMAdapter + MessageRouter + 企业微信适配器 | 40% | 骨架完整，企业微信回调/推送未实现 |
| **i18n/** | 443 | I18nManager + Translator + SkillDesc | 60% | JSON本地化+LLM实时翻译，中英双语 |
| **community/** | 787 | SkillEntry + ValidationReport + Registry | 55% | 验证器完整，但无在线服务 |
| **sandbox/** | 107 | SandboxExecutor (委托safe_subprocess) | 50% | 轻量包装层 |
| **speech/** | 209 | TTS + STT | 40% | 优雅降级，功能基础 |
| **gep/** | 178 | LineageAudit | 55% | 外循环溯源审计 |
| **skills/builtin/** | 4,151 | 29个内置技能 | 80% | 覆盖数据分析/图表/文档/搜索/代码/系统等 |

### A.3 关键架构发现

#### 发现 1：前端技术栈确认——React + TypeScript + Zustand（非 Vue 3）

前序版本曾误记为 Vue 3，实际代码检查确认：
- `desktop/ui/src/App.tsx` — React JSX 语法
- `desktop/ui/src/stores/useStore.ts` — Zustand 状态管理
- 15 个组件均为 `.tsx` 文件
- UPGRADE_PLAN.md 中的前端代码示例使用 React JSX 语法，**与实际技术栈一致**

#### 发现 2：事件推送——SSE 而非 WebSocket

`desktop/server/api.py` 使用 Server-Sent Events (SSE) 实现流式响应 (`/api/chat/stream` → `text/event-stream`)，而非 WebSocket。WebSocket 仅用于 `core/sync_client.py` 的跨设备 SyncHub。思考链方案已修正为复用现有 SSE 通道。

#### 发现 3：自进化系统是核心差异化能力

learning/ 模块（6,375行）实现了完整的自进化闭环：
- **内循环**：Tracker → Evaluator → Reflector → Crystallizer → Nudge（运行时学习）
- **外循环 L0**：Forage（只读采集开源项目模式）
- **外循环 L1**：沙箱验证（crystallize → 注册 → pytest 验证）
- **外循环 L2**：自动合并（pre-merge 验证 → 安全合并到 master）
- **GEP 引擎**：7件套基因进化（拆解→封装→变异→评估→选择→审计）

这是 WorkBuddy 完全没有的能力——WorkBuddy 的 ClawHub 是静态技能市场，而 GleanChwah 能自动进化技能。

#### 发现 4：安全体系企业级完备

security/ 模块覆盖了 OWASP Top 10 的主要威胁：
- RBAC 权限矩阵（admin/operator/viewer × 11种资源）
- PromptGuard 注入检测（系统覆盖/上下文操纵/编码载荷）
- HardenedSandbox（内存限制+CPU限制+网络隔离+导入黑名单）
- SafeSubprocess（shell-free + seccomp 系统调用过滤）
- SecureVault（AES-256-GCM 加密存储）
- AuditLogger（全量审计+敏感字段脱敏）

#### 发现 5：MCP 生态集成已就绪

`plugin/mcp_manager.py` 已实现 MCP Server 的发现/连接/工具注册，`plugin/adapters/mcp_adapter.py` 实现了 MCP Client。这意味着 GleanChwah 可以直接接入 Anthropic MCP 生态，是技能注册中心的重要提升方向。

---

## 附录 B：四大升级方案提升空间分析

基于深度代码检查，识别出 15 个提升空间，按影响优先级分为 P0/P1/P2/P3 四级。

### B.1 提升空间优先级矩阵

| 编号 | 提升点 | 影响范围 | 实现难度 | 优先级 |
|------|--------|---------|---------|--------|
| 1 | 思考链复用 Observability 基础设施 | 架构 | 低 | **P0** |
| 2 | SafetyGate 集成现有 Security 模块 | 架构 | 低 | **P0** |
| 5 | 思考链用 SSE 替代 WebSocket | 架构 | 低 | **P0**（已修正） |
| 4 | 技能市场复用 multi_tenant/skill_market.py | 架构 | 中 | **P0** |
| 3 | 技能注册中心兼容 MCP 协议 | 生态 | 中 | **P1** |
| 6 | 思考链与 Learning Loop 双向集成 | 功能 | 中 | **P1** |
| 7 | 思考链融合 DAG 可视化 | UX | 中 | **P1** |
| 11 | 新组件注册 DegradationGuard | 可靠性 | 低 | **P1** |
| 8 | 四大升级 i18n 集成 | 国际化 | 低 | **P1** |
| 9 | Enterprise 功能集成 | 企业级 | 中 | **P2** |
| 10 | Observability 指标规划 | 可观测 | 低 | **P2** |
| 13 | GEP 进化技能入注册中心 | 差异化 | 中 | **P2** |
| 12 | macOS 桌面操控支持 | 平台覆盖 | 中 | **P2** |
| 14 | 测试策略规划 | 质量保证 | 低 | **P2** |
| 15 | Document → 技能自动通道 | 自动化 | 高 | **P3** |

### B.2 P0 级提升（架构级，必须修复）

#### 提升 1：思考链复用 Observability 基础设施

**现状**：方案从零创建 `ThinkingChainEmitter`，但项目已有：
- `observability/tracing.py` — `trace()` 上下文管理器，支持 OpenTelemetry
- `observability/degradation.py` — `DegradationGuard` 健康状态追踪
- `agent.py._publish_event()` — 已集成 EventBus 发布

**提升建议**：ThinkingChainEmitter 应继承/包装 `trace()` 装饰器，将思考链事件同时作为 trace span 记录。这样思考链不仅能驱动前端 UI，还能接入 OpenTelemetry 分布式追踪。DegradationGuard 应包裹思考链发射器——如果 SSE 断开，Agent 仍正常执行。

**代码变更**：

```python
# core/thinking_chain.py 增加
from gleanchwah.observability.tracing import trace
from gleanchwah.observability.degradation import DegradationGuard

class ThinkingChainEmitter:
    def __init__(self, event_bus: EventBus):
        self._event_bus = event_bus
        self._guard = DegradationGuard("thinking_chain", timeout_s=5)
        # ...

    def _emit(self, event: ThinkingEvent) -> None:
        with self._guard:
            self._events.append(event)
            self._event_bus.publish("thinking_chain", event)
        # trace span（可选，当 opentelemetry 可用时自动激活）
        with trace(f"thinking.{event.event_type.value}"):
            pass  # span 自动记录耗时
```

#### 提升 2：SafetyGate 集成现有 Security 模块

**现状**：方案创建独立的 `safety_gate.py`，但项目已有：
- `security/rbac.py` — 完整的权限矩阵（admin/operator/viewer × 11种资源）
- `security/hardened_sandbox.py` — BLOCKED_IMPORTS、资源限制、网络隔离
- `security/audit.py` — SQLite 审计日志（含脱敏）
- `security/prompt_guard.py` — 注入检测

**提升建议**：SafetyGate 应调用 `rbac.require_permission("desktop", "interactive")` 做权限检查，操作日志写入 `AuditLogger`，应用白名单/黑名单复用 `HardenedSandbox.BLOCKED_IMPORTS` 的模式。

**代码变更**：

```python
# core/uia/safety_gate.py 修改
from gleanchwah.security.rbac import require_permission, Role
from gleanchwah.security.audit import AuditLogger
from gleanchwah.security.hardened_sandbox import HardenedSandbox

class SafetyGate:
    def __init__(self, audit_logger: AuditLogger | None = None):
        self._audit = audit_logger or AuditLogger()
        # 复用 HardenedSandbox 的黑名单模式
        self._app_blacklist = HardenedSandbox.BLOCKED_IMPORTS

    async def request_permission(
        self, action: str, target: str, user_role: str = "operator"
    ) -> bool:
        # 1. RBAC 权限检查
        if action in self.PERMISSION_LEVELS["destructive"]:
            if user_role != Role.ADMIN:
                self._audit.log(action="desktop_automation",
                               detail=f"Blocked: {action} requires admin role")
                return False

        # 2. 应用黑名单检查
        target_lower = target.lower()
        for blocked in self._app_blacklist:
            if blocked in target_lower:
                self._audit.log(action="desktop_automation",
                               detail=f"Blocked: {target} in blacklist")
                return False

        # 3. 用户确认（read_only 类操作跳过确认）
        if action in self.PERMISSION_LEVELS["read_only"]:
            return True

        # 4. 操作预览 + 用户确认
        approved = await self._push_confirmation(action, target)
        self._audit.log(action="desktop_automation",
                       detail=f"{action} on {target}: {'approved' if approved else 'denied'}")
        return approved
```

#### 提升 4：技能市场复用 multi_tenant/skill_market.py

**现状**：方案 Phase 2 创建独立的 Registry Server，但 `multi_tenant/skill_market.py` 已实现 org-scoped 技能市场（发布/发现/安装/评分/版本历史）。

**提升建议**：扩展 skill_market.py 从 org-scoped 升级为 public + org-scoped 两层。public 层即社区注册中心，org-scoped 层即组织内部市场。

**代码变更**：

```python
# multi_tenant/skill_market.py 扩展
class SkillMarket:
    def __init__(self, org_id: int | None = None):
        self._org_id = org_id  # None = public registry, int = org-scoped

    def publish(self, skill: SkillEntry, publisher_id: int) -> str:
        """发布技能到 public 或 org 市场"""
        scope = "public" if self._org_id is None else f"org:{self._org_id}"
        # ...

    def search(self, query: str, scope: str = "all") -> list[SkillEntry]:
        """搜索技能——all/public/org"""
        if scope == "all":
            return self._search_public(query) + self._search_org(query)
        elif scope == "public":
            return self._search_public(query)
        else:
            return self._search_org(query)
```

### B.3 P1 级提升（功能增强，强烈建议）

#### 提升 3：技能注册中心兼容 MCP 协议

**现状**：方案设计独立的 Registry Server + REST API，但项目已有 `plugin/mcp_manager.py`（MCP Server 发现/连接/工具注册）。

**提升建议**：技能注册中心应同时暴露 MCP 协议接口，使 GleanChwah 技能能被其他 MCP 兼容客户端（如 Claude Desktop、Goose）发现和调用。反过来，外部 MCP Server 的工具也能在技能市场中被搜索到。

#### 提升 6：思考链与 Learning Loop 双向集成

**现状**：方案中思考链仅做展示，但 `learning/loop.py` 已有 Tracker → Evaluator → Reflector 闭环。

**提升建议**：
- 用户在思考链面板中取消/修改某个步骤 → 作为负反馈信号传入 Evaluator
- 用户展开/折叠某个步骤 → 作为关注度信号传入 Tracker
- 思考链事件流本身作为 ExecutionTrace 的富化版本传入 Crystallizer

#### 提升 7：思考链融合 DAG 可视化

**现状**：方案提议独立的 ThinkingChainPanel，但 `learning/dag_viz.py` 已生成 DAG 结构（DAGNode/DAGEdge），`OrchestratorDAG.tsx` 已渲染 DAG。

**提升建议**：思考链的步骤树和 Orchestrator 的 DAG 应统一为一张可交互图——单 Agent 任务显示为线性步骤树，多 Agent 编排任务显示为 DAG，用户可缩放/折叠。避免两个割裂的可视化面板。

#### 提升 8：四大升级 i18n 集成

**现状**：项目有完整 i18n 体系（`i18n/manager.py` + `i18n/translator.py` LLM实时翻译），但方案中所有新组件的文案都是硬编码中文/英文。

**提升建议**：
- 技能市场的技能描述通过 `i18n/skill_desc.py` 本地化
- 思考链事件的 title/detail 通过 `Translator` 实时翻译
- 安全门禁的确认提示使用 `_()` 快捷函数
- 快捷按钮的标签使用 i18n key

#### 提升 11：新组件注册 DegradationGuard

**现状**：`observability/degradation.py` 的设计理念是"每个可独立失败的组件都应用 DegradationGuard 包裹"，但方案中新组件未提及。

**提升建议**：四大升级的每个新组件都应注册 DegradationGuard——注册中心离线时本地技能可用，pyautogui 缺失时 UIA 可用，思考链 SSE 断开时 Agent 正常执行，IM 网关宕机时直聊可用。

### B.4 P2 级提升（完善性增强）

#### 提升 9：Enterprise 功能集成

**现状**：enterprise/ 模块（SSO/Billing/Webhooks/Quota/RateLimit）完备，但方案未提及集成。

**提升建议**：
- 技能注册中心使用 SSO 认证社区贡献者身份
- 桌面操控操作消耗 Billing 配额（按操作类型计费）
- 技能发布/安装触发 Webhook 通知
- IM 网关消息受 RateLimit 管控

#### 提升 10：Observability 指标规划

**现状**：`observability/metrics.py` 已实现 Prometheus 指标，但方案中新组件无指标规划。

**提升建议**：
- 技能注册中心：下载量、安装成功率、验证通过率
- 桌面操控：操作次数、成功率、平均耗时、门禁批准率
- 思考链：事件发射率、面板展开率
- IM 网关：消息数、平均响应时间、平台分布

#### 提升 12：macOS 桌面操控支持

**现状**：方案架构图仅列 Windows(pywinauto) 和 Linux(pyatspi)，未提及 macOS。

**提升建议**：增加 macOS 后端——pyautogui（基础操控）+ pyobjc/AppScript（Accessibility API）。复用 `LinuxATSPIBackend` 的 Protocol 模式创建 `MacOSAXBackend`。

#### 提升 13：GEP 自进化技能与注册中心集成

**现状**：GEP 引擎能自动生成技能变体（CapsuleBuilder → MutationEngine → SelectionEngine），但注册中心方案仅考虑人工发布。

**提升建议**：注册中心支持"进化技能"类型——带有 lineage_id 和 fitness_score，展示进化路径。这是 GleanChwah 相对 WorkBuddy 静态市场的核心差异化优势。

#### 提升 14：测试策略

**现状**：项目有 67 个测试文件，遵循 `test_phase*.py` 命名规范，但方案未规划测试。

**提升建议**：每个 Phase 交付物配套测试文件，沿用现有命名（如 `test_upgrade_skill_registry.py`、`test_upgrade_safety_gate.py`）。SafetyGate 的测试应覆盖所有权限级别和边界条件。

### B.5 P3 级提升（远期优化）

#### 提升 15：Document Pipeline → 技能注册自动通道

**现状**：document/ 模块能从文档提取结构化字段，learning/forage/ 能从开源项目采集模式并 crystallize 为技能，但注册中心方案仅支持手动 SDK 发布。

**提升建议**：注册中心支持从 foraged note 自动生成技能条目（已有 `crystallizer.py` 的 `SKILL_MD_TEMPLATE`），形成"文档 → 解析 → 采集 → 结晶 → 注册"的自动化通道。

### B.6 提升空间对原方案的影响估算

| 影响类别 | 原方案工作量 | 提升后工作量 | 节省 |
|---------|------------|------------|------|
| 思考链（方案三） | 4 周 | 3 周 | 25%（复用 observability + SSE + DAG） |
| 桌面操控（方案二） | 5 周 | 4 周 | 20%（复用 security + DegradationGuard） |
| 技能注册中心（方案一） | 6 周 | 4.5 周 | 25%（复用 skill_market + MCP） |
| 多通道（方案四） | 4 周 | 3.5 周 | 12%（复用 enterprise SSO + webhooks） |
| **合计** | **19 周** | **15 周** | **~21%** |

### B.7 修订后优先级建议

基于提升空间分析，更新实施优先级：

1. **思考链 Phase 1-3**（3 周 → 2.5 周）—— 复用 observability/tracing + SSE，用户感知最直接
2. **多通道 Phase 1**（1 周）—— 前端图形化按钮，开发成本低
3. **桌面操控 Phase 1-2**（2 周）—— pyautogui 回退层 + 三层策略
4. **技能注册中心 Phase 1-2**（4 周 → 3 周）—— 复用 skill_market.py + MCP 兼容
5. **桌面操控 Phase 3-4**（3 周 → 2.5 周）—— SafetyGate 集成 security/
6. **多通道 Phase 2-3**（3 周 → 2.5 周）—— 复用 enterprise SSO + webhooks

**总计：15 周（原 19 周，节省约 21%）**

---

## 附录 C：修订后的预期成果对比

| 能力维度 | 当前状态 | 原方案升级后 | 深度检查后修订 | WorkBuddy 水平 |
|---------|---------|------------|--------------|---------------|
| 技能数量 | 29 内置 | 29 + 社区贡献 | 29 + 社区 + MCP 生态 + GEP 进化 | 5000+ |
| 技能安装 | 手动 | CLI + 前端市场 | CLI + 前端 + 复用 skill_market + MCP 互通 | ClawHub 市场 |
| 桌面操控 | UIA 仅 Windows | UIA + pyautogui + 视觉 | 同左 + SafetyGate 集成 RBAC/审计/seccomp | 全域操控 |
| 安全管控 | 子进程沙箱 | 独立安全门禁 | 安全门禁复用 security/ 全栈（RBAC+审计+HardenedSandbox） | 安全沙箱 + 熔断 |
| 执行可视化 | SSE 流式推送 | 思考链面板 + WebSocket | 思考链面板 + SSE + 融合 DAG + OpenTelemetry trace | 执行步骤展示 |
| 输入方式 | 自然语言 | 自然语言 + 按钮 + 微信 | 同左 + 企业 SSO + Webhook 通知 | 自然语言 + 微信 |
| 微信调度 | 骨架代码 | 完整流程 | 完整流程 + 复用 enterprise/sso + webhooks | 已落地 |
| i18n | 中英双语 | 未规划 | 全部新组件 i18n 集成（JSON + LLM 实时翻译） | 中文 |
| 自进化 | 完整闭环 | 未集成 | GEP 进化技能入注册中心（差异化优势） | 无 |
| 可观测性 | Prometheus + OTel | 未规划 | 全部新组件注册 DegradationGuard + Prometheus 指标 | 基础监控 |

---

## 附录 D：SSO 模块深度检查与升级建议

> 2026-07-28 完成，覆盖 `enterprise/sso.py`（321行）、`enterprise/sso_routes.py`（180行）、`security/jwt.py`（264行）、`im_gateway/wechat_work.py`（140行）

### D.1 现状概述

SSO 模块实现了多 IdP（企业微信/飞书/Google/Microsoft）的 OAuth2 登录流程，包含统一的 `SSOManager`、FastAPI 路由、JWT 令牌签发/验证、以及 mock 模式用于本地开发。整体架构清晰，但存在 **1 个运行时阻断性 Bug** 和多个安全/功能缺陷。

### D.2 问题清单

#### 阻断性问题（P0-Critical）

**问题 1：JWT 方法名不匹配——SSO 登录会直接崩溃**

`sso_routes.py` 第 135-136 行调用 `jwt_mgr.issue_access_token()` 和 `jwt_mgr.issue_refresh_token()`，但 `jwt.py` 中实际方法名是 `create_access_token()` 和 `create_refresh_token()`。这意味着**任何 SSO 回调都会抛出 AttributeError**。

```python
# sso_routes.py 第 135 行（当前——错误的）
access_token = jwt_mgr.issue_access_token(username, role=Role.OPERATOR)
refresh_token = jwt_mgr.issue_refresh_token(username)

# jwt.py 第 105 行（实际定义）
def create_access_token(self, username: str, role: str = Role.VIEWER) -> str:
def create_refresh_token(self, username: str) -> str:
```

**修复方案**：在 `JWTManager` 上添加 `issue_access_token` / `issue_refresh_token` 作为 `create_access_token` / `create_refresh_token` 的别名（向后兼容），或直接修正 `sso_routes.py` 的调用。

```python
# 方案 A：JWTManager 添加别名（推荐，向后兼容）
class JWTManager:
    # 保留原方法
    def create_access_token(self, username: str, role: str = Role.VIEWER) -> str: ...
    def create_refresh_token(self, username: str) -> str: ...

    # 添加别名
    issue_access_token = create_access_token
    issue_refresh_token = create_refresh_token
```

#### 安全性问题（P0/P1）

**问题 2：State 存储仅内存——多实例部署会失效**

`_state_store` 是模块级 `dict`，注释写"prod: Redis"但无 Redis 实现。在多进程/多实例部署中，OAuth state 在 A 实例生成、B 实例消费时会找不到——导致 CSRF 保护失效或登录失败。

```python
# 当前实现（仅内存）
_state_store: dict[str, dict[str, Any]] = {}
```

**修复方案**：抽象 `StateStore` 接口，提供内存/Redis 双实现：

```python
from abc import ABC, abstractmethod

class StateStore(ABC):
    @abstractmethod
    def put(self, state: str, provider: str, ttl: int) -> None: ...
    @abstractmethod
    def consume(self, state: str) -> str | None: ...

class InMemoryStateStore(StateStore):
    """单进程开发环境"""
    def __init__(self):
        self._store: dict[str, dict[str, Any]] = {}
    # ...

class RedisStateStore(StateStore):
    """多实例生产环境"""
    def __init__(self, redis_url: str):
        import redis
        self._redis = redis.from_url(redis_url)
    def put(self, state: str, provider: str, ttl: int):
        self._redis.setex(f"sso:state:{state}", ttl, provider)
    def consume(self, state: str) -> str | None:
        provider = self._redis.getdel(f"sso:state:{state}")
        return provider.decode() if provider else None
```

**问题 3：无 PKCE 支持——公共客户端不安全**

OAuth2 PKCE（Proof Key for Code Exchange）是保护公共客户端（桌面应用、移动端）免受授权码拦截的标准机制。当前 `authorize_url()` 不生成 `code_challenge`，Electron 桌面应用属于公共客户端，存在安全风险。

**修复方案**：

```python
import hashlib, base64, secrets

def _generate_pkce() -> tuple[str, str]:
    """生成 PKCE code_verifier 和 code_challenge"""
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()
    ).rstrip(b"=").decode()
    return verifier, challenge

# authorize_url() 中增加 PKCE 参数
def authorize_url(self, provider: str, state: str | None = None) -> tuple[str, str]:
    verifier, challenge = _generate_pkce()
    params["code_challenge"] = challenge
    params["code_challenge_method"] = "S256"
    # 将 verifier 存入 state_store，callback 时取出验证
    return url, verifier
```

**问题 4：企业微信 OAuth 流程不正确**

当前 `_wecom_config` 的 `token_url` 指向 `https://qyapi.weixin.qq.com/cgi-bin/gettoken`，这是**应用 access_token 获取接口**（需要 corpid + corpsecret），而非 OAuth2 授权码交换接口。企业微信的 OAuth2 流程实际上是：

1. 用 corpid + corpsecret 调用 `gettoken` 获取应用 access_token（企业级）
2. 用应用 access_token + 用户 code 调用 `getuserinfo` 获取 userid
3. 用应用 access_token + userid 调用 `user/get` 获取用户详情

这与标准 OAuth2（code → token → userinfo）的流程不同。当前 `_exchange_code()` 用标准 OAuth2 的 `grant_type=authorization_code` 方式去请求 `gettoken`，参数完全不匹配。

**修复方案**：为企业微信实现专门的 callback 处理逻辑：

```python
async def _wecom_callback(cfg: OAuthConfig, code: str) -> dict[str, Any]:
    """企业微信专用回调——两步获取用户信息"""
    import httpx
    async with httpx.AsyncClient(timeout=10) as client:
        # Step 1: 获取应用 access_token
        resp = await client.get(cfg.token_url, params={
            "corpid": cfg.client_id,       # corpid
            "corpsecret": cfg.client_secret,  # corpsecret
        })
        resp.raise_for_status()
        app_token = resp.json().get("access_token")
        if not app_token:
            raise ValueError("WeCom: failed to get application access_token")

        # Step 2: 用 code 换取 userid
        resp = await client.get(cfg.userinfo_url, params={
            "access_token": app_token,
            "code": code,
        })
        resp.raise_for_status()
        data = resp.json()
        userid = data.get("UserId") or data.get("OpenId")
        if not userid:
            raise ValueError("WeCom: no userid in response")

        # Step 3: 获取用户详情（可选，需要通讯录权限）
        detail_url = "https://qyapi.weixin.qq.com/cgi-bin/user/get"
        resp = await client.get(detail_url, params={
            "access_token": app_token,
            "userid": userid,
        })
        detail = resp.json() if resp.status_code == 200 else {}
        return {
            "sub": userid,
            "name": detail.get("name", userid),
            "email": detail.get("email") or detail.get("biz_mail") or f"{userid}@wecom.local",
            "provider": "wecom",
        }
```

**问题 5：SSO 登录无审计记录**

SSO 登录/失败事件未写入 `AuditLogger`，也未发布到 `EventBus`。安全合规要求所有认证事件必须有审计记录。

**修复方案**：在 `sso_routes.py` 的 callback 中增加审计：

```python
from gleanchwah.security.audit import AuditLogger

_audit = AuditLogger()

@router.get("/callback/{provider}")
async def callback(provider: str, code: str, state: str = ""):
    try:
        user_info = await sso.callback(provider, code=code, state=state)
        _audit.log(action="sso_login", user=user_info.get("email", ""),
                    detail=f"SSO login via {provider}: success")
    except ValueError as e:
        _audit.log(action="sso_login_failed", user="",
                    detail=f"SSO login via {provider} failed: {e}")
        raise
```

**问题 6：Access Token 不可撤销**

JWT access token 在过期前无法撤销。如果用户在 IdP 登出或账号被禁用，本地 JWT 仍然有效。`jwt.py` 有 refresh token 撤销机制，但缺少 access token 黑名单。

**修复方案**：在 `JWTManager` 中增加 jti 黑名单：

```python
class JWTManager:
    def __init__(self, ...):
        # ...
        self._revoked_jtis: set[str] = set()  # 内存（或 Redis）

    def revoke_access_token(self, token: str) -> None:
        payload = self._unsign(token)
        if payload:
            self._revoked_jtis.add(payload.jti)

    def verify(self, token: str) -> TokenPayload | None:
        payload = self._unsign(token)
        if payload and payload.jti in self._revoked_jtis:
            return None  # 已撤销
        # ...
```

#### 功能缺陷（P1/P2）

**问题 7：无账号关联机制——SSO 用户会产生重复账号**

当用户先用邮箱密码注册，后通过 SSO 登录时，`callback()` 中 `get_by_email` 查找可能找不到（SSO 邮箱与注册邮箱不同），导致创建第二个账号。缺少"将 SSO 身份关联到已有账号"的流程。

**修复方案**：在 `users` 表增加 `external_identities` 关联表：

```sql
CREATE TABLE IF NOT EXISTS external_identities (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id),
    provider    TEXT NOT NULL,   -- wecom/feishu/google/microsoft
    external_sub TEXT NOT NULL,  -- IdP 返回的 sub/openid
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(provider, external_sub)
);
CREATE INDEX idx_ext_identities ON external_identities(provider, external_sub);
```

`SSOManager.callback()` 中先查 `external_identities`，找到则关联到已有用户，找不到再自动注册。

**问题 8：所有 SSO 用户固定为 OPERATOR 角色**

`sso_routes.py` 第 135 行硬编码 `role=Role.OPERATOR`，无法根据 IdP 中的用户角色/组进行映射。企业管理员在 IdP 中设置的部门/角色信息被忽略。

**修复方案**：增加 provider → role 映射规则：

```python
class SSORoleMapping:
    """将 IdP 用户属性映射为 GleanChwah 角色"""

    # 企业微信：根据部门映射
    WECOM_DEPT_MAP = {
        1: Role.ADMIN,       # 总部 → admin
        2: Role.OPERATOR,    # 业务部门 → operator
    }

    # Google：根据 org unit 映射
    GOOGLE_ORG_MAP = {
        "/admin": Role.ADMIN,
        "/staff": Role.OPERATOR,
    }

    @classmethod
    def resolve_role(cls, provider: str, user_info: dict) -> str:
        if provider == "wecom":
            dept = user_info.get("department", [])
            if isinstance(dept, list) and dept:
                return cls.WECOM_DEPT_MAP.get(dept[0], Role.VIEWER)
        elif provider == "google":
            org = user_info.get("hd", "")
            return cls.GOOGLE_ORG_MAP.get(org, Role.VIEWER)
        return Role.OPERATOR  # 默认
```

**问题 9：无 IdP 组织映射——所有用户进入 default_org_id=1**

多租户场景下，不同企业/组织的用户应进入各自的 org_id。当前所有 SSO 用户都分配到 `default_org_id=1`。

**修复方案**：根据 IdP 的 tenant/domain 信息映射 org_id：

```python
# SSOManager 中增加
def __init__(self, org_resolver: Callable[[str, dict], int] | None = None):
    self._org_resolver = org_resolver or self._default_org_resolver

def _default_org_resolver(self, provider: str, user_info: dict) -> int:
    """根据 IdP 信息解析用户所属组织"""
    # Google: 使用 hd (hosted domain) 区分组织
    if provider == "google":
        hd = user_info.get("hd", "")
        return self._hd_to_org.get(hd, self._default_org_id)
    # 企业微信：根据 corpid 区分企业
    if provider == "wecom":
        return self._corpid_to_org.get(
            user_info.get("corpid", ""), self._default_org_id
        )
    return self._default_org_id
```

**问题 10：缺少钉钉（DingTalk）IdP**

`webhooks.py` 已支持钉钉推送通知，但 SSO 不支持钉钉登录。钉钉是中国市场主流的企业 IM，应作为一等 IdP 支持。

**修复方案**：

```python
def _dingtalk_config(client_id: str, client_secret: str, redirect_uri: str) -> OAuthConfig:
    return OAuthConfig(
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=redirect_uri,
        authorize_url="https://login.dingtalk.com/oauth2/auth",
        token_url="https://api.dingtalk.com/v1.0/oauth2/userAccessToken",
        userinfo_url="https://api.dingtalk.com/v1.0/contact/users/me",
        scopes=["openid"],
    )

_PROVIDER_FACTORIES["dingtalk"] = _dingtalk_config
```

**问题 11：企业微信消息加解密未实现**

`wechat_work.py` 的 `verify_url()` 直接返回 `echostr` 未经解密，`handle_callback()` 未解密消息体。注释标注 TODO，但这是企业微信回调的必要步骤。

**修复方案**：集成 `WXBizMsgCrypt`（或使用 `pycryptodome` 自行实现 AES-CBC 解密）：

```python
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

class WXBizMsgCrypt:
    """企业微信消息加解密——AES-CBC-256"""

    def __init__(self, token: str, encoding_aes_key: str, corpid: str):
        self._key = base64.b64decode(encoding_aes_key + "=")
        self._corpid = corpid
        self._token = token

    def decrypt(self, encrypted: str) -> str:
        """解密企业微信回调消息"""
        ciphertext = base64.b64decode(encrypted)
        iv = self._key[:16]
        cipher = Cipher(algorithms.AES(self._key), modes.CBC(iv))
        decryptor = cipher.decryptor()
        plain = decryptor.update(ciphertext) + decryptor.finalize()
        # 去除 PKCS7 padding
        pad_len = plain[-1]
        content = plain[:-pad_len]
        # 解析 XML：16字节随机串 + 4字节消息长度 + 消息体 + corpid
        msg_len = int.from_bytes(content[16:20], "big")
        msg = content[20:20+msg_len].decode()
        return msg
```

**问题 12：企业微信 IM 适配器用 urllib 而非 httpx**

`wechat_work.py` 的 `send()` 使用 `urllib.request`，与 SSO 模块的 `httpx` 不一致，且 `urllib` 不支持 async、连接池和超时控制。

**修复方案**：统一使用 `httpx.AsyncClient`：

```python
async def send(self, msg: OutgoingMessage) -> bool:
    import httpx
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(
            f"https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key={self._webhook_key}",
            json={"msgtype": "text", "text": {"content": msg.content}},
        )
        result = resp.json()
        return result.get("errcode") == 0
```

**问题 13：无 OIDC Discovery 支持**

每个 IdP 的端点 URL 硬编码在 preset 函数中。标准 OIDC 支持通过 `.well-known/openid-configuration` 自动发现端点，减少配置量和维护成本。

**修复方案**：

```python
async def discover_oidc(issuer: str) -> OAuthConfig:
    """通过 OIDC discovery 自动配置 provider"""
    import httpx
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(f"{issuer}/.well-known/openid-configuration")
        resp.raise_for_status()
        cfg = resp.json()
        return OAuthConfig(
            authorize_url=cfg["authorization_endpoint"],
            token_url=cfg["token_endpoint"],
            userinfo_url=cfg["userinfo_endpoint"],
            scopes=cfg.get("scopes_supported", ["openid", "profile", "email"]),
        )
```

**问题 14：无 SLO（Single Logout）**

用户在 IdP 登出后，GleanChwah 的 JWT 仍然有效。缺少 OIDC back-channel logout 或 RP-initiated logout 支持。

**修复方案**：

```python
# 增加 logout 端点
@router.get("/logout")
async def sso_logout(
    id_token_hint: str = Query(""),
    post_logout_redirect_uri: str = Query(""),
):
    """RP-initiated logout"""
    if id_token_hint:
        payload = jwt_mgr.verify(id_token_hint)
        if payload:
            jwt_mgr.revoke_access_token(id_token_hint)
            jwt_mgr.logout(payload.sub)
    if post_logout_redirect_uri:
        return RedirectResponse(url=post_logout_redirect_uri)
    return {"status": "logged_out"}
```

**问题 15：SSO 端点无限流保护**

`enterprise/rate_limit_middleware.py` 已实现 IP/用户级限流，但 SSO 的 `/api/sso/callback` 和 `/api/sso/authorize` 端点未纳入限流范围，容易被暴力探测。

**修复方案**：在 SSO 路由上添加限流装饰器，或在 `rate_limit_middleware.py` 的路径规则中增加 SSO 端点：

```python
# rate_limit_middleware.py 中增加
PROTECTED_PATHS = [
    "/api/sso/callback",   # 防止 callback 暴力探测
    "/api/sso/authorize",  # 防止 authorize DDoS
    "/api/auth/login",     # 防止密码暴力破解
    "/api/auth/refresh",   # 防止 refresh token 暴力
]
```

### D.3 升级优先级与工作量估算

| 编号 | 问题 | 优先级 | 工作量 | 影响范围 |
|------|------|--------|--------|---------|
| 1 | JWT 方法名不匹配 | **P0-Critical** | 0.5h | SSO 登录完全不可用 |
| 2 | State 存储仅内存 | **P0** | 4h | 多实例部署失效 |
| 4 | 企业微信 OAuth 流程错误 | **P0** | 8h | 企业微信登录不可用 |
| 5 | SSO 无审计记录 | **P0** | 2h | 安全合规不达标 |
| 3 | 无 PKCE 支持 | **P1** | 4h | 桌面客户端安全风险 |
| 6 | Access Token 不可撤销 | **P1** | 4h | 登出后 token 仍有效 |
| 7 | 无账号关联机制 | **P1** | 6h | 重复账号 |
| 8 | 角色硬编码 | **P1** | 4h | 权限管理不灵活 |
| 11 | 消息加解密未实现 | **P1** | 6h | 企业微信回调不安全 |
| 15 | SSO 端点无限流 | **P1** | 2h | 暴力探测风险 |
| 9 | 无 IdP 组织映射 | **P2** | 6h | 多租户 SSO 不完整 |
| 10 | 缺少钉钉 IdP | **P2** | 4h | 钉钉用户无法 SSO |
| 12 | IM 适配器用 urllib | **P2** | 2h | 技术栈不一致 |
| 13 | 无 OIDC Discovery | **P2** | 4h | 配置维护成本高 |
| 14 | 无 SLO | **P2** | 4h | 登出不同步 |

**P0 合计：~14.5h（2 个工作日）**
**P0+P1 合计：~42.5h（约 5.5 个工作日）**
**全部合计：~62.5h（约 8 个工作日）**

### D.4 建议实施路径

```
Phase 1 — 阻断性修复（2 天）
  ├── 修复 JWT 方法名不匹配（0.5h）
  ├── 修复企业微信 OAuth 流程（8h）
  ├── 增加 SSO 审计日志（2h）
  └── State 存储抽象 + Redis 实现（4h）

Phase 2 — 安全加固（3.5 天）
  ├── PKCE 支持（4h）
  ├── Access Token 黑名单（4h）
  ├── 账号关联机制（6h）
  ├── SSO 端点限流（2h）
  ├── 角色映射（4h）
  └── 企业微信消息加解密（6h）

Phase 3 — 功能完善（2.5 天）
  ├── IdP 组织映射（6h）
  ├── 钉钉 IdP 支持（4h）
  ├── IM 适配器迁移 httpx（2h）
  ├── OIDC Discovery（4h）
  └── SLO 单点登出（4h）
```

### D.5 与四大升级方案的关联

SSO 模块的升级与四大升级方案有多处交叉：

| 关联点 | 关联方案 | 说明 |
|--------|---------|------|
| SSO 认证技能贡献者 | 方案一（技能注册中心） | 注册中心需要认证社区开发者身份，复用 SSO 登录 |
| 企业微信 OAuth 修复 | 方案四（多通道输入） | 企业微信 SSO 和 IM 网关共享 corpid/corpsecret 配置，修复 SSO 同时打通 IM 网关 |
| 角色映射 | 方案二（桌面操控） | SafetyGate 的权限检查依赖正确的用户角色，SSO 角色映射修复后 SafetyGate 才能准确授权 |
| 账号关联 | 全部方案 | 所有用户交互（技能安装/桌面操控/IM 消息）都依赖统一的用户身份 |
| 审计日志 | 方案二（安全门禁） | SafetyGate 操作日志和 SSO 登录日志应统一写入 AuditLogger |
| 限流保护 | 方案四（IM 网关） | IM 回调端点和 SSO 回调端点共享限流策略 |

---

## 附录 E：P0 级提升点汇总

> 汇集附录 B（四大升级提升空间）和附录 D（SSO 模块）的全部 P0 级问题，共 8 项。

### E.1 全量 P0 汇总表

| 编号 | 来源 | 问题 | 现状 | 影响 | 修复方案 | 工作量 | 状态 |
|------|------|------|------|------|---------|--------|------|
| B-1 | 附录 B-提升1 | 思考链从零创建 ThinkingChainEmitter，未复用 Observability | 项目已有 `tracing.py`(trace 装饰器+OTel)、`DegradationGuard`、`agent.py._publish_event()` | 重复造轮子，SSE 断开时 Agent 可能崩溃 | ThinkingChainEmitter 包装 `trace()` 装饰器 + DegradationGuard 包裹发射器 | 4h | 待实施 |
| B-2 | 附录 B-提升2 | SafetyGate 独立创建，未集成现有 Security 模块 | 项目已有 RBAC 权限矩阵、HardenedSandbox 黑名单、AuditLogger 审计日志 | 重复造轮子，安全策略不统一 | SafetyGate 调用 `rbac.require_permission()` + 复用 `HardenedSandbox.BLOCKED_IMPORTS` + 写入 `AuditLogger` | 4h | 待实施 |
| B-5 | 附录 B-提升5 | 思考链方案使用 WebSocket，但 desktop server 用 SSE | `/api/chat/stream` 使用 `text/event-stream`，无 WebSocket 端点 | 技术栈不一致，前端需维护两套连接 | 改用 SSE 端点 `/api/thinking/stream` + 前端 `EventSource` | 2h | **已修正** |
| B-4 | 附录 B-提升4 | 技能注册中心新建独立 Registry Server，未复用 skill_market.py | `multi_tenant/skill_market.py` 已实现发布/发现/安装/评分/版本历史 | 两套平行技能市场系统，维护成本翻倍 | 扩展 skill_market.py 支持 public + org-scoped 两层 | 8h | 待实施 |
| D-1 | 附录 D-问题1 | `sso_routes.py` 调用 `issue_access_token()` 但 `jwt.py` 定义的是 `create_access_token()` | 方法名不匹配 | **SSO 登录直接崩溃**，任何 IdP 回调抛出 AttributeError | JWTManager 添加方法别名 或 修正 sso_routes.py 调用 | 0.5h | 待实施 |
| D-2 | 附录 D-问题2 | State 存储仅内存 `dict`，无 Redis 实现 | `_state_store` 模块级变量，注释写"prod: Redis"但未实现 | 多进程/多实例部署时 OAuth state 失效，CSRF 保护失效或登录失败 | 抽象 `StateStore` 接口 + 内存/Redis 双实现 | 4h | 待实施 |
| D-4 | 附录 D-问题4 | 企业微信 `token_url` 指向 `gettoken`（应用 token 接口），非 OAuth2 授权码交换接口 | `_exchange_code()` 用标准 `grant_type=authorization_code` 请求企业微信 `gettoken`，参数不匹配 | **企业微信 SSO 登录不可用** | 为企业微信实现专用 `_wecom_callback()`：gettoken → getuserinfo → user/get | 8h | 待实施 |
| D-5 | 附录 D-问题5 | SSO 登录/失败事件未写入 AuditLogger，未发布到 EventBus | `sso_routes.py` callback 中无审计代码 | 安全合规不达标，无法追踪登录事件 | callback 中增加 `AuditLogger.log()` + `EventBus.publish()` | 2h | 待实施 |

### E.2 按影响类型分组

| 类型 | 编号 | 数量 | 合计工作量 |
|------|------|------|-----------|
| 运行时阻断（功能不可用） | D-1, D-4 | 2 | 8.5h |
| 安全合规缺失 | D-2, D-5 | 2 | 6h |
| 架构重复（未复用现有代码） | B-1, B-2, B-4 | 3 | 16h |
| 技术栈不一致 | B-5 | 1 | 2h（已修正） |
| **合计** | | **8** | **32.5h（约 4 个工作日）** |

### E.3 建议实施顺序

| 顺序 | 编号 | 理由 |
|------|------|------|
| 1 | D-1 | 0.5h 即可修复，解除 SSO 登录阻断 |
| 2 | D-4 | 企业微信登录阻断，中国用户核心路径 |
| 3 | D-5 | 2h，审计日志是其他安全功能的基础 |
| 4 | D-2 | State 存储抽象，为多实例部署铺路 |
| 5 | B-5 | 已在本次更新中修正（文档层面） |
| 6 | B-2 | SafetyGate 集成 Security，与方案二同步推进 |
| 7 | B-1 | 思考链复用 Observability，与方案三同步推进 |
| 8 | B-4 | 技能市场复用 skill_market.py，与方案一同步推进 |

---

## 附录 F：交叉关联点影响分析

> 2026-07-28 完成，基于 grep 全量代码追踪，覆盖 289 个 Python 文件中所有跨模块引用

### F.1 共享基础设施扇出图

以下是项目中被多个模块依赖的"共享基础设施"——改动任何一个都会产生级联影响：

```
                    ┌─────────────────────────────────────────┐
                    │           AppContext / Bootstrap         │
                    │  (core/bootstrap.py — 137行)             │
                    │  持有: event_bus, memory, model_factory,  │
                    │  skill_system, agent_manager, orchestrator│
                    └───┬────┬────┬────┬────┬────┬────┬───────┘
                        │    │    │    │    │    │    │
            ┌───────────┘    │    │    │    │    │    └────────────┐
            ▼                ▼    │    ▼    ▼    ▼                 ▼
     ┌──────────────┐ ┌──────┐ │ ┌──────┐ ┌──────┐ ┌──────┐ ┌──────────┐
     │   EventBus   │ │Memory│ │ │Models│ │Skills│ │Agents│ │Orchestr. │
     │  (core/)     │ │      │ │ │      │ │System│ │      │ │          │
     └──┬───┬───┬───┘ └──────┘ │ └──────┘ └──┬───┘ └──┬───┘ └────┬─────┘
        │   │   │              │              │        │          │
        │   │   │      ┌───────┘              │        │          │
        │   │   │      ▼                      │        │          │
        │   │   │  ┌──────┐                   │        │          │
        │   │   │  │ JWT  │                   │        │          │
        │   │   │  │Manager│                  │        │          │
        │   │   │  └──┬───┘                   │        │          │
        │   │   │     │                       │        │          │
        │   │   │     ▼                       │        │          │
        │   │   │  ┌──────┐                   │        │          │
        │   │   │  │ RBAC │◄──────────────────┤        │          │
        │   │   │  └──┬───┘                   │        │          │
        │   │   │     │                       │        │          │
        │   │   │     ▼                       ▼        ▼          ▼
        │   │   │  ┌──────────┐          ┌──────────────────────┐
        │   │   │  │AuditLogger│          │    Learning Loop      │
        │   │   │  └────┬─────┘          │ (Tracker→Eval→Reflect  │
        │   │   │       │                │  →Crystallize→Nudge)   │
        │   │   │       │                └───────────┬────────────┘
        │   │   │       │                            │
        ▼   ▼   ▼       ▼                            ▼
     ┌──────────────────────────────────────────────────────┐
     │              desktop/server/api.py                    │
     │  (FastAPI 入口 — 持有所有全局实例)                      │
     └──────────────────────────────────────────────────────┘
```

### F.2 共享基础设施影响矩阵

| 基础设施 | 定义位置 | 引用方（非测试） | 扇出数 | 改动风险 |
|---------|---------|----------------|--------|---------|
| **AppContext / Bootstrap** | `core/bootstrap.py` | `desktop/server/api.py`、`cli.py`（7处）、`core/__init__.py`、`agents/app_agent.py` | 10+ | **极高**：所有运行时实例的创建入口，改动影响整个应用启动链 |
| **EventBus** | `core/event_bus.py` | `agent.py`（publish事件）、`bootstrap.py`（创建+注入）、`orchestrator.py`（转发子Agent）、`desktop/server/api.py`（注入Agent） | 5 | **高**：思考链方案需新增 `thinking_chain` 事件类型，EventBus 本身无需改动但下游订阅者需同步 |
| **AuditLogger** | `security/audit.py` | `desktop/server/api.py`（全局实例+中间件）、`enterprise/audit_middleware.py`、`enterprise/audit_export.py`、`enterprise/backup.py`、`multi_tenant/collab_dashboard.py`、`security/__init__.py` | 7 | **高**：SafetyGate 和 SSO 需写入审计，但 AuditLogger 当前仅记录 HTTP 请求——需扩展 `log()` 方法支持非 HTTP 事件 |
| **JWTManager** | `security/jwt.py` | `desktop/server/api.py`（登录/刷新/登出）、`enterprise/sso_routes.py`（SSO 登录）、`enterprise/setup.py`（初始化）、`multi_tenant/users.py`（用户登录）、`security/rbac.py`（token 验证） | 5 | **极高**：P0-Critical Bug（方法名不匹配）位于此；Access Token 黑名单、PKCE 等升级全部影响这 5 个引用方 |
| **RBAC** | `security/rbac.py` | `enterprise/billing_routes.py`（5处权限检查）、`enterprise/sso_routes.py`（2处）、`desktop/server/api.py`（2处） | 3 | **高**：SafetyGate 需复用 `require_permission()`；新增 `desktop` 资源类型需更新权限矩阵 |
| **SkillSystem** | `core/skills.py` | `agent.py`、`bootstrap.py`、`orchestrator.py`、`planner/speculative.py`、`expert_kits.py`、`learning/loop.py`、`learning/nudge.py`、`learning/nudge_bridge.py`、`learning/crystallizer.py`、`learning/forage/l1.py`、`multi_tenant/skill_market.py`、`desktop/server/api.py`（7处） | 12 | **极高**：技能注册中心方案需扩展 SkillSystem，影响自进化闭环（L1注册/Nudge激活/Crystallizer回滚）和前端 API |
| **DegradationGuard** | `observability/degradation.py` | 当前**仅** `observability/__init__.py` 导出，**无实际使用方** | 0 | **低**：基础设施已就绪但未接入任何业务模块——四大升级的每个新组件都应注册 |
| **trace()** | `observability/tracing.py` | `desktop/server/api.py`（1处 `trace_span`）、`observability/__init__.py`（导出） | 1 | **低**：基础设施已就绪但几乎未使用——思考链方案应接入 |

### F.3 四大升级方案间的交叉关联

以下是四大升级方案之间存在的直接依赖和相互影响：

#### 交叉点 1：用户身份链——SSO → RBAC → SafetyGate → SkillSystem

```
SSO 登录(D-1/D-4修复)
    │ 产出 JWT (含 role + org_id)
    ▼
RBAC 权限验证(B-2 SafetyGate 复用)
    │ 决定用户能否执行桌面操控
    ▼
SkillSystem 技能安装(B-4 复用 skill_market)
    │ 技能安装需验证用户权限
    ▼
AuditLogger 审计记录(D-5 SSO 审计)
    │ 全链路操作日志
```

| 改动 | 影响的下游 | 级联效应 |
|------|-----------|---------|
| D-1 修复 JWT 方法名 | `sso_routes.py` → `jwt.py` | SSO 登录恢复后，RBAC 才能正确验证 SSO 用户的角色 |
| D-4 修复企业微信 OAuth | `sso.py` → `im_gateway/wechat_work.py` | SSO 和 IM 网关共享 corpid/corpsecret，修复 SSO 的同时应统一企业微信配置源 |
| B-2 SafetyGate 集成 RBAC | `safety_gate.py` → `rbac.py` | SafetyGate 需要 RBAC 返回正确的 role——如果 SSO 角色映射有误（P1-问题8），SafetyGate 的权限判断也会出错 |
| B-4 技能市场复用 skill_market | `skill_market.py` → `SkillSystem` | 技能安装需验证用户权限——如果 RBAC 中未定义 `skills` 资源的 `install` 操作，安装接口会拒绝合法用户 |

#### 交叉点 2：事件传播链——ThinkingChain → EventBus → SSE → Learning Loop

```
ThinkingChainEmitter(B-1 复用 Observability)
    │ 通过 EventBus.publish("thinking_chain", event)
    ▼
EventBus 广播
    ├──→ SSE 端点(B-5 已修正) → 前端 ThinkingChainPanel
    ├──→ Learning Loop(提升6 双向集成) → Evaluator/Reflector
    └──→ AuditLogger(可选) → 审计记录
```

| 改动 | 影响的下游 | 级联效应 |
|------|-----------|---------|
| B-1 ThinkingChainEmitter 复用 trace() | `tracing.py` → OpenTelemetry | 思考链事件同时成为 trace span——如果 trace() 的 span 名与 OpenTelemetry collector 配置不匹配，会产生大量无意义 span |
| B-5 SSE 替代 WebSocket | `desktop/server/api.py` → 前端 `EventSource` | 已修正。但需注意 SSE 不支持双向通信——前端无法通过 SSE 发送"取消步骤"指令，需走 REST API |
| 提升6 思考链 ↔ Learning Loop | `learning/loop.py` → `Evaluator` | 用户在思考链面板取消步骤 → 作为负反馈信号。如果 Evaluator 未处理 `user_cancelled` 信号类型，会导致评分异常 |

#### 交叉点 3：企业微信配置共享——SSO ↔ IM 网关 ↔ Webhooks

```
企业微信配置(corpid / corpsecret / token / encoding_aes_key)
    │
    ├──→ enterprise/sso.py (_wecom_config)
    │      使用: client_id=corpid, client_secret=corpsecret
    │
    ├──→ im_gateway/wechat_work.py (WeChatWorkAdapter)
    │      使用: config.token, config.encoding_aes_key, config.webhook_url
    │      需要: corpid + corpsecret (获取应用 access_token 推送消息)
    │
    └──→ enterprise/webhooks.py (WebhookManager)
           使用: 企业微信 webhook key 推送通知
```

| 改动 | 影响的下游 | 级联效应 |
|------|-----------|---------|
| D-4 修复企业微信 OAuth 流程 | `sso.py` 的 `_wecom_config` | 修复后 SSO 能正确获取应用 access_token——**IM 网关也需要同一个 access_token 来推送消息**。当前 IM 网关仅用 webhook key 推送，但应用消息推送（方案四 Phase 2）需要 corpid+corpsecret 换 token |
| P1-问题11 实现消息加解密 | `wechat_work.py` 的 `verify_url()` / `handle_callback()` | 消息加解密需要 token + encoding_aes_key——**与 SSO 的企业微信配置完全相同**。应统一为单一配置源 |
| 方案四 Phase 2 微信远程调度 | `wechat_work.py` → `MessageRouter` | MessageRouter 调用 Agent 执行——Agent 执行过程中产生的思考链事件需通过 SSE 推送到前端，同时结果通过企业微信推送回用户 |

#### 交叉点 4：SkillSystem 变更影响自进化闭环

```
SkillSystem(方案一 B-4 扩展)
    │
    ├──→ learning/forage/l1.py     (L1 注册 crystallized 技能)
    ├──→ learning/nudge.py         (Nudge 激活/拒绝技能)
    ├──→ learning/nudge_bridge.py  (门控回滚)
    ├──→ learning/crystallizer.py  (Crystallizer 注册新技能)
    ├──→ learning/loop.py          (LearningLoop 持有 skill_system)
    ├──→ learning/self_tuner.py    (SelfTuner 兼容 SkillSystem 的 Skill)
    ├──→ multi_tenant/skill_market.py (install → register)
    └──→ desktop/server/api.py     (7处: list/get/register/activate/archive)
```

| 改动 | 影响的下游 | 级联效应 |
|------|-----------|---------|
| B-4 扩展 skill_market.py 支持 public 层 | `SkillSystem.register()` | 如果 SkillSystem 的 `register()` 签名变更（如增加 `scope` 参数），L1/Nudge/Crystallizer 的调用全部需同步 |
| 提升进化技能入注册中心(P2-提升13) | `SkillSystem` + `skill_market.py` | 进化技能带 `lineage_id` + `fitness_score`——如果 SkillSystem 的 Skill 数据结构不支持这些字段，需扩展 schema |
| 方案一 Phase 1 CLI 安装技能 | `PluginManager._scan_plugin_safety` → `SkillSystem.register` | CLI 安装复用 PluginManager 安全扫描——如果扫描规则变更，会影响所有安装路径 |

#### 交叉点 5：DegradationGuard 空转——基础设施已就绪但未接入

```
DegradationGuard (observability/degradation.py)
    │
    │  当前状态: 0 个业务模块使用
    │
    │  应接入但未接入的模块:
    ├──→ EventBus (publish 失败时应降级)
    ├──→ RAG/Retriever (Chroma 不可用时应降级到 FTS5) ← KBManager 已自行实现降级，未复用 Guard
    ├──→ LLM/ModelFactory (API 超时应降级到本地模型) ← llm_fallback.py 已自行实现降级，未复用 Guard
    ├──→ Agent.run() (技能执行失败时应降级)
    ├──→ 思考链 SSE (连接断开时 Agent 应正常执行) ← B-1 提升点
    └──→ 桌面操控 SafetyGate (pyautogui 缺失时 UIA 应可用) ← B-2 提升点
```

| 发现 | 影响 |
|------|------|
| `DegradationGuard` 已实现完整的错误计数+自动降级+健康状态追踪，但**零个业务模块使用** | 四大升级中每个新组件都应注册 Guard，同时应回填到现有模块（RAG/LLM/Agent） |
| `KBManager` 和 `llm_fallback.py` 各自实现了降级逻辑，未复用 `DegradationGuard` | 存在三套平行的降级机制——应统一到 DegradationGuard |
| `trace()` 装饰器同样仅被 `desktop/server/api.py` 使用 1 次 | 思考链应接入 trace()，同时 Agent.run() / SkillSystem.register() 等关键路径也应加 trace |

### F.4 SQLite 数据库交叉依赖

项目使用 18+ 个独立 SQLite 数据库文件。以下是存在跨模块读写冲突的数据库：

| 数据库 | 写入方 | 读取方 | 冲突风险 |
|--------|--------|--------|---------|
| `skills.db` | SkillSystem、L1(Crystallizer)、Nudge、skill_market | Agent、Planner、desktop API | **高**：L1 自动注册技能与用户手动安装技能可能同时写入——需 WAL 模式（已配置）+ 重试机制 |
| `audit.db` | AuditMiddleware（HTTP）、SafetyGate（计划）、SSO（计划） | AuditExporter、CollabDashboard | **中**：SafetyGate 和 SSO 写入的非 HTTP 审计记录需与 HTTP 记录共存——`log()` 方法需扩展 |
| `memory.db` | UnifiedMemory（Agent.run） | Agent._prepare()、CollabDashboard | **低**：单写入方，但 Agent 并发执行时需线程安全（已用 `check_same_thread=False`） |
| `refresh_tokens.db` | JWTManager（创建/撤销） | JWTManager（验证） | **低**：单模块使用，但 Access Token 黑名单（P1-问题6）将新增写入 |
| `gep.db` | GEP 七件套 + SelfTuner + RealMetrics | EvolutionAudit 查询 | **中**：SelfTuner 和 RealMetrics 可能并发写入变异结果——需确认事务隔离 |

### F.5 配置交叉依赖

以下配置项被多个模块共享，修改一处需同步多处：

| 配置项 | 消费方 | 统一建议 |
|--------|--------|---------|
| `GLEANCHWAH_SSO_WECOM_CLIENT_ID` (corpid) | `sso.py`（OAuth 登录）、`wechat_work.py`（应用消息推送，方案四需要）、`webhooks.py`（webhook 推送不需要 corpid） | **应统一**为企业微信单一配置块：`{corpid, corpsecret, agentid, token, encoding_aes_key}` |
| `GLEANCHWAH_SSO_WECOM_CLIENT_SECRET` (corpsecret) | 同上 | 同上 |
| `GLEANCHWAH_LANG` | `i18n/manager.py`（UI 文案）、`i18n/translator.py`（LLM 实时翻译）、`i18n/skill_desc.py`（技能描述） | 已统一，但四大升级新组件需接入 |
| `GLEANCHWAH_SSO_MOCK` | `sso.py`（mock 模式） | 仅 SSO 使用，但需确保 mock 用户与 `users.db` 中的测试用户一致 |
| `DATABASE_URL` | `multi_tenant/db.py`（PostgreSQL 切换） | 仅多租户模块使用——其他模块仍用 SQLite，迁移到 PG 时需逐模块适配 |

### F.6 交叉关联影响总览表

| 交叉点 | 涉及模块 | 涉及升级方案 | 涉及 P0 问题 | 核心风险 | 缓解措施 |
|--------|---------|-------------|-------------|---------|---------|
| 用户身份链 | SSO→JWT→RBAC→SafetyGate→SkillSystem | 方案一/二/四 + SSO | D-1, D-4, B-2 | 角色映射错误导致权限越界 | 先修 D-1/D-4 恢复 SSO，再实施 B-2 SafetyGate |
| 事件传播链 | ThinkingChain→EventBus→SSE→Learning Loop | 方案三 + 提升6 | B-1, B-5 | SSE 断开导致 Agent 崩溃 | B-1 用 DegradationGuard 包裹 ThinkingChainEmitter |
| 企业微信配置 | SSO↔IM 网关↔Webhooks | 方案四 + SSO | D-4 | 三处配置不一致导致部分功能失效 | 统一为企业微信单一配置源 |
| SkillSystem 变更 | L1/Nudge/Crystallizer/skill_market/desktop API | 方案一 + 提升13 | B-4 | register() 签名变更影响 12 个引用方 | 保持向后兼容，新增参数带默认值 |
| DegradationGuard 空转 | 全部模块 | 全部方案 + 提升11 | B-1, B-2 | 新组件未注册 Guard 导致不可降级 | 强制每个新组件注册 DegradationGuard |
| SQLite 写入冲突 | skills.db / audit.db / gep.db | 方案一/二 + SSO | D-5 | 并发写入导致数据不一致 | 确认 WAL 模式 + 添加重试机制 |
| 审计记录扩展 | AuditLogger ← SafetyGate/SSO | 方案二 + SSO | D-5 | `log()` 方法不支持非 HTTP 事件 | 扩展 `log()` 签名增加 `action`/`detail` 参数 |
| i18n 覆盖 | 全部新组件 | 全部方案 + 提升8 | 无 | 硬编码中文/英文无法国际化 | 新组件强制使用 `_()` 快捷函数 |

### F.7 安全的改动顺序

基于交叉关联分析，推荐以下改动顺序以避免级联故障：

```
第 1 步：修复阻断性 Bug（无级联风险）
  └── D-1: JWT 方法名别名（0.5h）

第 2 步：修复 SSO 核心流程（影响身份链下游）
  ├── D-4: 企业微信 OAuth 专用回调（8h）
  └── D-5: SSO 审计日志（2h）— 扩展 AuditLogger.log() 签名

第 3 步：抽象共享配置（影响 SSO + IM 网关）
  └── 统一企业微信配置源（corpid/corpsecret/token/aes_key）

第 4 步：State 存储抽象（独立，无级联）
  └── D-2: StateStore 接口 + Redis 实现（4h）

第 5 步：安全模块集成（依赖前 4 步的身份链正确）
  └── B-2: SafetyGate 集成 RBAC + AuditLogger（4h）

第 6 步：思考链基础设施（独立于身份链）
  ├── B-1: ThinkingChainEmitter + DegradationGuard + trace()（4h）
  └── B-5: SSE 端点（已在文档中修正）

第 7 步：技能市场扩展（依赖 SkillSystem 稳定）
  └── B-4: skill_market.py 扩展 public 层（8h）— 保持 register() 向后兼容

第 8 步：回填 DegradationGuard（最后做，影响面最广）
  └── 为 RAG/LLM/Agent 等现有模块注册 Guard
```

**关键原则**：先修阻断性 Bug（D-1）→ 再修身份链（D-4/D-5）→ 然后做安全集成（B-2）→ 最后做架构复用（B-1/B-4）。每一步完成后都应运行 67 个现有测试确认无回归。
