"""GleanChwah Desktop API server — FastAPI backend for Electron."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import secrets

# Server start time for uptime tracking
import time as _time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from gleanchwah.config import _env_get, load_config
from gleanchwah.core.agent import UnifiedAgent
from gleanchwah.engine.anomaly import AnomalyDetector
from gleanchwah.engine.forecasting import TrendForecaster
from gleanchwah.engine.olap import DataCube
from gleanchwah.engine.sql_gen import SQLGenerator
from gleanchwah.observability.logging import setup_logging
from pydantic import BaseModel, Field

_START_TIME = _time.time()

# ── Structured logging ──────────────────────────────────────────────────────
setup_logging(json_output=os.getenv("GLEANCHWAH_LOG_JSON", "false").lower() == "true")

logger = logging.getLogger("gleanchwah.desktop.api")

# ── First-run setup ────────────────────────────────────────────────────────

DATA_DIR = Path.home() / ".gleanchwah"
SKILLS_DIR = Path(__file__).resolve().parent.parent.parent / "gleanchwah" / "skills" / "builtin"

# Auto-create data directories
for subdir in ["data", "memories", "documents", "logs", "plugins"]:
    (DATA_DIR / subdir).mkdir(parents=True, exist_ok=True)

# ── Bootstrap ──────────────────────────────────────────────────────────────

from gleanchwah.core.bootstrap import bootstrap as _bootstrap  # noqa: E402  (section-local import)

_ctx = _bootstrap()

config = _ctx.config
event_bus = _ctx.event_bus
memory = _ctx.memory
model_factory = _ctx.model_factory
skill_system = _ctx.skill_system
agent_manager = _ctx.agent_manager
expert_kits = _ctx.expert_kits
plugin_manager = _ctx.plugin_manager
learning_loop = _ctx.learning_loop
tracker = _ctx.tracker
nudge = _ctx.nudge
repo = _ctx.repo
orchestrator = _ctx.orchestrator
llm_cfg = config["llm"]

# ── Canonical FastAPI app (shared core) ─────────────────────────────────────
from desktop.server.factory import build_core_app  # noqa: E402

app = build_core_app(
    title="GleanChwah Desktop API",
    desktop=True,
    include_health=True,
)

# ── Auth (optional Bearer token — disabled by default) ─────────────────
from desktop.server.auth import (  # noqa: E402  (section-local import)
    AuthMiddleware,
    get_auth_config,
)

_auth_kwargs = get_auth_config(config.get("desktop", {}))
if _auth_kwargs is not None:
    app.add_middleware(AuthMiddleware, **_auth_kwargs)

# ── Audit logging ─────────────────────────────────────────────────────────
from gleanchwah.security.audit import (  # noqa: E402  (section-local import)
    AuditLogger,
    AuditMiddleware,
)

_audit_logger = AuditLogger()
app.add_middleware(AuditMiddleware, audit=_audit_logger)


# ── Schemas ────────────────────────────────────────────────────────────────


class ChatRequest(BaseModel):
    query: str = Field(
        ...,
        description="用户查询文本（自然语言）",
        examples=["查询广东基地上月缺货率"],
        min_length=1,
        max_length=10000,
    )
    agent_id: str = Field(
        "default",
        description="指定 Agent ID（不指定则使用默认 Agent）",
        examples=["agent-001"],
    )
    model: str = Field(
        "",
        description="覆盖默认模型（留空使用 Agent 配置）",
        examples=["deepseek-v4-flash"],
    )
    conversation_id: str = Field(
        "",
        description="会话 ID（用于上下文连续性）",
        examples=["conv-2026-07-25-001"],
    )
    file_paths: list[str] = Field(
        default_factory=list,
        description="已上传文件的路径列表，将注入到上下文中供Agent读取",
        examples=[["C:/Users/x/.gleanchwah/uploads/data.xlsx"]],
    )
    permission: str = Field(
        "normal",
        description="权限级别（normal/admin/restricted），控制Agent可调用的技能范围",
        examples=["normal"],
    )


class ChatResponse(BaseModel):
    reply: str = Field(..., description="模型回复文本")
    trace_id: str = Field("", description="追踪 ID（用于排查）")
    skills_used: list[str] = Field(default_factory=list, description="本次调用使用的技能列表")


class AgentConfigSchema(BaseModel):
    id: str = Field(..., description="Agent 唯一 ID", examples=["agent-001"])
    name: str = Field("default", description="Agent 显示名称")
    model: str = Field("deepseek-v4-flash", description="使用的模型名称")
    system_prompt: str = Field("You are a helpful AI assistant.", description="系统提示词")
    skills: list[str] = Field(default_factory=list, description="Agent 启用的技能列表")
    expert_kit: str = Field("", description="绑定的专家套件名称（留空则不绑定）")
    temperature: float = Field(0.7, description="模型温度参数（0.0-1.0）", ge=0.0, le=2.0)


# ── Conversation state (in-memory) ─────────────────────────────────────────

conversations: dict[str, list[dict]] = {}
conversation_agents: dict[str, UnifiedAgent] = {}


def _get_or_create_agent(agent_id: str, model: str = "") -> UnifiedAgent:
    """Get or create an agent for a conversation."""
    if agent_id not in conversation_agents:
        from gleanchwah.types import AgentConfig

        cfg = agent_manager.get(agent_id) or AgentConfig(id=agent_id, name=agent_id)
        if model:
            cfg.model = model
        agent = UnifiedAgent(
            config=cfg,
            model_factory=model_factory,
            memory=memory,
            skills=skill_system,
            event_bus=event_bus,
            learning_loop=learning_loop,
            guard_memory=_ctx.guard_memory,
            guard_llm=_ctx.guard_llm,
        )
        conversation_agents[agent_id] = agent
    return conversation_agents[agent_id]


# ── API Routes ─────────────────────────────────────────────────────────────


# ── Authentication ──────────────────────────────────────────────────────────

from gleanchwah.security.jwt import JWTManager, Role  # noqa: E402  (section-local import)
from gleanchwah.security.rbac import get_current_user  # noqa: E402  (section-local import)

_jwt = JWTManager()

# ── Enterprise features (SSO / Billing / Quota / Rate limit) ───────────────
# We reuse the desktop JWT manager so local admin login and enterprise SSO
# share the same token issuer. Desktop's own audit middleware is kept; the
# enterprise audit middleware is disabled to avoid duplicate audit tables.
from gleanchwah.enterprise.setup import setup_enterprise  # noqa: E402

setup_enterprise(app, jwt_manager=_jwt, enable_audit=False)

_admin_password_cache: str | None = None


def _load_admin_password() -> str:
    """Load admin password from env, or generate and persist a random one."""
    global _admin_password_cache
    if _admin_password_cache is not None:
        return _admin_password_cache
    env_pw = os.environ.get("GLEANCHWAH_ADMIN_PASSWORD")
    if env_pw:
        _admin_password_cache = env_pw
        return _admin_password_cache
    pw_path = DATA_DIR / ".admin_password"
    if pw_path.exists():
        _admin_password_cache = pw_path.read_text().strip()
        return _admin_password_cache
    generated = secrets.token_urlsafe(24)
    pw_path.parent.mkdir(parents=True, exist_ok=True)
    pw_path.write_text(generated)
    pw_path.chmod(0o600)
    _admin_password_cache = generated
    logger.warning("Generated random admin password and saved to %s", pw_path)
    print(f"[GleanChwah] Generated admin password: {generated}")
    print(f"[GleanChwah] Saved to {pw_path}")
    print("[GleanChwah] Set GLEANCHWAH_ADMIN_PASSWORD env var to override.")
    return _admin_password_cache


_DEFAULT_USERS = {
    "admin": {"password": _load_admin_password(), "role": Role.ADMIN},
}
# In production, replace with a real user store (LDAP, DB, etc.)


class LoginRequest(BaseModel):
    username: str = Field(..., description="用户名", examples=["admin"], min_length=1)
    password: str = Field(..., description="密码", examples=[""], min_length=1)


class LoginResponse(BaseModel):
    access_token: str = Field(..., description="JWT 访问令牌（用于后续请求 Authorization 头）")
    refresh_token: str = Field(..., description="JWT 刷新令牌（用于获取新 access_token）")
    token_type: str = Field("bearer", description="令牌类型，固定为 bearer")
    role: str = Field(..., description="用户角色（admin/viewer）", examples=["admin"])


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., description="刷新令牌（来自 /api/auth/login）")


@app.post(
    "/api/auth/login",
    response_model=LoginResponse,
    tags=["auth"],
    summary="Login",
    description="Authenticate with username/password and obtain JWT access + refresh tokens.",
)
async def login(req: LoginRequest):
    """Authenticate and return JWT access + refresh tokens.

    First use: set GLEANCHWAH_ADMIN_PASSWORD or read ~/.gleanchwah/.admin_password.
    """
    user = _DEFAULT_USERS.get(req.username)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    # Resolve password at request time so test env overrides (GLEANCHWAH_ADMIN_PASSWORD)
    # are honoured after module import.
    expected_password = _load_admin_password()
    if req.password != expected_password:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    access = _jwt.create_access_token(req.username, role=user["role"])
    refresh = _jwt.create_refresh_token(req.username)
    return LoginResponse(
        access_token=access,
        refresh_token=refresh,
        role=user["role"],
    )


@app.post(
    "/api/auth/refresh",
    response_model=LoginResponse,
    tags=["auth"],
    summary="Refresh access token",
    description="Exchange a valid refresh token for new access + refresh tokens.",
)
async def refresh_token(req: RefreshRequest):
    """Exchange a refresh token for new access + refresh tokens."""
    result = _jwt.refresh(req.refresh_token)
    if not result:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")

    access, new_refresh = result
    # Extract role from new access token
    payload = _jwt.verify(access)
    role = payload.role if payload else Role.VIEWER
    return LoginResponse(
        access_token=access,
        refresh_token=new_refresh,
        role=role,
    )


@app.post(
    "/api/auth/logout",
    tags=["auth"],
    summary="Logout",
    description="Revoke all refresh tokens for the authenticated user.",
)
async def logout(request: Request):
    """Revoke all refresh tokens for the authenticated user."""
    payload = get_current_user(request)
    if not payload:
        raise HTTPException(status_code=401, detail="Not authenticated")
    _jwt.logout(payload.sub)
    return {"status": "logged_out"}


# ── Audit log query (admin only) ───────────────────────────────────────────


@app.get(
    "/api/admin/audit",
    tags=["admin"],
    summary="Query audit log",
    description="View audit log entries (admin only). Supports pagination by limit and time filtering via 'since'.",
)
async def get_audit_log(
    limit: int = Query(100, ge=1, le=1000, description="返回的最大条数（1-1000）"),
    since: str = Query("", description="ISO datetime string (e.g. 2026-07-01T00:00:00)"),
):
    """View audit log entries (requires auth in production)."""
    rows = _audit_logger.query(limit=limit, since=since)
    return {"entries": rows, "total": len(rows)}


@app.post(
    "/api/chat/stream",
    tags=["chat"],
    summary="Stream chat response (SSE)",
    description="Stream chat response via Server-Sent Events. Returns text/event-stream with data: <chunk> for each token and data: [DONE] on completion.",
)
async def chat_stream(req: ChatRequest):
    """Stream chat response via Server-Sent Events.

    Returns text/event-stream with ``data: <chunk>`` for each token
    and ``data: [DONE]`` on completion.
    """
    # ── Prompt injection guard ──────────────────────────────────────────
    from gleanchwah.security.prompt_guard import PromptGuard

    guard = PromptGuard()
    result = guard.scan(req.query)
    if not result.safe:
        logger.warning(
            "Prompt injection blocked: risk=%.2f, query=%s", result.risk_score, req.query[:100]
        )
        raise HTTPException(
            status_code=400,
            detail=f"Prompt injection detected (risk={result.risk_score:.1f}). "
            f"Warnings: {result.warnings}",
        )

    agent = _get_or_create_agent(req.agent_id, req.model)

    async def generate():
        try:
            async for chunk in agent.run_stream(req.query):
                yield f"data: {json.dumps({'content': chunk})}\n\n"
            usage = model_factory.last_usage
            if usage:
                yield f"data: {json.dumps({'usage': usage})}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as e:
            logger.exception("Stream error")
            yield f"data: {json.dumps({'error': str(e)})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post(
    "/api/chat",
    response_model=ChatResponse,
    tags=["chat"],
    summary="Synchronous chat",
    description="Send a chat message and receive the full response (non-streaming). Use /api/chat/stream for token-by-token streaming.",
)
async def chat(req: ChatRequest):
    agent = _get_or_create_agent(req.agent_id, req.model)
    query = req.query
    if req.file_paths:
        preloaded = []
        for i, p in enumerate(req.file_paths):
            ext = Path(p).suffix.lower()
            if ext in (".xlsx", ".xls"):
                try:
                    import openpyxl
                    from gleanchwah.skills.builtin.data_table import _resolve_path
                    resolved = _resolve_path(p)
                    wb = openpyxl.load_workbook(resolved, read_only=True, data_only=True)
                    sheet_previews = []
                    for si, sname in enumerate(wb.sheetnames):
                        ws = wb[sname]
                        rows_iter = ws.iter_rows(values_only=True)
                        try:
                            hdr = next(rows_iter)
                        except StopIteration:
                            hdr = []
                        headers = [str(c or "") for c in hdr]
                        data_rows = []
                        for ri, row in enumerate(rows_iter):
                            if ri >= 15:
                                break
                            data_rows.append([str(v) if v is not None else "" for v in row])
                        total = ws.max_row or 0
                        ncols = ws.max_column or 0
                        sheet_previews.append(
                            f"Sheet {si+1}: \"{sname}\" ({total}行 x {ncols}列)\n"
                            f"表头: {headers}\n"
                            + ("\n".join(f"  行{ri+2}: {r}" for ri, r in enumerate(data_rows)))
                        )
                    wb.close()
                    fname = Path(p).name
                    nsheets = len(wb.sheetnames)
                    preloaded.append(
                        f"=== 文件{i+1}: {fname} ===\n"
                        f"共 {nsheets} 个Sheet\n\n"
                        + "\n\n".join(sheet_previews)
                    )
                except Exception as _e:
                    preloaded.append(f"=== 文件{i+1}: {Path(p).name} (读取失败: {_e}) ===")
            elif ext == ".csv":
                try:
                    from gleanchwah.skills.builtin.data_table import _process_table, _resolve_path
                    resolved = _resolve_path(p)
                    preview = _process_table(resolved, "read", {"limit": 20}, None)
                    preloaded.append(f"=== 文件{i+1}: {Path(p).name} (预览) ===\n{preview[:3000]}")
                except Exception as _e:
                    preloaded.append(f"=== 文件{i+1}: {Path(p).name} (读取失败: {_e}) ===")
            else:
                preloaded.append(f"=== 文件{i+1}: {Path(p).name} ===")
        preload_text = "\n\n".join(preloaded)
        query = (
            f"[系统预加载数据 - 请直接使用以下数据回答，禁止调用data_table或file_operations技能重新读取文件]\n\n"
            f"{preload_text}\n\n"
            f"---\n用户问题: {req.query}\n\n"
            f"重要：上方数据已由服务器预读取并注入，请直接基于这些数据回答用户问题。"
            f"不要尝试再次读取文件或调用任何文件读取技能。如果数据不足以回答问题，请说明缺少什么信息。"
        )
    try:
        result = await agent.run(query)
        reply_text = result.response if hasattr(result, "response") else str(result)
        skills_used = [s.name for s in skill_system.list() if s.use_count > 0]
        return ChatResponse(reply=reply_text, skills_used=skills_used[:5])
    except Exception as e:
        logger.exception("Chat error")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post(
    "/api/agents",
    tags=["agents"],
    summary="Create a new Agent",
    description="Create a new Agent with the given configuration (model, skills, system prompt, etc.).",
)
async def create_agent(cfg: AgentConfigSchema):
    from gleanchwah.types import AgentConfig

    agent_cfg = AgentConfig(**cfg.model_dump())
    agent_manager.create(agent_cfg)
    return {"status": "ok", "agent_id": cfg.id}


@app.get(
    "/api/agents",
    tags=["agents"],
    summary="List all Agents",
    description="Return a summary of all registered Agents (id, name, model, skill count).",
)
async def list_agents():
    agents = agent_manager.list()
    return {
        "agents": [
            {"id": a.id, "name": a.name, "model": a.model, "skills": len(a.skills)} for a in agents
        ]
    }


@app.delete(
    "/api/agents/{agent_id}",
    tags=["agents"],
    summary="Delete an Agent",
    description="Remove an Agent and clean up any associated conversation state.",
)
async def delete_agent(agent_id: str):
    agent_manager.delete(agent_id)
    conversation_agents.pop(agent_id, None)
    return {"status": "ok"}


@app.post(
    "/api/agents/{agent_id}/switch",
    tags=["agents"],
    summary="Switch active Agent",
    description="Set the specified Agent as the current active Agent for subsequent /api/chat calls.",
)
async def switch_agent(agent_id: str):
    agent_manager.switch(agent_id)
    return {"status": "ok", "current": agent_id}


@app.get(
    "/api/skills",
    tags=["skills"],
    summary="List all skills",
    description="Return all available skills, optionally filtered by category.",
)
async def list_skills(category: str = ""):
    skills = skill_system.list(category=category) if category else skill_system.list()
    return {
        "skills": [
            {
                "name": s.name,
                "description": s.description,
                "category": s.category,
                "state": s.state.value,
            }
            for s in skills
        ]
    }


@app.get(
    "/api/kits",
    tags=["kits"],
    summary="List expert kits",
    description="Return all available expert kits (curated collections of skills for specific scenarios).",
)
async def list_kits():
    kits = expert_kits.list()
    return {
        "kits": [{"name": k.name, "description": k.description, "skills": k.skills} for k in kits]
    }


@app.post(
    "/api/kits/{kit_name}/apply",
    tags=["kits"],
    summary="Apply expert kit",
    description="Activate all skills bundled in the specified expert kit. Returns 404 if the kit is not found.",
)
async def apply_kit(kit_name: str):
    result = expert_kits.apply(kit_name, skill_system)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Kit '{kit_name}' not found")
    return {"status": "ok", "activated": result}


# ── Plugin endpoints ────────────────────────────────────────────────────────


@app.get(
    "/api/plugins",
    tags=["plugins"],
    summary="List installed plugins",
    description="Discover and return all currently installed plugins with their state (loaded/active) and skills.",
)
async def list_plugins():
    plugin_manager.discover_all()
    plugins = plugin_manager.list()
    return {
        "plugins": [
            {
                "name": p.manifest.name,
                "version": p.manifest.version,
                "description": p.manifest.description,
                "state": p.state,
                "skills": p.skills_loaded + p.manifest.skills,
                "author": p.manifest.author,
                "icon": p.manifest.icon,
                "error": p.error,
            }
            for p in plugins
        ]
    }


@app.post(
    "/api/plugins/{plugin_name}/load",
    tags=["plugins"],
    summary="Load plugin",
    description="Load a plugin by name (read manifest, register skills). Returns 400 if load fails.",
)
async def load_plugin(plugin_name: str):
    ok = plugin_manager.load(plugin_name)
    if not ok:
        plugin = plugin_manager.get(plugin_name)
        detail = plugin.error if plugin else "unknown"
        raise HTTPException(status_code=400, detail=detail)
    return {"status": "ok", "plugin": plugin_name}


@app.post(
    "/api/plugins/{plugin_name}/activate",
    tags=["plugins"],
    summary="Activate plugin",
    description="Activate a previously loaded plugin and register its skills into the skill system.",
)
async def activate_plugin(plugin_name: str):
    ok = plugin_manager.activate(plugin_name)
    if not ok:
        plugin = plugin_manager.get(plugin_name)
        detail = plugin.error if plugin else "unknown"
        raise HTTPException(status_code=400, detail=detail)
    # Register plugin skills into skill system
    plugin = plugin_manager.get(plugin_name)
    if plugin:
        for skill_name in plugin.skills_loaded + plugin.manifest.skills:
            if not skill_system.get(skill_name):
                from gleanchwah.types import Skill, SkillSource, SkillState

                skill_system.register(
                    Skill(
                        name=skill_name,
                        description=f"From plugin: {plugin_name}",
                        source=SkillSource.builtin,
                        state=SkillState.active,
                        category="plugin",
                    )
                )
    return {"status": "ok", "plugin": plugin_name}


@app.post(
    "/api/plugins/{plugin_name}/deactivate",
    tags=["plugins"],
    summary="Deactivate plugin",
    description="Deactivate a plugin without uninstalling it. Returns 'ok' if deactivated, 'skipped' if not active.",
)
async def deactivate_plugin(plugin_name: str):
    ok = plugin_manager.deactivate(plugin_name)
    return {"status": "ok" if ok else "skipped", "plugin": plugin_name}


@app.get(
    "/api/plugins/available",
    tags=["plugins"],
    summary="Search available plugins",
    description="Search the plugin registry for available plugins matching the query string (fuzzy name/description match).",
)
async def available_plugins(query: str = ""):
    plugins = plugin_manager.list_available_plugins(query=query)
    return {"plugins": plugins}


@app.post(
    "/api/plugins/install",
    tags=["plugins"],
    summary="Install plugin from source",
    description="Install a plugin from a source URI. Currently supports `pip:package-name` format. Auto-loads and activates on success.",
)
async def install_plugin(source: str = ""):
    """Install a plugin from a pip package.

    Request body example: ``{"source": "pip:gleanchwah-plugin-web-search"}``
    """
    if not source:
        raise HTTPException(status_code=400, detail="source is required (e.g. pip:package-name)")

    if source.startswith("pip:"):
        pkg = source[4:]
        name = plugin_manager.install_from_pip(pkg)
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported source: {source}")

    if not name:
        raise HTTPException(status_code=500, detail=f"Failed to install from {source}")

    # Auto-load and activate
    plugin_manager.load(name)
    plugin_manager.activate(name)

    return {"status": "ok", "plugin": name, "source": source}


@app.delete(
    "/api/plugins/{plugin_name}",
    tags=["plugins"],
    summary="Uninstall plugin",
    description="Uninstall a plugin and remove its skills. Returns 404 if the plugin is not installed.",
)
async def uninstall_plugin(plugin_name: str):
    ok = plugin_manager.uninstall(plugin_name)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Plugin '{plugin_name}' not found")
    return {"status": "ok", "plugin": plugin_name}


@app.get(
    "/api/memory/search",
    tags=["memory"],
    summary="Semantic memory search",
    description="Search the long-term memory store for chunks similar to the query. Returns top-k results ranked by similarity.",
)
async def search_memory(query: str, top_k: int = 5):
    results = memory.search(query, top_k=top_k)
    return {"results": results}


@app.get(
    "/api/memory/stats",
    tags=["memory"],
    summary="Memory statistics",
    description="Return memory statistics: total chunks and counts per layer (L1/L2/L3).",
)
async def memory_stats():
    """Return memory statistics."""
    total = memory.count()
    l0 = memory.count(layer="L0")
    l1 = memory.count(layer="L1")
    l2 = memory.count(layer="L2")
    l3 = memory.count(layer="L3")
    return {"total": total, "L0": l0, "L1": l1, "L2": l2, "L3": l3}


@app.get(
    "/api/memory/recent",
    tags=["memory"],
    summary="Recent memories",
)
async def recent_memories(layer: str | None = None, limit: int = 20):
    entries = memory.get_recent(layer=layer, limit=limit)
    return {"entries": [
        {"id": e.id, "layer": e.layer, "source": e.source, "content": e.content[:300], "created_at": e.created_at}
        for e in entries
    ]}


class MemoryDecayRequest(BaseModel):
    layer: str = Field("L0", description="要衰减的记忆层")
    max_age_days: int = Field(30, description="超过此天数的记忆将被衰减", ge=1)
    max_entries: int = Field(500, description="单次处理的最大条目数", ge=1)


@app.post(
    "/api/memory/decay",
    tags=["memory"],
    summary="Run memory decay",
)
async def run_memory_decay(req: MemoryDecayRequest):
    deleted = memory.decay(layer=req.layer, max_age_days=req.max_age_days, max_entries=req.max_entries)
    return {"deleted": deleted}


@app.get(
    "/api/learning/traces",
    tags=["learning"],
    summary="List recent learning traces",
    description="Return recent learning-loop traces (queries, success status, token usage, end time).",
)
async def list_traces(limit: int = 20):
    traces = tracker.list_recent(limit=limit)
    return {
        "traces": [
            {
                "query": t.query,
                "success": t.success,
                "tokens": t.tokens_used,
                "time": str(t.end_time),
            }
            for t in traces
        ]
    }


@app.get(
    "/api/learning/pending",
    tags=["learning"],
    summary="List pending auto-generated skills",
    description="Return skills auto-discovered by the learning loop that are awaiting user approval.",
)
async def pending_skills():
    pending = nudge.pending()
    return {"pending": [{"name": p.name, "description": p.description} for p in pending]}


@app.post(
    "/api/learning/accept/{skill_name}",
    tags=["learning"],
    summary="Accept pending skill",
    description="Approve a pending skill and register it in the skill system.",
)
async def accept_skill(skill_name: str):
    nudge.accept(skill_name, skill_system)
    return {"status": "ok", "skill": skill_name}


@app.post(
    "/api/learning/reject/{skill_name}",
    tags=["learning"],
    summary="Reject pending skill",
    description="Reject a pending skill and discard it.",
)
async def reject_skill(skill_name: str):
    nudge.reject(skill_name, skill_system)
    return {"status": "ok", "skill": skill_name}


@app.get(
    "/api/agents/activity",
    tags=["agents"],
    summary="Agent activity feed",
    description="Return recent agent activities combining traces and current agent status (for the UI activity panel).",
)
async def agent_activity(limit: int = 20):
    """Return recent agent activities combining traces + agent status."""
    traces = tracker.list_recent(limit=limit)
    agents = agent_manager.list()

    activities = []
    for t in traces:
        act = {
            "query": t.query[:100],
            "success": t.success,
            "tokens": t.tokens_used,
            "time": str(t.end_time or t.start_time),
            "error": t.error,
        }
        activities.append(act)

    return {
        "activities": activities,
        "agent_count": len(agents),
        "agents": [{"id": a.id, "name": a.name, "role": a.role} for a in agents],
    }


@app.get(
    "/api/config",
    tags=["admin"],
    summary="Get current configuration",
    description="Return the current effective configuration (LLM, memory, desktop, learning).",
)
async def get_config():
    return {
        "model": llm_cfg.get("model", "deepseek-chat"),
        "provider": llm_cfg.get("provider", "deepseek"),
        "base_url": llm_cfg.get("base_url", "https://api.deepseek.com"),
        "memory_backend": config["memory"]["backend"],
        "learning_enabled": config["learning"]["enabled"],
        "llm": llm_cfg,
        "memory": config["memory"],
        "desktop": config["desktop"],
        "learning": config["learning"],
        "api_port": config["desktop"]["api_port"],
    }


class ConfigUpdateRequest(BaseModel):
    llm: dict[str, Any] = Field(
        default_factory=dict, description="LLM 配置覆盖（model/provider/base_url/api_key/...）"
    )
    memory: dict[str, Any] = Field(
        default_factory=dict, description="记忆模块配置（backend/ttl/...）"
    )
    desktop: dict[str, Any] = Field(
        default_factory=dict, description="桌面端配置（api_port/auth/...）"
    )
    learning: dict[str, Any] = Field(
        default_factory=dict, description="学习循环配置（enabled/threshold/...）"
    )


@app.put(
    "/api/config",
    tags=["admin"],
    summary="Update configuration",
    description="Update and persist configuration to ~/.gleanchwah/config.json. Supports partial updates per section (llm/memory/desktop/learning).",
)
async def update_config(req: ConfigUpdateRequest):
    """Update and persist configuration."""
    from gleanchwah.config import save_config

    # Update config dict
    config_update = {
        "llm": req.llm or {},
        "memory": req.memory or {},
        "desktop": req.desktop or {},
        "learning": req.learning or {},
    }

    # Persist to ~/.gleanchwah/config.json
    save_config(config_update)

    # Reload and update in-memory refs
    global config, llm_cfg
    config = load_config()
    llm_cfg = config["llm"]

    return {"status": "ok", "config": config}


# ── Orchestration Routes ──────────────────────────────────────────────────


class OrchestrateRequest(BaseModel):
    query: str = Field(
        ..., description="要编排的查询", examples=["对比广东和福建基地上月缺货率"], min_length=1
    )
    agent_id: str = Field("default", description="起始 Agent ID", examples=["agent-001"])
    context: dict[str, Any] = Field(
        default_factory=dict, description="附加上下文（会话/用户/业务字段）"
    )


class OrchestrateResponse(BaseModel):
    response: str = Field(..., description="最终回复")
    tasks: list[dict] = Field(default_factory=list, description="执行的子任务列表")
    handoffs: list[dict] = Field(default_factory=list, description="Agent 之间的交接记录")
    duration_ms: float = Field(0.0, description="总耗时（毫秒）")


@app.post(
    "/api/orchestrate",
    response_model=OrchestrateResponse,
    tags=["agents"],
    summary="Orchestrate multi-agent task",
    description="Execute a complex query through the multi-agent orchestrator (task decomposition, handoffs, and aggregation).",
)
async def orchestrate(req: OrchestrateRequest):
    try:
        result = await orchestrator.execute(
            query=req.query,
            context=req.context,
            from_agent_id=req.agent_id if req.agent_id != "default" else None,
        )
        return OrchestrateResponse(
            response=result.response,
            tasks=[
                {"id": t.id, "agent_id": t.agent_id, "status": t.status.value} for t in result.tasks
            ],
            handoffs=[
                {"from": h.from_agent, "to": h.to_agent, "reason": h.reason.value}
                for h in result.handoffs
            ],
            duration_ms=result.duration_ms,
        )
    except Exception as e:
        logger.exception("Orchestration error")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get(
    "/api/orchestrate/route",
    tags=["agents"],
    summary="Preview routing decision",
    description="Dry-run: ask the orchestrator which agent would handle this query (without executing).",
)
async def route_query(query: str = Query(..., description="Query string to route")):
    agent_id = await orchestrator.get_agent_for_query(query)
    return {"query": query[:100], "routed_to": agent_id}


# ── Analysis Engine Routes ────────────────────────────────────────────────


class OLAPRequest(BaseModel):
    measure: str = Field(..., description="度量列名（待聚合的数值列）", examples=["shortage_rate"])
    rows: list[str] = Field(..., description="行维度列表", examples=["base"])
    columns: list[str] = Field(
        default_factory=list, description="列维度列表（用于 pivot）", examples=["month"]
    )
    data: list | None = Field(
        None,
        description="原始数据（行列表）",
        examples=[["广东", "2026-06", 12.5], ["福建", "2026-06", 8.3]],
    )
    data_columns: list[str] | None = Field(
        None, description="data 对应的列名", examples=["base", "month", "shortage_rate"]
    )
    filters: dict[str, Any] = Field(
        default_factory=dict, description="过滤条件 {列名: 值}", examples=[{"month": "2026-06"}]
    )
    agg: str = Field("avg", description="聚合函数（avg/sum/min/max/count）", examples=["avg"])
    operation: str = Field(
        "drill", description="操作类型（drill/pivot/slice/rank/compare）", examples=["drill"]
    )


class SQLRequest(BaseModel):
    query: str = Field(..., description="自然语言查询", examples=["查询上月各基地缺货率"])
    table: str = Field("", description="目标表名（留空使用默认 data）")
    context: dict[str, Any] = Field(default_factory=dict, description="DDL/列名等上下文")


class ForecastRequest(BaseModel):
    periods: int = Field(3, description="预测未来期数", ge=1, le=120)
    freq: str = Field("ME", description="采样频率（ME=月、QE=季、D=天、h=小时）", examples=["ME"])
    model: str = Field(
        "auto", description="预测模型（auto/arima/exp_smooth/linear）", examples=["auto"]
    )
    data: list | None = Field(None, description="历史数据（行列表，首列为时间）")
    data_columns: list[str] | None = Field(None, description="data 列名", examples=["ds", "y"])


class AnomalyRequest(BaseModel):
    methods: list[str] = Field(
        default_factory=lambda: ["zscore", "rules"],
        description="异常检测方法列表",
        examples=["zscore", "rules"],
    )
    data: list | None = Field(None, description="数据（行列表）")
    data_columns: list[str] | None = Field(None, description="data 列名")


@app.post(
    "/api/engine/olap",
    tags=["olap"],
    summary="OLAP analysis (drill/pivot/slice/rank/compare)",
    description="Multi-dimensional OLAP analysis on user-provided tabular data. Supports drill/pivot/slice/rank/compare operations.",
)
async def olap_analyze(req: OLAPRequest):
    import pandas as pd

    if not req.data:
        raise HTTPException(
            status_code=400,
            detail="Missing 'data' field: pass a list of row-lists, e.g. [[col1, col2, ...], ...]",
        )
    if not req.data_columns:
        raise HTTPException(
            status_code=400,
            detail="Missing 'data_columns' field: pass the column names matching each position in 'data'.",
        )
    try:
        df = pd.DataFrame(req.data, columns=req.data_columns)
    except Exception as e:
        raise HTTPException(
            status_code=400, detail=f"Failed to build DataFrame from data: {e}"
        ) from e
    cube = DataCube(df)
    try:
        if req.operation == "pivot" and req.columns:
            result = cube.pivot(req.measure, req.rows, req.columns[0], req.filters, req.agg)
        elif req.operation == "slice" and req.filters:
            dim = req.rows[0] if req.rows else df.columns[0]
            result = cube.slice(req.measure, dim, req.filters, req.agg)
        elif req.operation == "rank":
            dim = req.rows[0] if req.rows else df.columns[0]
            result = cube.rank(req.measure, dim, top_n=10, agg=req.agg)
        elif req.operation == "compare":
            # Extract scalar dimension (req.rows[0] could be a list if parsed from JSON arrays)
            row_val = req.rows[0] if req.rows else "base"
            dim = row_val[0] if isinstance(row_val, list) else row_val
            dim_values = list(df[dim].unique()[:2])
            if len(dim_values) >= 2:
                result = cube.compare(req.measure, dim, dim_values[0], dim_values[1], agg=req.agg)
            else:
                result = cube.drill(req.measure, [dim], req.columns, req.filters, req.agg)
        else:
            result = cube.drill(req.measure, req.rows, req.columns, req.filters, req.agg)
        return {
            "data": result.data.to_dict(orient="records"),
            "columns": list(result.data.columns),
            "summary": result.summary,
            "rows": result.rows,
        }
    except Exception as e:
        logger.exception("OLAP error")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post(
    "/api/engine/sql",
    tags=["olap"],
    summary="Generate SQL from natural language",
    description="Generate a SQL query from a natural-language question (text-to-SQL). Returns the SQL string, confidence, and validation status.",
)
async def generate_sql(req: SQLRequest):
    try:
        sg = SQLGenerator()
        result = sg.generate(req.query, table=req.table or "data", context=req.context)
        return {
            "sql": result.sql,
            "confidence": result.confidence,
            "validated": result.validated,
            "error": result.error,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post(
    "/api/engine/forecast",
    tags=["olap"],
    summary="Time-series forecast",
    description="Run trend forecasting on time-series data. If `data` is omitted, demo synthetic data is used.",
)
async def forecast(req: ForecastRequest):
    import numpy as np
    import pandas as pd

    if req.data and req.data_columns:
        try:
            df = pd.DataFrame(req.data, columns=req.data_columns)
        except Exception as e:
            raise HTTPException(
                status_code=400, detail=f"Failed to build DataFrame from data: {e}"
            ) from e
    else:
        # Demo fallback — generates synthetic data for quick testing
        dates = pd.date_range(start="2025-01", periods=18, freq="ME")
        values = np.cumsum(np.random.normal(0.5, 0.1, 18)) + 20
        df = pd.DataFrame({"ds": dates, "y": values})
    fc = TrendForecaster()
    result = fc.predict(df, periods=req.periods, freq=req.freq, model=req.model)
    return {
        "predictions": result.predictions,
        "model_used": result.model_used,
        "trend_changes": fc.detect_trend_change(df),
    }


@app.post(
    "/api/engine/anomaly",
    tags=["olap"],
    summary="Anomaly detection",
    description="Detect anomalies in user-provided data using statistical methods (zscore/IQR) and rule-based checks. If `data` is omitted, demo synthetic data is used.",
)
async def detect_anomalies(req: AnomalyRequest):
    import numpy as np
    import pandas as pd

    if req.data and req.data_columns:
        try:
            df = pd.DataFrame(req.data, columns=req.data_columns)
        except Exception as e:
            raise HTTPException(
                status_code=400, detail=f"Failed to build DataFrame from data: {e}"
            ) from e
    else:
        # Demo fallback — generates synthetic data for quick testing
        np.random.seed(42)
        data = {
            "base": ["广东", "福建", "浙江", "江苏", "山东"] * 11,
            "shortage_rate": list(np.random.normal(15, 5, 50)) + [45, 2, 55, 70, 3],
            "freight_cost": list(np.random.normal(30000, 5000, 50))
            + [80000, 5000, 90000, 2000, 100000],
            "month": [f"2026-{m:02d}" for m in range(1, 12)] * 5,
        }
        df = pd.DataFrame(data)
    detector = AnomalyDetector()
    detector.add_rule("high_shortage", "shortage_rate > 30", "high")
    detector.add_rule("extreme_shortage", "shortage_rate > 50", "critical")
    report = detector.detect(df, methods=req.methods)
    return {
        "summary": report.summary(),
        "anomalies": [
            {
                "metric": a.metric,
                "value": a.value,
                "expected": a.expected,
                "severity": a.severity,
                "dimension": a.dimension,
                "method": a.method,
                "detail": a.detail,
            }
            for a in report.anomalies[:20]
        ],
    }


@app.get(
    "/api/engine/quality",
    tags=["olap"],
    summary="Data quality check (demo)",
    description="Run data quality checks on a demo dataset and return score + issues. Intended as a quick health demo for the OLAP engine.",
)
async def check_data_quality():
    import numpy as np
    import pandas as pd

    df = pd.DataFrame(
        {
            "base": [
                """\u5e7f\u4e1c""",
                """\u798f\u5efa""",
                """\u6d59\u6c5f""",
                """\u6c5f\u82cf""",
                """\u5c71\u4e1c""",
            ]
            * 4,
            "month": [f"2026-{m:02d}" for m in range(1, 5) for _ in range(5)],
            "shortage_rate": np.random.uniform(5, 30, 20),
            "freight_cost": np.random.uniform(10000, 50000, 20),
            "report_date": pd.date_range(end="2026-07-23", periods=20, freq="D"),
        }
    )
    from gleanchwah.engine.quality.data_quality import DataQualityChecker as DQC

    report = DQC().run_check(
        df, table_name="shortage_stats", required_cols=["base", "month", "shortage_rate"]
    )
    return {
        "score": report.score,
        "total_issues": report.total_issues,
        "issues": [
            {
                "category": i.category,
                "description": i.description,
                "severity": i.severity,
                "affected_rows": i.affected_rows,
            }
            for i in report.issues
        ],
        "table": report.table_name,
        "rows": report.row_count,
    }


class InstallDepsRequest(BaseModel):
    group: str = Field(
        "all", description="依赖组名（all/analysis/document/voice/...）", examples=["analysis"]
    )


@app.post(
    "/api/install-deps",
    tags=["admin"],
    summary="Install optional dependencies",
    description="Install optional heavy dependencies for a given group (analysis/document/voice/...). Runs pip install in a worker thread.",
)
async def install_deps(req: InstallDepsRequest):
    """Install optional heavy dependencies."""
    from gleanchwah.scripts.install_deps import check_group, install_group

    ok, missing = check_group(req.group)
    if ok:
        return {"status": "ok", "message": f"[{req.group}] 已全部安装"}

    # Run install in a thread to not block the event loop
    loop = asyncio.get_event_loop()
    success = await loop.run_in_executor(None, install_group, req.group, True)

    if success:
        return {"status": "ok", "message": f"[{req.group}] 安装成功"}
    else:
        raise HTTPException(status_code=500, detail=f"[{req.group}] 安装失败")


@app.get(
    "/api/install-deps/status",
    tags=["admin"],
    summary="Dependency status",
    description="Return install status for all optional dependency groups (label + missing packages).",
)
async def deps_status():
    """Check status of all optional dependency groups."""
    from gleanchwah.scripts.install_deps import DEP_GROUPS, check_group

    groups = {}
    for group in DEP_GROUPS:
        if group == "all":
            continue
        ok, missing = check_group(group)
        groups[group] = {
            "installed": ok,
            "label": DEP_GROUPS[group]["label"],
            "missing": missing,
        }
    return {"groups": groups}


# ── Document Pipeline ──────────────────────────────────────────────────────


from gleanchwah.document import DocParser, PostProcessor  # noqa: E402  (lazy: heavy optional deps)


class UploadPath(BaseModel):
    path: str = Field(..., description="本地文件绝对路径", examples=["/Users/me/report.pdf"])


class DocumentResponse(BaseModel):
    success: bool = Field(..., description="是否成功")
    text: str = Field("", description="提取的文本（前 5000 字符）")
    pages: int = Field(0, description="页数")
    tables: int = Field(0, description="识别的表格数量")
    formulas: int = Field(0, description="识别的公式数量")
    doc_type: str = Field("", description="识别出的文档类型", examples=["report"])
    error: str = Field("", description="错误信息（成功时为空）")
    duration_ms: float = Field(0.0, description="处理耗时（毫秒）")


class PostProcessResponse(BaseModel):
    doc_type: str = Field(..., description="文档类型")
    fields: list[dict] = Field(
        default_factory=list, description="抽取的字段（name/value/confidence）"
    )
    summary: str = Field("", description="生成的内容摘要")
    tags: list[str] = Field(default_factory=list, description="自动标签")


@app.post(
    "/api/document/parse",
    response_model=DocumentResponse,
    tags=["admin"],
    summary="Parse document file",
    description="Parse a document file (PDF/Word/Excel/Image) using the MinerU pipeline. Returns text + structure metadata.",
)
async def parse_document(data: UploadPath):
    """Parse a document file with MinerU pipeline."""
    parser = DocParser()
    result = parser.process_file(data.path)
    return DocumentResponse(
        success=result.error is None,
        text=result.text[:5000],
        pages=result.pages,
        tables=len(result.tables),
        formulas=len(result.formulas),
        doc_type=result.doc_type,
        error=result.error or "",
        duration_ms=result.duration_ms,
    )


@app.post(
    "/api/document/extract",
    tags=["admin"],
    summary="Extract structured fields from document",
    description="Parse a document and run post-processing to extract structured fields, summary, and tags.",
)
async def extract_fields(data: UploadPath):
    """Parse document and extract structured fields."""
    parser = DocParser()
    result = parser.process_file(data.path)
    if result.error:
        raise HTTPException(400, result.error)

    post = PostProcessor()
    pp = post.process(result)
    return PostProcessResponse(
        doc_type=pp.doc_type,
        fields=[{"name": f.name, "value": f.value, "confidence": f.confidence} for f in pp.fields],
        summary=pp.summary,
        tags=pp.tags,
    )


# ── RAG / Knowledge Base ───────────────────────────────────────────────────


class KBCreateRequest(BaseModel):
    name: str = Field(..., description="知识库名称（唯一）", examples=["product-manual"])
    description: str = Field("", description="知识库描述", examples=["产品手册与 FAQ"])


class KBAddTextRequest(BaseModel):
    text: str = Field(..., description="要添加的文本内容（将自动分块+嵌入）")
    kb_name: str = Field("default", description="目标知识库名", examples=["product-manual"])


class KBSearchRequest(BaseModel):
    query: str = Field(..., description="检索查询", examples=["退货政策"])
    kb_name: str = Field("default", description="知识库名", examples=["product-manual"])
    top_k: int = Field(5, description="返回 top-k 片段", ge=1, le=50)


_rag_manager = None


def get_rag():
    global _rag_manager
    if _rag_manager is None:
        from gleanchwah.rag import KBManager

        _rag_manager = KBManager()
        _rag_manager.embedder.use_local = False
    return _rag_manager


@app.get(
    "/api/rag/kbs",
    tags=["admin"],
    summary="List knowledge bases",
    description="Return all knowledge bases with their chunk counts and creation time.",
)
async def list_kbs():
    mgr = get_rag()
    kbs = mgr.list_kbs()
    return {
        "kbs": [
            {
                "name": kb.name,
                "description": kb.description,
                "chunk_count": kb.chunk_count,
                "created_at": kb.created_at,
            }
            for kb in kbs
        ]
    }


@app.post(
    "/api/rag/kbs",
    status_code=201,
    tags=["admin"],
    summary="Create knowledge base",
    description="Create a new (empty) knowledge base.",
)
async def create_kb(data: KBCreateRequest):
    mgr = get_rag()
    kb = mgr.create_kb(data.name, data.description)
    return {"name": kb.name, "description": kb.description, "chunk_count": kb.chunk_count}


@app.delete(
    "/api/rag/kbs/{name}",
    tags=["admin"],
    summary="Delete knowledge base",
    description="Delete a knowledge base and all its chunks. Returns 404 if not found.",
)
async def delete_kb(name: str):
    mgr = get_rag()
    ok = mgr.delete_kb(name)
    if not ok:
        raise HTTPException(404, f"Knowledge base '{name}' not found")
    return {"deleted": name}


@app.post(
    "/api/rag/add",
    tags=["admin"],
    summary="Add text to knowledge base",
    description="Chunk, embed, and store a text passage into the specified knowledge base.",
)
async def add_text(data: KBAddTextRequest):
    mgr = get_rag()
    n = mgr.add_text(data.text, kb_name=data.kb_name)
    return {"chunks_added": n, "kb_name": data.kb_name}


@app.post(
    "/api/rag/search",
    tags=["admin"],
    summary="Search knowledge base",
    description="Semantic search over the specified knowledge base. Returns top-k chunks ranked by relevance.",
)
async def search_kb(data: KBSearchRequest):
    mgr = get_rag()
    result = mgr.search(data.query, kb_name=data.kb_name, top_k=data.top_k)
    return {
        "query": result.query,
        "results": [
            {"text": c.text[:500], "score": c.score, "metadata": c.metadata} for c in result.chunks
        ],
        "total_time_ms": result.total_time_ms,
        "method": result.method,
    }


# ── File Upload ─────────────────────────────────────────────────────────────

from fastapi import UploadFile as FastUploadFile, File as FastFile  # noqa: E402
import shutil as _shutil  # noqa: E402

_UPLOAD_DIR = Path(_env_get("GLEANCHWAH_UPLOAD_DIR", "") or str(Path.home() / ".gleanchwah" / "uploads"))
_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


@app.post(
    "/api/upload",
    tags=["admin"],
    summary="Upload files",
    description="Upload one or more files. Returns file paths for use in chat and document processing.",
)
def _sanitize_filename(name: str) -> str:
    """Strip path separators and directory traversal from uploaded filename."""
    basename = Path(name).name
    safe = basename.replace("..", "").replace("\\", "").replace("/", "")
    return safe or "unnamed"


async def upload_files(files: list[FastUploadFile] = FastFile(...)):
    """Accept multipart file uploads and save to the upload directory."""
    results = []
    for f in files:
        safe_name = _sanitize_filename(f.filename or "unnamed")
        dest = _UPLOAD_DIR / safe_name
        if dest.exists():
            stem = dest.stem
            suffix = dest.suffix
            dest = _UPLOAD_DIR / f"{stem}_{int(_time.time()*1000)}{suffix}"
        with open(dest, "wb") as out:
            content = await f.read()
            out.write(content)
        rel_path = dest.name
        url = f"/uploads/{rel_path}"
        is_image = (dest.suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg", ".ico"})
        results.append({
            "filename": f.filename,
            "path": str(dest),
            "url": url,
            "size": len(content),
            "content_type": f.content_type or "",
            "is_image": is_image,
        })
    return {"uploaded": results, "upload_dir": str(_UPLOAD_DIR)}


# ── Speech-to-Text (Whisper) ────────────────────────────────────────────────

_whisper_model = None


def _get_whisper_model():
    global _whisper_model
    if _whisper_model is None:
        import whisper
        _whisper_model = whisper.load_model("base")
    return _whisper_model


@app.post(
    "/api/stt",
    tags=["chat"],
    summary="Speech to text",
    description="Accept an audio recording (webm/wav) and return transcribed text using Whisper.",
)
async def speech_to_text(audio: FastUploadFile = FastFile(...)):
    """Transcribe audio using OpenAI Whisper (local, model cached)."""
    import tempfile
    try:
        import whisper
    except ImportError:
        raise HTTPException(status_code=501, detail="Whisper not installed")

    content = await audio.read()
    if len(content) < 100:
        return {"text": "", "error": "Audio too short"}

    suffix = Path(audio.filename or "audio.webm").suffix or ".webm"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(content)
        tmp_path = tmp.name

    try:
        loop = asyncio.get_event_loop()
        model = await loop.run_in_executor(None, _get_whisper_model)
        result = await loop.run_in_executor(None, lambda: model.transcribe(tmp_path, language="zh"))
        text = result.get("text", "").strip()
        return {"text": text}
    except Exception as e:
        return {"text": "", "error": str(e)}
    finally:
        Path(tmp_path).unlink(missing_ok=True)


# ── Static File Serving (embedded UI) ───────────────────────────────────────

from fastapi.responses import FileResponse  # noqa: E402  (section-local import)
from fastapi.staticfiles import StaticFiles  # noqa: E402  (section-local import)

# Mount uploads directory for HTTP access (images, documents, etc.)
app.mount("/uploads", StaticFiles(directory=str(_UPLOAD_DIR)), name="uploads")

# Look for the embedded UI in the installed package
_UI_DIR: Path | None = None

_ui_candidates = [
    Path(__file__).resolve().parent.parent.parent / "gleanchwah" / "ui_dist",
    Path(__file__).resolve().parent.parent.parent / "desktop" / "ui" / "dist",
    Path.home() / ".gleanchwah" / "ui",
]
# Also check sys.path for installed package locations
import sys  # noqa: E402  (section-local import)

for _sp in sys.path:
    _candidate = Path(_sp) / "gleanchwah" / "ui_dist"
    if _candidate.is_dir():
        _ui_candidates.insert(0, _candidate)

# PyInstaller --onefile extracts bundled data to sys._MEIPASS at runtime —
# the UI lives at <_MEIPASS>/gleanchwah/ui_dist thanks to the --add-data flag
# in tools/build_desktop_runtime.py.
_meipass = getattr(sys, "_MEIPASS", None)
if _meipass:
    _ui_candidates.insert(0, Path(_meipass) / "gleanchwah" / "ui_dist")
    _ui_candidates.insert(0, Path(_meipass) / "gleanchwah-ui")

# Electron extraResources: production installs ship the UI at
# process.resourcesPath/ui (sibling of server/). The Electron main.js does not
# load it directly (it loads http://127.0.0.1:8765), so we serve it from here.
if "ELECTRON_RESOURCES_PATH" in os.environ:
    _res = Path(os.environ["ELECTRON_RESOURCES_PATH"])
    _ui_candidates.insert(0, _res / "ui" / "gleanchwah" / "ui_dist")
    _ui_candidates.insert(0, _res / "gleanchwah" / "ui_dist")

for _p in _ui_candidates:
    if _p.is_dir() and (_p / "index.html").exists():
        _UI_DIR = _p
        logger.info("Serving UI from %s", _UI_DIR)
        break
else:
    if _ui_candidates:
        logger.warning(
            "No valid UI bundle found. Tried %s. "
            "Run `cd desktop/ui && npm run build` to rebuild, "
            "or rebuild the PyInstaller runtime with --add-data.",
            [str(p) for p in _ui_candidates],
        )

# ── CodeGraph API ─────────────────────────────────────────────────────────


try:
    from gleanchwah.codegraph.indexer import ProjectIndexer, default_graph_dir
    from gleanchwah.codegraph.queries import CodeGraphQueries

    _CODEGRAPH_AVAILABLE = True
except ImportError:
    _CODEGRAPH_AVAILABLE = False

try:
    from gleanchwah.gwt.workspace import GlobalWorkspace

    _GWT_AVAILABLE = True
except ImportError:
    _GWT_AVAILABLE = False


class CodeGraphIndexRequest(BaseModel):
    path: str = "."
    source_dir: str = ""


class CodeGraphSearchRequest(BaseModel):
    query: str
    limit: int = 10
    kind: str = ""


class CodeGraphTraverseRequest(BaseModel):
    query: str
    depth: int = 5
    limit: int = 100


@app.get("/api/codegraph/projects", tags=["codegraph"], summary="List indexed projects")
async def codegraph_list_projects() -> dict[str, Any]:
    if not _CODEGRAPH_AVAILABLE:
        raise HTTPException(503, "CodeGraph dependencies not installed")
    graph_dir = default_graph_dir()
    projects = sorted(p.stem for p in graph_dir.glob("*.json"))
    return {"projects": projects, "count": len(projects)}


@app.post(
    "/api/codegraph/{project_id}/index", tags=["codegraph"], summary="Index a project directory"
)
async def codegraph_index(project_id: str, payload: CodeGraphIndexRequest) -> dict[str, Any]:
    if not _CODEGRAPH_AVAILABLE:
        raise HTTPException(503, "CodeGraph dependencies not installed")
    raw_path = payload.source_dir or payload.path
    root = Path(raw_path).resolve()
    if not root.exists():
        raise HTTPException(400, f"Path does not exist: {root}")
    indexer = ProjectIndexer(project_id, root)
    snapshot = indexer.index()
    graph_dir = default_graph_dir()
    indexer.save_snapshot(graph_dir)
    indexer.save_graphml(graph_dir)
    return {
        "project_id": snapshot.project_id,
        "root": snapshot.root,
        "files": len(indexer._indexed_files),
        "symbols": indexer.store.node_count,
        "relations": indexer.store.edge_count,
    }


def _load_codegraph_queries(project_id: str) -> CodeGraphQueries:
    graph_dir = default_graph_dir()
    snapshot_path = graph_dir / f"{project_id}.json"
    if not snapshot_path.exists():
        raise HTTPException(404, f"Project not indexed: {project_id}")
    indexer = ProjectIndexer.load_snapshot(snapshot_path)
    return CodeGraphQueries(indexer.store)


@app.post("/api/codegraph/{project_id}/search", tags=["codegraph"], summary="Search symbols")
async def codegraph_search(project_id: str, payload: CodeGraphSearchRequest) -> dict[str, Any]:
    if not _CODEGRAPH_AVAILABLE:
        raise HTTPException(503, "CodeGraph dependencies not installed")
    queries = _load_codegraph_queries(project_id)
    results = queries.search(
        payload.query,
        top_k=payload.limit,
        kind=payload.kind or None,
    )
    return {
        "project_id": project_id,
        "query": payload.query,
        "count": len(results),
        "results": [
            {
                "rank": r.rank,
                "score": r.score,
                "symbol": r.symbol.to_dict(),
            }
            for r in results
        ],
    }


@app.post("/api/codegraph/{project_id}/context", tags=["codegraph"], summary="Symbol 360° context")
async def codegraph_context(project_id: str, payload: CodeGraphSearchRequest) -> dict[str, Any]:
    if not _CODEGRAPH_AVAILABLE:
        raise HTTPException(503, "CodeGraph dependencies not installed")
    queries = _load_codegraph_queries(project_id)
    symbol_id = queries.find_symbol_id(payload.query)
    if not symbol_id:
        raise HTTPException(404, f"Symbol not found: {payload.query}")
    ctx = queries.context(symbol_id)
    if ctx is None:
        raise HTTPException(404, f"Context not available: {symbol_id}")
    return {"project_id": project_id, "symbol_id": symbol_id, "context": ctx.to_dict()}


@app.post("/api/codegraph/{project_id}/impact", tags=["codegraph"], summary="Impact analysis")
async def codegraph_impact(project_id: str, payload: CodeGraphTraverseRequest) -> dict[str, Any]:
    if not _CODEGRAPH_AVAILABLE:
        raise HTTPException(503, "CodeGraph dependencies not installed")
    queries = _load_codegraph_queries(project_id)
    symbol_id = queries.find_symbol_id(payload.query)
    if not symbol_id:
        raise HTTPException(404, f"Symbol not found: {payload.query}")
    result = queries.impact(symbol_id, depth=payload.depth, max_paths=payload.limit)
    if result is None:
        raise HTTPException(404, f"Impact analysis failed: {symbol_id}")
    return {
        "project_id": project_id,
        "symbol_id": symbol_id,
        "impact": result.to_dict(store=queries.store),
    }


@app.post(
    "/api/codegraph/{project_id}/process", tags=["codegraph"], summary="Execution flow discovery"
)
async def codegraph_process(project_id: str, payload: CodeGraphTraverseRequest) -> dict[str, Any]:
    if not _CODEGRAPH_AVAILABLE:
        raise HTTPException(503, "CodeGraph dependencies not installed")
    queries = _load_codegraph_queries(project_id)
    symbol_id = queries.find_symbol_id(payload.query)
    paths: list[Any]
    if symbol_id:
        paths = [
            p.to_dict(store=queries.store)
            for p in queries.execution_paths(
                from_symbol=symbol_id,
                max_depth=payload.depth,
                max_paths=payload.limit,
            )
        ]
    else:
        paths = [
            p.to_dict(store=queries.store)
            for p in queries.execution_paths(
                max_depth=payload.depth,
                max_paths=payload.limit,
            )
        ]
    return {"project_id": project_id, "query": payload.query, "count": len(paths), "paths": paths}


@app.get(
    "/api/codegraph/{project_id}/summary", tags=["codegraph"], summary="Execution flow summary"
)
async def codegraph_summary(project_id: str) -> dict[str, Any]:
    if not _CODEGRAPH_AVAILABLE:
        raise HTTPException(503, "CodeGraph dependencies not installed")
    queries = _load_codegraph_queries(project_id)
    return {"project_id": project_id, **queries.summarize_processes()}


# ── GWT (Global Workspace Theory) API ───────────────────────────────────────


_gwt_workspaces: dict[str, GlobalWorkspace] = {}


class GWTThinkRequest(BaseModel):
    query: str = Field(
        ..., description="用户查询", examples=["分析 refactor 影响范围"], min_length=1
    )
    workspace_id: str = Field("", description="工作空间 ID（留空则新建）")
    project_id: str = Field("", description="CodeGraph 项目 ID（启用代码专家）")
    cycle_period_ms: float = Field(150.0, description="认知周期时长（毫秒）", ge=50, le=1000)
    max_cycles: int = Field(3, description="最大认知周期数", ge=1, le=20)


class GWTCycleRequest(BaseModel):
    contents: list[dict[str, Any]] = Field(
        ..., description="进入工作空间的内容列表（每项需含 content_type/source/payload）"
    )
    workspace_id: str = Field("", description="工作空间 ID（留空则新建）")
    project_id: str = Field("", description="CodeGraph 项目 ID（启用代码专家）")


class GWTResponse(BaseModel):
    workspace_id: str = Field(..., description="工作空间 ID")
    cycles: list[dict[str, Any]] = Field(default_factory=list, description="认知周期结果")
    summary: dict[str, Any] = Field(default_factory=dict, description="周期摘要")


def _get_or_create_gwt_workspace(
    workspace_id: str,
    project_id: str = "",
    cycle_period_ms: float = 150.0,
    max_cycles: int = 3,
) -> GlobalWorkspace:
    if not _GWT_AVAILABLE:
        raise HTTPException(503, "GWT core not available")
    wid = workspace_id or str(uuid.uuid4())[:8]
    if wid in _gwt_workspaces:
        return _gwt_workspaces[wid]

    codegraph_queries = None
    if project_id and _CODEGRAPH_AVAILABLE:
        try:
            codegraph_queries = _load_codegraph_queries(project_id)
        except HTTPException:
            codegraph_queries = None

    ws = GlobalWorkspace(
        workspace_id=wid,
        memory=memory,
        codegraph_queries=codegraph_queries,
        cycle_period_ms=cycle_period_ms,
        max_cycles=max_cycles,
    )
    _gwt_workspaces[wid] = ws
    return ws


@app.post("/api/gwt/think", tags=["gwt"], summary="Run GWT cognitive loop")
async def gwt_think(req: GWTThinkRequest) -> GWTResponse:
    """Run the Global Workspace Theory loop on a user query."""
    ws = _get_or_create_gwt_workspace(
        req.workspace_id,
        project_id=req.project_id,
        cycle_period_ms=req.cycle_period_ms,
        max_cycles=req.max_cycles,
    )
    cycles = await ws.think(req.query)
    return GWTResponse(
        workspace_id=ws.workspace_id,
        cycles=[c.to_dict() for c in cycles],
        summary={
            "total_cycles": len(cycles),
            "total_duration_ms": sum(c.duration_ms for c in cycles),
            "active_specialists": list({sid for c in cycles for sid in c.active_specialists}),
        },
    )


@app.post("/api/gwt/cycle", tags=["gwt"], summary="Run a single GWT cycle")
async def gwt_cycle(req: GWTCycleRequest) -> GWTResponse:
    """Run a single explicit cognitive cycle with provided workspace contents."""
    from gleanchwah.gwt.models import ContentType, WorkspaceContent

    ws = _get_or_create_gwt_workspace(req.workspace_id, project_id=req.project_id)
    contents: list[WorkspaceContent] = []
    for item in req.contents:
        contents.append(
            WorkspaceContent(
                content_type=ContentType(item.get("content_type", "observation")),
                source=item.get("source", "api"),
                payload=item.get("payload", {}),
                salience=float(item.get("salience", 0.5)),
            )
        )
    cycle = await ws.run_cycle(contents)
    return GWTResponse(
        workspace_id=ws.workspace_id,
        cycles=[cycle.to_dict()],
        summary={
            "active_specialists": cycle.active_specialists,
            "duration_ms": cycle.duration_ms,
        },
    )


@app.get("/api/gwt/state", tags=["gwt"], summary="Get workspace state")
async def gwt_state(workspace_id: str = Query(..., description="工作空间 ID")):
    """Return the current snapshot of a GWT workspace."""
    ws = _gwt_workspaces.get(workspace_id)
    if ws is None:
        raise HTTPException(404, f"Workspace '{workspace_id}' not found")
    return ws.snapshot().to_dict()


@app.post("/api/gwt/reset", tags=["gwt"], summary="Reset workspace")
async def gwt_reset(workspace_id: str = Query(..., description="工作空间 ID")):
    """Reset a GWT workspace, clearing contents and cycles."""
    ws = _gwt_workspaces.get(workspace_id)
    if ws is None:
        raise HTTPException(404, f"Workspace '{workspace_id}' not found")
    ws.reset()
    return {"status": "ok", "workspace_id": workspace_id}


if _UI_DIR:
    # Capture into a non-Optional local so closures keep a narrowed Path.
    _ui_dir: Path = _UI_DIR
    _ui_root = _ui_dir.resolve()
    app.mount("/assets", StaticFiles(directory=str(_ui_dir / "assets")), name="ui_assets")

    @app.get("/")
    async def serve_ui_index():
        return FileResponse(str(_ui_dir / "index.html"))

    @app.get("/{full_path:path}")
    async def serve_ui_spa(full_path: str):
        """SPA catch-all — serves index.html for any non-API route."""
        candidate = (_ui_dir / full_path).resolve()
        # Path-traversal guard: never serve files outside the UI root,
        # even if the path contains '..' segments.
        if candidate.is_file() and candidate.is_relative_to(_ui_root):
            return FileResponse(str(candidate))
        return FileResponse(str(_ui_dir / "index.html"))


# ── LLM Provider Management (Phase D) ────────────────────────────────────


class SwitchProviderRequest(BaseModel):
    name: str
    api_key: str = ""
    base_url: str = ""


@app.post("/api/llm/providers/switch")
async def llm_switch_provider(payload: SwitchProviderRequest, request: Request):
    """Runtime hot-switch: register or update an LLM provider."""
    mf = getattr(request.app.state, "model_factory", None)
    if mf is None:
        raise HTTPException(500, "Model factory not initialized")
    ok = mf.switch_provider(
        payload.name,
        api_key=payload.api_key,
        base_url=payload.base_url,
    )
    return {"success": ok, "provider": payload.name}


@app.get("/api/llm/providers")
async def llm_list_providers(request: Request):
    """List all configured LLM providers."""
    mf = getattr(request.app.state, "model_factory", None)
    if mf is None:
        raise HTTPException(500, "Model factory not initialized")
    providers = mf.list_providers()
    return {"providers": providers, "count": len(providers)}


# ── Onboarding ──────────────────────────────────────────────────────────────


@app.get("/api/onboarding/status", tags=["onboarding"], summary="Check onboarding status")
async def onboarding_status():
    """检查是否已完成初始设置。"""
    from gleanchwah.core.onboarding import ONBOARDING_FLAG

    flag = Path.home() / ".gleanchwah" / ONBOARDING_FLAG
    return {"completed": flag.exists()}


@app.post("/api/onboarding/complete", tags=["onboarding"], summary="Mark onboarding complete")
async def onboarding_complete():
    """标记初始设置完成。"""
    from gleanchwah.core.onboarding import ONBOARDING_FLAG

    flag = Path.home() / ".gleanchwah" / ONBOARDING_FLAG
    flag.parent.mkdir(parents=True, exist_ok=True)
    flag.write_text(datetime.now().isoformat(), encoding="utf-8")
    return {"success": True}


@app.get("/api/onboarding/providers", tags=["onboarding"], summary="List available providers")
async def onboarding_providers():
    """列出所有可用 Provider 及其元数据（用于 onboarding 选择）。"""
    from gleanchwah.core.providers import DEFAULT_PROVIDERS

    result = []
    for name, spec in DEFAULT_PROVIDERS.items():
        result.append({
            "name": name,
            "base_url": spec.base_url,
            "default_chat_model": spec.default_chat_model,
            "requires_api_key": spec.requires_api_key,
            "supports_fc": spec.supports_function_calling,
            "doc_url": spec.doc_url,
        })
    return {"providers": result, "count": len(result)}


@app.get("/api/onboarding/kits", tags=["onboarding"], summary="List available expert kits")
async def onboarding_kits(request: Request):
    """列出所有可用 Expert Kit（用于 onboarding 选择）。"""
    ctx = getattr(request.app.state, "app_context", None)
    if ctx is None:
        return {"kits": [], "count": 0}
    kits = ctx.expert_kits.list()
    return {
        "kits": [{"name": k.name, "description": k.description, "skills": k.skills} for k in kits],
        "count": len(kits),
    }


# ── Custom OpenAPI schema ──────────────────────────────────────────────────


def custom_openapi() -> dict[str, Any]:
    """Custom OpenAPI schema with additional metadata.

    Adds:
    - Server URLs (local + loopback)
    - BearerAuth security scheme
    - Default security requirement on all paths (except /api/health)
    """
    if app.openapi_schema:
        return app.openapi_schema
    from fastapi.openapi.utils import get_openapi

    schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
        tags=app.openapi_tags,
    )
    # Add server URLs
    schema["servers"] = [
        {
            "url": os.getenv("GLEANCHWAH_OPENAPI_SERVER_URL", "http://127.0.0.1:8765"),
            "description": os.getenv("GLEANCHWAH_OPENAPI_SERVER_DESC", "Local Desktop"),
        },
    ]
    # Add security schemes
    schema.setdefault("components", {}).setdefault("securitySchemes", {})
    schema["components"]["securitySchemes"]["BearerAuth"] = {
        "type": "http",
        "scheme": "bearer",
        "bearerFormat": "JWT",
        "description": "从 POST /api/auth/login 获取 access_token",
    }
    # Mark all paths as needing auth (except health)
    for path, methods in schema.get("paths", {}).items():
        for op in methods.values():
            if path != "/api/health":
                op.setdefault("security", [{"BearerAuth": []}])
    app.openapi_schema = schema
    return schema


app.openapi = custom_openapi  # type: ignore[method-assign]


# ── Entry point ────────────────────────────────────────────────────────────


def _parse_cli_args(argv: list[str] | None = None) -> tuple[str, int]:
    """Parse optional host/port from command line."""
    args = argv if argv is not None else sys.argv[1:]
    host = "127.0.0.1"
    port = 8765
    if args:
        host = args[0]
    if len(args) >= 2:
        try:
            port = int(args[1])
        except ValueError:
            logger.warning("Invalid port %r; using default %s", args[1], port)
    return host, port


def run(host: str | None = None, port: int | None = None) -> None:
    import uvicorn

    cli_host, cli_port = _parse_cli_args()
    env_host = _env_get("GLEANCHWAH_API_HOST", "127.0.0.1")
    env_port = int(_env_get("GLEANCHWAH_API_PORT", "8765"))
    host = host or cli_host or env_host
    port = port or cli_port or env_port

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    )
    logger.info("Starting GleanChwah API on %s:%s", host, port)
    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    run()


# ──────────────────────────────────────────────────────────────────────

