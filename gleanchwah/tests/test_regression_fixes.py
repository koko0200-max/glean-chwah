"""Regression tests for the 2026-07-28 deep-maintenance pass.

Each test pins one previously-broken behavior so it cannot silently regress.
The incident IDs refer to the maintenance report:

- P0  core/agent.py SyntaxError (package unimportable)
- P0  enterprise/sso.py fallback HMAC state secret regenerated per call
- P1  engine/sql_gen.py async ModelFactory.chat never awaited (LLM path dead)
- P1  plugin/installer.py awaited synchronous PluginManager methods
- P1  plugin/mcp_manager.py unsupported env kwarg / shutdown() missing
- P1  core/agent_manager.py update() degraded to full replace, dropped fields
- P1  rag/kb_manager.py RetrievalResult(total=0) invalid kwarg
- P2  skills/builtin/network_diag.py POSIX-only `ping -c` on Windows
- P2  learning/evaluator.py heuristic rule order masked recovery signal
- P2  i18n `_()` first parameter named `key` collided with key= kwarg
"""

from __future__ import annotations

import asyncio
import os
import sys
import types
from pathlib import Path
from typing import Any, List  # noqa: UP035
from unittest.mock import MagicMock, patch

import pytest

from gleanchwah.core.plugin_manager import PluginManager

# ── P0: SSO fallback state secret ─────────────────────────────────────────


