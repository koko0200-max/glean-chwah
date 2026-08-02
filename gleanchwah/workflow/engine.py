"""Workflow execution engine — DAG runner with retries + persistence."""

from __future__ import annotations

import ast
import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from gleanchwah.workflow.parser import WorkflowDef, WorkflowNode

logger = logging.getLogger(__name__)

_VAR_RE = re.compile(r"\{\{\s*([\w.]+)\s*\}\}")
_SINGLE_RE = re.compile(r"\{([a-zA-Z_]\w*)\}")


def _load_skill_module(name: str):
    """Load a skill module from builtin or custom skill directories.

    Returns a module with ``execute(args, context)`` (may be sync or async).
    """
    import importlib

    for pkg in ("gleanchwah.skills.builtin", "gleanchwah.skills.custom"):
        try:
            return importlib.import_module(f"{pkg}.{name}")
        except (ModuleNotFoundError, ImportError):
            continue
    # installed skill package
    try:
        return importlib.import_module(f"gleanchwah.skills.{name}")
    except (ModuleNotFoundError, ImportError):
        return None


class NodeStatus:
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class RunRecord:
    run_id: str
    workflow: str
    started_at: str
    finished_at: str = ""
    status: str = NodeStatus.RUNNING
    node_status: dict[str, str] = field(default_factory=dict)
    outputs: dict[str, Any] = field(default_factory=dict)
    error: str = ""


@dataclass
class WorkflowResult:
    run_id: str
    workflow: str
    success: bool
    duration_s: float
    node_status: dict[str, str]
    outputs: dict[str, Any]
    error: str = ""

    def to_prompt(self) -> str:
        lines = [f"工作流 {self.workflow}: {'成功' if self.success else '失败'}"]
        for name, st in self.node_status.items():
            lines.append(f"  - {name}: {st}")
        return "\n".join(lines)


def _topo_sort(nodes: list[WorkflowNode]) -> list[str]:
    """Return node names in dependency order (raises on cycle)."""
    order: list[str] = []
    visited: dict[str, int] = {}  # -1=visiting, 1=done
    by_name = {n.name: n for n in nodes}

    def visit(name: str):
        state = visited.get(name, 0)
        if state == 1:
            return
        if state == -1:
            raise ValueError(f"cycle detected at node '{name}'")
        visited[name] = -1
        for dep in by_name[name].depends_on:
            visit(dep)
        visited[name] = 1
        order.append(name)

    for n in nodes:
        visit(n.name)
    return order


def _render(template: str, ctx: dict[str, Any]) -> str:
    """Render {{ node.output }} (or {node}) references from the shared context."""

    def repl(m: re.Match) -> str:
        key = m.group(1)
        if "." in key:
            head, _, tail = key.partition(".")
            val = ctx.get(head, {})
            return str(val.get(tail, "")) if isinstance(val, dict) else ""
        return str(ctx.get(key, ""))

    rendered = _VAR_RE.sub(repl, template)
    # also support single-brace tokens used by canonical workflow params
    return _SINGLE_RE.sub(repl, rendered)


