"""Extended API routers for GleanChwah features.

This module keeps the new feature endpoints (community registry + hub,
multimodal gateway, workflow engine, observability, dashboard metrics) in a
single place so the core ``api.py`` stays untouched.  It is mounted by
``api.py`` via ``include_extensions(app)``.

All heavy imports are deferred into the handlers so a missing optional
dependency degrades a single endpoint instead of breaking startup.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException

logger = logging.getLogger(__name__)


# ── Community: online registry ──────────────────────────────────────────────

registry_router = APIRouter(prefix="/api/registry", tags=["registry"])


@registry_router.get("/skills")
def registry_list_skills(category: str | None = None, keyword: str | None = None):
    from gleanchwah.community import service

    return {"skills": service.list_skills(category=category, keyword=keyword)}


@registry_router.get("/skills/{name}")
def registry_get_skill(name: str):
    from gleanchwah.community import service

    skill = service.get_skill(name)
    if skill is None:
        raise HTTPException(status_code=404, detail=f"skill '{name}' not found")
    return skill


@registry_router.post("/submit")
def registry_submit(entry: dict[str, Any]):
    from gleanchwah.community import service

    ok, msg = service.submit_skill(entry)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"ok": True, "message": msg}


@registry_router.post("/validate")
def registry_validate(entry: dict[str, Any]):
    from gleanchwah.community import service

    report = service.validate_entry(entry)
    return {"ok": report.ok, "issues": [i.as_dict() for i in report.issues]}


@registry_router.get("/validate-file")
def registry_validate_file():
    from gleanchwah.community import service

    report = service.validate_registry_file()
    return {"ok": report.ok, "issues": [i.as_dict() for i in report.issues]}


# ── Community: Hub ecosystem ────────────────────────────────────────────────

hub_router = APIRouter(prefix="/api/hub", tags=["hub"])


@hub_router.get("/stats")
def hub_stats():
    from gleanchwah.community.hub import Hub

    stats = Hub().stats()
    stats["total"] = sum(v for k, v in stats.items() if isinstance(v, int))
    return stats


@hub_router.get("/prompts")
def hub_prompts(keyword: str | None = None):
    from gleanchwah.community.hub import Hub

    prompts = Hub().prompts.list()
    if keyword:
        kw = keyword.lower()
        prompts = [p for p in prompts if kw in p["name"].lower() or kw in p["description"].lower()]
    return {"prompts": prompts}


@hub_router.get("/agents")
def hub_agents(keyword: str | None = None):
    from gleanchwah.community.hub import Hub

    agents = Hub().agents.list()
    if keyword:
        kw = keyword.lower()
        agents = [a for a in agents if kw in a["name"].lower() or kw in a["description"].lower()]
    return {"agents": agents}


@hub_router.get("/workflows")
def hub_workflows(keyword: str | None = None):
    from gleanchwah.community.hub import Hub

    wfs = Hub().workflows.list()
    if keyword:
        kw = keyword.lower()
        wfs = [w for w in wfs if kw in w["name"].lower() or kw in w["description"].lower()]
    return {"workflows": wfs}


@hub_router.get("/mcp-servers")
def hub_mcp_servers(keyword: str | None = None):
    from gleanchwah.community.hub import Hub

    servers = Hub().mcp_servers.list()
    if keyword:
        kw = keyword.lower()
        servers = [s for s in servers if kw in s["name"].lower() or kw in s["description"].lower()]
    return {"mcp_servers": servers}


@hub_router.get("/search")
def hub_search(keyword: str):
    from gleanchwah.community.hub import Hub

    return Hub().search(keyword)


@hub_router.get("/list")
def hub_list_resources(resource_type: str = "all"):
    """List all Hub resources, optionally filtered by type."""
    from gleanchwah.community.hub import Hub

    hub = Hub()
    result: dict[str, Any] = {}
    if resource_type in ("all", "prompts"):
        result["prompts"] = hub.prompts.list()
    if resource_type in ("all", "agents"):
        result["agents"] = hub.agents.list()
    if resource_type in ("all", "workflows"):
        result["workflows"] = hub.workflows.list()
    if resource_type in ("all", "packs"):
        result["packs"] = hub.packs.list()
    if resource_type in ("all", "mcp"):
        result["mcp_servers"] = hub.mcp_servers.list()
    return result


@hub_router.get("/info/{name}")
def hub_resource_info(name: str):
    """Get detailed information about a specific Hub resource."""
    from gleanchwah.community.hub import Hub

    hub = Hub()
    loaders: list[tuple[str, Any]] = [
        ("prompt", hub.prompts),
        ("agent", hub.agents),
        ("workflow", hub.workflows),
        ("pack", hub.packs),
        ("mcp-server", hub.mcp_servers),
    ]
    for rt_name, loader in loaders:
        try:
            resource = loader.load(name)
            data: dict[str, Any] = {}
            if hasattr(resource, "__dict__"):
                data = {k: v for k, v in vars(resource).items() if not k.startswith("_")}
            elif isinstance(resource, dict):
                data = resource
            data["_type"] = rt_name
            return data
        except KeyError:
            continue
    raise HTTPException(status_code=404, detail=f"Resource '{name}' not found")


@hub_router.get("/registry")
def hub_browse_registry():
    """Return the full community registry."""
    import json
    from pathlib import Path

    reg_path = Path(__file__).resolve().parents[2] / "community" / "registry.json"
    if not reg_path.exists():
        raise HTTPException(status_code=404, detail="Registry not found")
    return json.loads(reg_path.read_text(encoding="utf-8"))


# ── Multimodal gateway ──────────────────────────────────────────────────────

mm_router = APIRouter(prefix="/api/multimodal", tags=["multimodal"])


@mm_router.post("/process")
async def multimodal_process(payload: dict[str, Any]):
    from gleanchwah.multimodal import process_bytes, process_file

    path = payload.get("path")
    if path:
        result = await process_file(path, languages=payload.get("languages", ["zh", "en"]))
        return {"modality": result.modality, "text": result.text, "meta": result.meta,
                "prompt": result.to_prompt()}
    # raw bytes path
    import base64

    data_b64 = payload.get("data")
    if not data_b64:
        raise HTTPException(status_code=400, detail="provide 'path' or base64 'data'")
    data = base64.b64decode(data_b64)
    modality = payload.get("modality", "text")
    result = process_bytes(data, modality, filename=payload.get("filename", "input"))
    return {"modality": result.modality, "text": result.text, "meta": result.meta,
            "prompt": result.to_prompt()}


# ── Workflow engine ──────────────────────────────────────────────────────────

wf_router = APIRouter(prefix="/api/workflows", tags=["workflow"])


@wf_router.get("")
def workflows_list():
    from gleanchwah.workflow import default_workflow_dir, list_workflows

    return {"workflows": list_workflows(default_workflow_dir())}


@wf_router.post("/run")
async def workflows_run(payload: dict[str, Any]):
    from gleanchwah.workflow import default_workflow_dir, run_workflow

    name = payload.get("name") or payload.get("path")
    if not name:
        raise HTTPException(status_code=400, detail="provide 'name' or 'path'")
    path = payload.get("path")
    if not path:
        from pathlib import Path

        path = default_workflow_dir() / f"{name}.yaml"
        if not Path(path).exists():
            path = default_workflow_dir() / f"{name}.json"
    if not Path(path).exists():
        raise HTTPException(status_code=404, detail=f"workflow not found: {path}")
    result = await run_workflow(path, context=payload.get("context"))
    return {
        "run_id": result.run_id,
        "workflow": result.workflow,
        "success": result.success,
        "duration_s": result.duration_s,
        "node_status": result.node_status,
        "outputs": result.outputs,
        "error": result.error,
    }


# ── Observability ────────────────────────────────────────────────────────────

obs_router = APIRouter(prefix="/api/observability", tags=["observability"])


@obs_router.get("/status")
def observability_status():
    from gleanchwah.observability import degradation_manager, metrics

    report = degradation_manager.health_report()
    snapshot = metrics.snapshot() if hasattr(metrics, "snapshot") else {}
    return {
        "status": report["status"],
        "subsystems": report["subsystems"],
        "metrics": snapshot,
    }


@obs_router.get("/degradation")
def observability_degradation():
    from gleanchwah.observability import degradation_manager

    return degradation_manager.health_report()


# ── Dashboard aggregated metrics ────────────────────────────────────────────

dash_router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@dash_router.get("/metrics")
def dashboard_metrics():
    """Aggregate real system metrics for the frontend Dashboard."""
    from gleanchwah.observability import degradation_manager, metrics

    data: dict[str, Any] = {
        "status": "healthy",
        "agents": 0,
        "skills": 0,
        "knowledge_bases": 0,
        "learning_pending": 0,
        "memory": {},
        "observability": {},
    }

    # agents
    try:
        from gleanchwah.community.hub import Hub

        data["agents"] = len(Hub().agents.list())
    except Exception as e:  # pragma: no cover
        logger.debug("dashboard agents: %s", e)

    # skills
    try:
        from gleanchwah.community import service

        data["skills"] = len(service.list_skills())
    except Exception as e:  # pragma: no cover
        logger.debug("dashboard skills: %s", e)

    # knowledge bases
    try:
        from gleanchwah.rag import RAGStore

        store = RAGStore.default()
        data["knowledge_bases"] = len(getattr(store, "list_kbs", lambda: [])() or [])
    except Exception as e:  # pragma: no cover
        logger.debug("dashboard kb: %s", e)

    # learning pending
    try:
        from gleanchwah.learning import ReviewStore

        rs = ReviewStore.default()
        data["learning_pending"] = len(rs.pending())
    except Exception as e:  # pragma: no cover
        logger.debug("dashboard learning: %s", e)

    # memory
    try:
        from gleanchwah.memory import MemoryStore

        ms = MemoryStore.default()
        data["memory"] = getattr(ms, "stats", lambda: {})()
    except Exception as e:  # pragma: no cover
        logger.debug("dashboard memory: %s", e)

    # observability
    try:
        report = degradation_manager.health_report()
        data["observability"] = {
            "status": report["status"],
            "subsystems": report["subsystems"],
            "metrics": metrics.snapshot() if hasattr(metrics, "snapshot") else {},
        }
        data["status"] = report["status"]
    except Exception as e:  # pragma: no cover
        logger.debug("dashboard obs: %s", e)

    return data


# ── mounting helper ──────────────────────────────────────────────────────────

# Top-level (no prefix) UI convenience route for the Hub web page.
hub_ui_router = APIRouter()


@hub_ui_router.get("/hub")
def hub_web_ui():
    """Serve the Hub community ecosystem web UI."""
    from pathlib import Path

    from fastapi.responses import HTMLResponse

    ui_path = Path(__file__).resolve().parents[1] / "ui" / "hub.html"
    if not ui_path.exists():
        raise HTTPException(status_code=404, detail="Hub UI not found")
    return HTMLResponse(ui_path.read_text(encoding="utf-8"))


_ALL_ROUTERS = [
    registry_router,
    hub_router,
    mm_router,
    wf_router,
    obs_router,
    dash_router,
    hub_ui_router,
]


def include_extensions(app) -> None:
    """Mount all extended routers onto the FastAPI app."""
    for router in _ALL_ROUTERS:
        app.include_router(router)