class TestSSOStateSecret:
    """The fallback HMAC secret must be stable within the process, otherwise
    _gen_state signatures never survive _consume_state verification."""

    def test_fallback_secret_is_memoized(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from gleanchwah.enterprise import sso

        monkeypatch.delenv("GLEANCHWAH_SSO_STATE_SECRET", raising=False)
        monkeypatch.setattr(sso, "_FALLBACK_STATE_SECRET", None)
        first = sso._get_state_secret()
        second = sso._get_state_secret()
        assert first == second
        assert len(first) == 64  # secrets.token_hex(32)

    def test_state_roundtrip_succeeds_without_env_secret(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from gleanchwah.enterprise import sso

        monkeypatch.delenv("GLEANCHWAH_SSO_STATE_SECRET", raising=False)
        monkeypatch.setattr(sso, "_FALLBACK_STATE_SECRET", None)
        sso._state_store.clear()

        state = sso._gen_state("oidc")
        provider = sso._consume_state(state)
        assert provider == "oidc"

    def test_state_single_use(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from gleanchwah.enterprise import sso

        monkeypatch.delenv("GLEANCHWAH_SSO_STATE_SECRET", raising=False)
        sso._state_store.clear()
        state = sso._gen_state("saml")
        assert sso._consume_state(state) == "saml"
        assert sso._consume_state(state) is None  # consumed


# ── P1: sql_gen async bridge ──────────────────────────────────────────────


class TestSQLGenAsyncBridge:
    """ModelFactory.chat is async; generate() must bridge it instead of
    passing a coroutine object to _extract_sql (which always raised)."""

    def test_run_coroutine_executes_coroutine(self) -> None:
        from gleanchwah.engine.sql_gen import _run_coroutine

        async def answer() -> int:
            return 42

        assert _run_coroutine(answer()) == 42

    def test_run_coroutine_inside_running_loop(self) -> None:
        from gleanchwah.engine.sql_gen import _run_coroutine

        async def answer() -> str:
            return "ok"

        async def main() -> str:
            return _run_coroutine(answer())  # called while a loop IS running

        assert asyncio.run(main()) == "ok"

    def test_generate_with_mocked_async_factory(self) -> None:
        from gleanchwah.engine.sql_gen import SQLGenerator

        factory = MagicMock()

        async def fake_chat(**kwargs: Any) -> str:
            return "```sql\nSELECT id, name FROM users LIMIT 100\n```"

        factory.chat = fake_chat
        gen = SQLGenerator(model_factory=factory)
        result = gen.generate("list all users", table="users")
        assert result.error is None
        assert result.validated is True
        assert "SELECT" in result.sql
        assert "users" in result.sql
        assert "```" not in result.sql  # markdown fences stripped

    def test_template_path_unaffected(self) -> None:
        from gleanchwah.engine.sql_gen import SQLGenerator

        gen = SQLGenerator()  # no factory → template path
        result = gen.generate("show all rows", table="data")
        assert result.sql  # template generator still produces output


# ── P1: installer sync-API correctness ────────────────────────────────────


def _make_plugin(name: str, version: str = "1.0.0", state: str = "activated") -> Any:
    from gleanchwah.core.plugin import Plugin, PluginManifest

    return Plugin(
        manifest=PluginManifest(name=name, version=version),
        install_path=f"/tmp/plugins/{name}",
        state=state,
    )


class _FakeManager(PluginManager):
    """Synchronous stand-in mirroring PluginManager's real signatures."""

    def __init__(self, plugin: Any) -> None:
        # Avoid touching real plugin directories.
        self._builtin_dir = Path()
        self._user_dir = Path()
        self._plugins: dict[str, Any] = {}
        self._plugin = plugin
        self.calls: list[str] = []

    def get(self, name: str) -> Any:
        self.calls.append(f"get:{name}")
        return self._plugin if name == self._plugin.manifest.name else None

    def list(self, state_filter: str | None = None) -> List[Any]:  # noqa: UP006
        self.calls.append("list")
        return [self._plugin]

    def deactivate(self, name: str) -> bool:
        self.calls.append(f"deactivate:{name}")
        self._plugin.state = "deactivated"
        return True

    def activate(self, name: str) -> bool:
        self.calls.append(f"activate:{name}")
        self._plugin.state = "activated"
        return True

    def discover_all(self) -> int:
        self.calls.append("discover_all")
        return 1


class TestInstallerSyncAPI:
    def test_list_installed_returns_dicts(self, tmp_path: Any) -> None:
        from gleanchwah.plugin.installer import PluginInstaller

        plugin = _make_plugin("demo", version="2.1.0", state="activated")
        inst = PluginInstaller(manager=_FakeManager(plugin), plugin_dir=str(tmp_path))
        rows = inst.list_installed()
        assert rows == [
            {
                "name": "demo",
                "version": "2.1.0",
                "state": "activated",
                "install_path": "/tmp/plugins/demo",
            }
        ]

    @pytest.mark.asyncio
    async def test_update_uses_sync_manager_calls(self, tmp_path: Any) -> None:
        """Regression: update() previously `await`ed sync manager methods
        (await on bool → TypeError) and called the non-existent discover()."""
        from gleanchwah.plugin.installer import PluginInstaller

        plugin = _make_plugin("demo")
        manager = _FakeManager(plugin)
        inst = PluginInstaller(manager=manager, plugin_dir=str(tmp_path))
        result = await inst.update("demo")
        assert result["name"] == "demo"
        assert result["version"] == "1.0.0"
        assert "deactivate:demo" in manager.calls
        assert "discover_all" in manager.calls  # NOT the old broken discover()
        assert "activate:demo" in manager.calls

    @pytest.mark.asyncio
    async def test_update_unknown_plugin_raises_key_error(self, tmp_path: Any) -> None:
        from gleanchwah.plugin.installer import PluginInstaller

        plugin = _make_plugin("demo")
        inst = PluginInstaller(manager=_FakeManager(plugin), plugin_dir=str(tmp_path))
        with pytest.raises(KeyError):
            await inst.update("nonexistent")


# ── P1: kb_manager degraded path ──────────────────────────────────────────


class TestKBManagerDegraded:
    def test_search_failure_returns_empty_result_not_type_error(self) -> None:
        """Regression: degraded path built RetrievalResult(total=0) — the
        dataclass has no `total` field, so the fallback itself crashed."""
        from gleanchwah.rag.kb_manager import KBManager
        from gleanchwah.rag.types import KBConfig

        # Bypass the heavy __init__ (embedder/vector store); we only need
        # the degraded branch of search().
        mgr = KBManager.__new__(KBManager)
        mgr.config = KBConfig()
        mgr.vs = MagicMock()
        mgr.embedder = MagicMock()
        mgr._guard = MagicMock()
        mgr._guard.call_sync.return_value = (None, False)  # retrieval failed

        with patch("gleanchwah.rag.retriever.Retriever", MagicMock()):
            result = mgr.search("anything")
        assert result.chunks == []
        assert result.query == "anything"


# ── P2: network_diag platform flags ───────────────────────────────────────


class TestNetworkDiag:
    @pytest.mark.asyncio
    async def test_ping_uses_dash_n_on_windows(self) -> None:
        from gleanchwah.skills.builtin import network_diag

        completed = types.SimpleNamespace(stdout="Reply from host", stderr="")
        with (
            patch.object(os, "name", "nt"),
            patch("subprocess.run", return_value=completed) as run_mock,
        ):
            out = await network_diag.execute({"action": "ping", "target": "1.1.1.1"}, {})
        args = run_mock.call_args[0][0]
        assert "-n" in args  # Windows flag, previously hardcoded POSIX -c
        assert "-c" not in args
        assert "Reply from host" in out

    @pytest.mark.asyncio
    async def test_ping_uses_dash_c_on_posix(self) -> None:
        from gleanchwah.skills.builtin import network_diag

        completed = types.SimpleNamespace(stdout="4 packets transmitted", stderr="")
        with (
            patch.object(os, "name", "posix"),
            patch("subprocess.run", return_value=completed) as run_mock,
        ):
            await network_diag.execute({"action": "ping", "target": "1.1.1.1"}, {})
        args = run_mock.call_args[0][0]
        assert "-c" in args

    @pytest.mark.asyncio
    async def test_dns_branch_lists_addresses(self) -> None:
        """Regression: dns branch reused the CompletedProcess variable name
        for the getaddrinfo list (worked at runtime, but masked the type)."""
        from gleanchwah.skills.builtin import network_diag

        fake_info = [(2, 1, 6, "", ("93.184.216.34", 80))]
        with patch("socket.getaddrinfo", return_value=fake_info):
            out = await network_diag.execute({"action": "dns", "target": "example.com"}, {})
        assert "93.184.216.34" in out
        assert "example.com" in out


# ── P2: evaluator heuristic ordering ──────────────────────────────────────


def _trace(tool_specs: list[tuple[str, str | None]], success: bool) -> Any:
    from gleanchwah.types import ExecutionTrace, ToolCall

    calls = [
        ToolCall(id=f"c{i}", name=name, arguments={}, error=err)
        for i, (name, err) in enumerate(tool_specs)
    ]
    return ExecutionTrace(query="q", plan=[], tool_calls=calls, success=success)


class TestEvaluatorHeuristics:
    def test_error_recovery_not_masked_by_multi_tool_rule(self) -> None:
        """Previously the generic ≥2-tools rule ran first and returned 0.55,
        hiding the more informative recovery signal (0.6)."""
        from gleanchwah.learning.evaluator import Evaluator
        from gleanchwah.types import LearningSignalKind

        trace = _trace([("search", "timeout"), ("search", None)], success=True)
        signal = Evaluator()._evaluate_heuristic(trace)
        assert signal.kind == LearningSignalKind.new_skill
        assert signal.confidence == pytest.approx(0.6)
        assert "recovered" in signal.reason.lower()

    def test_same_tool_retry_is_repetition_not_chain(self) -> None:
        """Two calls of the SAME tool must not count as a multi-step chain."""
        from gleanchwah.learning.evaluator import Evaluator
        from gleanchwah.types import LearningSignalKind

        trace = _trace([("calc", None), ("calc", None)], success=True)
        signal = Evaluator()._evaluate_heuristic(trace)
        assert signal.kind == LearningSignalKind.skill_refine
        assert signal.confidence == pytest.approx(0.7)

    def test_distinct_tools_chain(self) -> None:
        from gleanchwah.learning.evaluator import Evaluator
        from gleanchwah.types import LearningSignalKind

        trace = _trace([("search", None), ("write", None)], success=True)
        signal = Evaluator()._evaluate_heuristic(trace)
        assert signal.kind == LearningSignalKind.new_skill
        assert signal.confidence == pytest.approx(0.55)


# ── P2: i18n kwarg collision ──────────────────────────────────────────────


class TestI18nKwarg:
    def test_key_kwarg_no_longer_collides(self) -> None:
        """`_("cli.config_set", key="name")` previously raised TypeError
        because _()'s first parameter was itself named `key`."""
        from gleanchwah.i18n import _

        try:
            result = _("cli.definitely_missing_key_xyz", key="config_name")
        except TypeError as exc:  # the regression: kwarg collision
            pytest.fail(f"_(..., key=...) raised TypeError again: {exc}")
        # Missing keys return the msg_key verbatim (safe fallback).
        assert result == "cli.definitely_missing_key_xyz"


# ── P1: agent_manager update semantics ────────────────────────────────────


class TestAgentManagerUpdate:
    def test_partial_update_preserves_role_and_capabilities(self, tmp_path: Any) -> None:
        """Regression: the _UNSET sentinel compared with `is` made every
        update a full replace, and manual merging silently dropped
        role/capabilities/skills/tool_choice/max_tokens."""
        from gleanchwah.core.agent_manager import AgentManager
        from gleanchwah.types import AgentConfig

        mgr = AgentManager(db_path=str(tmp_path / "agents.db"))
        mgr.create(
            AgentConfig(
                id="a1",
                name="Coder",
                role="coder",
                capabilities=["python", "sql"],
                skills=["code_gen"],
            )
        )

        # Partial update: only system_prompt differs from the defaults.
        updated = mgr.update("a1", AgentConfig(id="a1", system_prompt="You are a coder."))
        assert updated is not None
        assert updated.system_prompt == "You are a coder."
        assert updated.role == "coder"
        assert updated.capabilities == ["python", "sql"]
        assert updated.skills == ["code_gen"]
        mgr.close()

    def test_update_role_explicitly(self, tmp_path: Any) -> None:
        from gleanchwah.core.agent_manager import AgentManager
        from gleanchwah.types import AgentConfig

        mgr = AgentManager(db_path=str(tmp_path / "agents.db"))
        mgr.create(AgentConfig(id="a2", name="Analyst", role="analyst"))
        updated = mgr.update("a2", AgentConfig(id="a2", role="reviewer"))
        assert updated is not None
        assert updated.role == "reviewer"
        mgr.close()


# ── P0: package importability (the original SyntaxError) ──────────────────


def test_package_importable() -> None:
    """Guard against the duplicate-parameter SyntaxError that made the whole
    package unimportable while commits claimed 'tests green'."""
    import importlib

    for mod in (
        "gleanchwah.core.agent",
        "gleanchwah.enterprise.sso",
        "gleanchwah.engine.sql_gen",
        "gleanchwah.plugin.installer",
        "gleanchwah.plugin.mcp_manager",
    ):
        assert importlib.import_module(mod) is not None


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-only teardown check")
def test_skill_market_db_closes_on_windows(tmp_path: Any) -> None:
    """SkillMarketDB must release its SQLite file handle so tmp_path cleanup
    does not fail with WinError 32."""
    from gleanchwah.desktop.server.skill_market_api import SkillMarketDB

    db_file = tmp_path / "market.db"
    with SkillMarketDB(str(db_file)) as db:
        # __init__ creates the schema (and thus the file); a read keeps it trivial.
        assert db.list() == []
    # On exit the connection is closed; unlink must succeed on Windows.
    db_file.unlink()