class WorkflowEngine:
    """Execute a :class:`WorkflowDef` with retries and persistence."""

    def __init__(self, store_dir: str | Path | None = None) -> None:
        self._store = Path(store_dir or (Path.home() / ".gleanchwah" / "workflow_runs"))
        self._store.mkdir(parents=True, exist_ok=True)

    # ── public API ──────────────────────────────────────────────────────────

    async def run(self, wf: WorkflowDef, context: dict[str, Any] | None = None) -> WorkflowResult:
        started = datetime.now(UTC)
        run_id = started.strftime("%Y%m%dT%H%M%S%f")
        ctx: dict[str, Any] = dict(context or {})
        node_status: dict[str, str] = {n.name: NodeStatus.PENDING for n in wf.nodes}
        outputs: dict[str, Any] = {}

        record = RunRecord(
            run_id=run_id,
            workflow=wf.name,
            started_at=started.isoformat(),
            node_status=node_status,
            outputs=outputs,
        )

        errors = wf.validate()
        if errors:
            record.status = NodeStatus.FAILED
            record.error = "; ".join(errors)
            record.finished_at = datetime.now(UTC).isoformat()
            self._save(record)
            return self._finalize(record, ctx, 0.0, False)

        order = _topo_sort(wf.nodes)
        by_name = {n.name: n for n in wf.nodes}
        success = True
        try:
            for name in order:
                node = by_name[name]
                node_status[name] = NodeStatus.RUNNING
                self._save(record)
                ok, out = await self._run_node(node, ctx)
                outputs[name] = out
                ctx[name] = {"output": out}
                if ok:
                    node_status[name] = NodeStatus.SUCCESS
                else:
                    node_status[name] = NodeStatus.FAILED
                    success = False
                    # stop on first failure (DAG safety)
                    break
        except Exception as e:  # pragma: no cover
            success = False
            record.error = str(e)
            logger.exception("workflow %s crashed", wf.name)

        record.status = NodeStatus.SUCCESS if success else NodeStatus.FAILED
        record.finished_at = datetime.now(UTC).isoformat()
        self._save(record)
        duration = (datetime.now(UTC) - started).total_seconds()
        return self._finalize(record, ctx, duration, success)

    # ── node execution ──────────────────────────────────────────────────────

    async def _run_node(self, node: WorkflowNode, ctx: dict[str, Any]) -> tuple[bool, Any]:
        last_err = ""
        for attempt in range(node.max_retries + 1):
            try:
                if node.type == "skill":
                    out = await self._run_skill(node, ctx)
                elif node.type == "prompt":
                    out = await self._run_prompt(node, ctx)
                elif node.type == "agent":
                    out = await self._run_agent(node, ctx)
                elif node.type == "transform":
                    out = self._run_transform(node, ctx)
                elif node.type == "log":
                    out = _render(node.prompt or node.skill or "", ctx)
                    logger.info("[workflow log] %s", out)
                else:
                    out = f"unknown node type: {node.type}"
                return True, out
            except Exception as e:
                last_err = str(e)
                logger.warning("node %s attempt %d failed: %s", node.name, attempt + 1, e)
                await asyncio.sleep(min(0.5 * (attempt + 1), 2.0))
        return False, last_err

    async def _run_agent(self, node: WorkflowNode, ctx: dict[str, Any]) -> str:
        prompt = _render(node.prompt, ctx)
        if node.agent:
            prompt = f"[Agent: {node.agent}]\n{prompt}"
        return await self._run_prompt(node, ctx, prompt=prompt)

    async def _run_skill(self, node: WorkflowNode, ctx: dict[str, Any]) -> str:
        args = {k: _render(str(v), ctx) if isinstance(v, str) else v for k, v in node.args.items()}
        module = _load_skill_module(node.skill)
        if module is None:
            raise RuntimeError(f"skill '{node.skill}' not found")
        result = await module.execute(args, {"logger": logger})
        return result if isinstance(result, str) else str(result)

    async def _run_prompt(
        self, node: WorkflowNode, ctx: dict[str, Any], prompt: str | None = None
    ) -> str:
        prompt = _render(prompt if prompt is not None else node.prompt, ctx)
        # Use a best-effort LLM call; fall back to echo if unavailable.
        try:
            from gleanchwah.core.llm import chat

            resp = await chat(prompt)
            return resp if isinstance(resp, str) else str(resp)
        except Exception as e:
            logger.debug("workflow prompt node falling back to echo: %s", e)
            return f"[prompt] {prompt}"

    # Transform expressions are evaluated in a restricted namespace. We only
    # whitelist pure data-access / arithmetic nodes and forbid any call to
    # arbitrary callables that may have leaked into ``ctx`` (e.g. object
    # methods), preventing SSRF / code-exec via crafted workflow definitions.
    _ALLOWED_TRANSFORM_BUILTINS = {
        "len": len,
        "str": str,
        "int": int,
        "float": float,
        "bool": bool,
        "abs": abs,
        "min": min,
        "max": max,
        "round": round,
    }

    def _validate_transform_ast(self, tree: ast.AST) -> None:
        allowed = (
            ast.Expression,
            ast.BinOp,
            ast.UnaryOp,
            ast.BoolOp,
            ast.Compare,
            ast.Name,
            ast.Attribute,
            ast.Subscript,
            ast.Constant,
            ast.Load,
            ast.List,
            ast.Dict,
            ast.Tuple,
            ast.Add,
            ast.Sub,
            ast.Mult,
            ast.Div,
            ast.FloorDiv,
            ast.Mod,
            ast.Pow,
            ast.USub,
            ast.UAdd,
            ast.Not,
            ast.And,
            ast.Or,
            ast.Eq,
            ast.NotEq,
            ast.Lt,
            ast.LtE,
            ast.Gt,
            ast.GtE,
            ast.In,
            ast.NotIn,
        )
        for n in ast.walk(tree):
            if not isinstance(n, allowed):
                if isinstance(n, ast.Call):
                    # only allow calls to whitelisted builtins, not ctx methods
                    if not (
                        isinstance(n.func, ast.Name)
                        and n.func.id in self._ALLOWED_TRANSFORM_BUILTINS
                    ):
                        raise ValueError(
                            f"Unsafe transform expression: call to {getattr(n.func, 'id', n.func)!r} not allowed"
                        )
                else:
                    raise ValueError(f"Unsafe transform expression: {type(n).__name__} not allowed")

    def _run_transform(self, node: WorkflowNode, ctx: dict[str, Any]) -> Any:
        # Restricted eval of a tiny expression over ctx.
        #  - builtins stripped; only a small pure-function allowlist is exposed
        #  - ctx methods/callables cannot be invoked (validated via AST)
        tree = ast.parse(node.expr, mode="eval")
        self._validate_transform_ast(tree)
        env = {"ctx": ctx, **ctx}
        # compile the validated AST, then eval with stripped builtins
        code = compile(tree, "<transform>", "eval")
        return eval(code, {"__builtins__": {}}, {**env, **self._ALLOWED_TRANSFORM_BUILTINS})  # nosec B307 (AST-validated: only safe nodes + whitelisted builtins, no ctx callables)

    # ── persistence ─────────────────────────────────────────────────────────

    def _save(self, record: RunRecord) -> None:
        path = self._store / f"{record.run_id}.json"
        path.write_text(
            json.dumps(record.__dict__, ensure_ascii=False, default=str), encoding="utf-8"
        )

    def _finalize(
        self, record: RunRecord, ctx: dict[str, Any], dur: float, success: bool
    ) -> WorkflowResult:
        return WorkflowResult(
            run_id=record.run_id,
            workflow=record.workflow,
            success=success,
            duration_s=round(dur, 3),
            node_status=record.node_status,
            outputs=record.outputs,
            error=record.error,
        )

    def list_runs(self, workflow: str | None = None) -> list[RunRecord]:
        runs: list[RunRecord] = []
        for p in sorted(self._store.glob("*.json"), reverse=True):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                rec = RunRecord(**data)
                if workflow is None or rec.workflow == workflow:
                    runs.append(rec)
            except Exception as _exc:  # pragma: no cover
                continue
        return runs


async def run_workflow(
    path: str | Path,
    context: dict[str, Any] | None = None,
    store_dir: str | Path | None = None,
) -> WorkflowResult:
    """Load a workflow file and run it."""
    from gleanchwah.workflow.parser import load_workflow

    wf = load_workflow(path)
    return await WorkflowEngine(store_dir).run(wf, context)
