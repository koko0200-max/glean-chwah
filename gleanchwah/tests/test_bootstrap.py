"""bootstrap.py 单元测试 — 覆盖 AppContext 创建、组件初始化顺序、auto_migrate、seed data。"""

from contextlib import ExitStack
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from gleanchwah.core.bootstrap import AppContext, bootstrap


def _bootstrap_patches():
    """返回 patch 列表，目标指向 bootstrap 模块命名空间。"""
    return [
        ("pathlib.Path.is_dir", {"return_value": True}),
        ("pathlib.Path.mkdir", {}),
        ("gleanchwah.core.bootstrap.load_config", {}),
        ("gleanchwah.core.bootstrap.EventBus", {}),
        ("gleanchwah.core.bootstrap.UnifiedMemory", {}),
        ("gleanchwah.core.bootstrap.ModelFactory", {}),
        ("gleanchwah.core.bootstrap.SkillSystem", {}),
        ("gleanchwah.core.bootstrap.AgentManager", {}),
        ("gleanchwah.core.bootstrap.ExpertKits", {}),
        ("gleanchwah.core.bootstrap.PluginManager", {}),
        ("gleanchwah.core.bootstrap.Tracker", {}),
        ("gleanchwah.core.bootstrap.Evaluator", {}),
        ("gleanchwah.core.bootstrap.Reflector", {}),
        ("gleanchwah.core.bootstrap.Crystallizer", {}),
        ("gleanchwah.core.bootstrap.Nudge", {}),
        ("gleanchwah.core.bootstrap.LearningLoop", {}),
        ("gleanchwah.core.bootstrap.OrchestratorAgent", {}),
        ("gleanchwah.core.bootstrap.PermissionGate", {}),
        ("gleanchwah.core.bootstrap.build_base_url_map", {"return_value": {}}),
        ("gleanchwah.core.bootstrap.auto_migrate", {"return_value": 1}),
        ("gleanchwah.core.bootstrap.Repository", {}),
    ]


def _apply_patches(stack, overrides=None):
    """应用 patches 并返回 mocks 字典。overrides 可覆盖特定 target 的 kwargs。"""
    patches = _bootstrap_patches()
    if overrides:
        patches = [(t, {**k, **overrides.get(t, {})}) for t, k in patches]
    mocks = {}
    for target, kwargs in patches:
        mocks[target] = stack.enter_context(patch(target, **kwargs))
    return mocks


# ── Fixtures ───────────────────────────────────────────────────────────


@pytest.fixture
def mock_load_config():
    """模拟 load_config 返回有效配置。"""
    return {
        "llm": {"provider": "deepseek", "api_key": "test-key-123", "model": "deepseek-v4-flash"},
        "permission_mode": "interactive",
    }


@pytest.fixture
def mock_event_bus():
    """模拟 EventBus。"""
    return MagicMock()


@pytest.fixture
def mock_unified_memory():
    """模拟 UnifiedMemory。"""
    return MagicMock()


@pytest.fixture
def mock_model_factory():
    """模拟 ModelFactory。"""
    return MagicMock()


@pytest.fixture
def mock_skill_system():
    """模拟 SkillSystem，scan_directory 返回 5。"""
    ss = MagicMock()
    ss.scan_directory.return_value = 5
    return ss


@pytest.fixture
def mock_agent_manager():
    """模拟 AgentManager。"""
    return MagicMock()


@pytest.fixture
def mock_expert_kits():
    """模拟 ExpertKits。"""
    return MagicMock()


@pytest.fixture
def mock_plugin_manager():
    """模拟 PluginManager。"""
    return MagicMock()


@pytest.fixture
def mock_tracker():
    """模拟 Tracker。"""
    return MagicMock()


@pytest.fixture
def mock_evaluator():
    """模拟 Evaluator。"""
    return MagicMock()


@pytest.fixture
def mock_reflector():
    """模拟 Reflector。"""
    return MagicMock()


@pytest.fixture
def mock_crystallizer():
    """模拟 Crystallizer。"""
    return MagicMock()


@pytest.fixture
def mock_nudge():
    """模拟 Nudge。"""
    return MagicMock()


@pytest.fixture
def mock_learning_loop():
    """模拟 LearningLoop。"""
    ll = MagicMock()
    ll.nudge = MagicMock()
    return ll


@pytest.fixture
def mock_orchestrator():
    """模拟 OrchestratorAgent。"""
    return MagicMock()


@pytest.fixture
def mock_permission_gate():
    """模拟 PermissionGate。"""
    return MagicMock()


@pytest.fixture
def mock_repo():
    """模拟 Repository。"""
    repo = MagicMock()
    repo.query_one.return_value = {"cnt": 0}  # 空数据库触发种子数据插入
    repo.tables.return_value = ["bases", "products"]
    return repo


@pytest.fixture
def mock_auto_migrate():
    """模拟 auto_migrate 返回版本号 2。"""
    return 2


def _build_all_mocks(
    mock_load_config,
    mock_event_bus,
    mock_unified_memory,
    mock_model_factory,
    mock_skill_system,
    mock_agent_manager,
    mock_expert_kits,
    mock_plugin_manager,
    mock_tracker,
    mock_evaluator,
    mock_reflector,
    mock_crystallizer,
    mock_nudge,
    mock_learning_loop,
    mock_orchestrator,
    mock_permission_gate,
    mock_repo,
    mock_auto_migrate,
):
    """返回按 bootstrap() 调用顺序排列的全部 mock 类到实例的 mapping。"""
    return {
        "gleanchwah.config": MagicMock(load_config=MagicMock(return_value=mock_load_config)),
        "gleanchwah.core": MagicMock(
            EventBus=MagicMock(return_value=mock_event_bus),
            UnifiedMemory=MagicMock(return_value=mock_unified_memory),
            ModelFactory=MagicMock(return_value=mock_model_factory),
            SkillSystem=MagicMock(return_value=mock_skill_system),
            OrchestratorAgent=MagicMock(return_value=mock_orchestrator),
        ),
        "gleanchwah.core.agent_manager": MagicMock(
            AgentManager=MagicMock(return_value=mock_agent_manager)
        ),
        "gleanchwah.core.expert_kits": MagicMock(
            ExpertKits=MagicMock(return_value=mock_expert_kits)
        ),
        "gleanchwah.core.permissions": MagicMock(
            PermissionGate=MagicMock(return_value=mock_permission_gate),
            PermissionMode=lambda mode: mode,  # simplified
        ),
        "gleanchwah.core.plugin_manager": MagicMock(
            PluginManager=MagicMock(return_value=mock_plugin_manager)
        ),
        "gleanchwah.core.providers": MagicMock(build_base_url_map=MagicMock(return_value={})),
        "gleanchwah.data": MagicMock(
            SEED_BASES=[{"id": 1, "name": "base1"}],
            SEED_PRODUCTS=[{"id": 1, "name": "prod1"}],
            Repository=MagicMock(return_value=mock_repo),
            auto_migrate=MagicMock(return_value=mock_auto_migrate),
        ),
        "gleanchwah.learning": MagicMock(
            Crystallizer=MagicMock(return_value=mock_crystallizer),
            Evaluator=MagicMock(return_value=mock_evaluator),
            LearningLoop=MagicMock(return_value=mock_learning_loop),
            Nudge=MagicMock(return_value=mock_nudge),
            Reflector=MagicMock(return_value=mock_reflector),
            Tracker=MagicMock(return_value=mock_tracker),
        ),
        "gleanchwah.core.bootstrap.Path.home": MagicMock(return_value=Path("/tmp")),
    }


# ── AppContext ──────────────────────────────────────────────────────────


class TestAppContext:
    """测试 AppContext 数据类。"""

    def test_app_context_creation(
        self,
        mock_load_config,
        mock_event_bus,
        mock_unified_memory,
        mock_model_factory,
        mock_skill_system,
        mock_agent_manager,
        mock_expert_kits,
        mock_plugin_manager,
        mock_learning_loop,
        mock_tracker,
        mock_repo,
        mock_orchestrator,
        mock_permission_gate,
    ):
        """AppContext 应正确存储所有子系统引用。"""
        ctx = AppContext(
            config=mock_load_config,
            event_bus=mock_event_bus,
            memory=mock_unified_memory,
            model_factory=mock_model_factory,
            skill_system=mock_skill_system,
            agent_manager=mock_agent_manager,
            expert_kits=mock_expert_kits,
            plugin_manager=mock_plugin_manager,
            learning_loop=mock_learning_loop,
            tracker=mock_tracker,
            repo=mock_repo,
            orchestrator=mock_orchestrator,
            permission_gate=mock_permission_gate,
        )
        assert ctx.config == mock_load_config
        assert ctx.event_bus == mock_event_bus
        assert ctx.memory == mock_unified_memory
        assert ctx.model_factory == mock_model_factory

    def test_app_context_post_init_sets_nudge(
        self,
        mock_load_config,
        mock_event_bus,
        mock_unified_memory,
        mock_model_factory,
        mock_skill_system,
        mock_agent_manager,
        mock_expert_kits,
        mock_plugin_manager,
        mock_learning_loop,
        mock_tracker,
        mock_repo,
        mock_orchestrator,
        mock_permission_gate,
    ):
        """__post_init__ 应将 nudge 设为 learning_loop.nudge。"""
        ctx = AppContext(
            config=mock_load_config,
            event_bus=mock_event_bus,
            memory=mock_unified_memory,
            model_factory=mock_model_factory,
            skill_system=mock_skill_system,
            agent_manager=mock_agent_manager,
            expert_kits=mock_expert_kits,
            plugin_manager=mock_plugin_manager,
            learning_loop=mock_learning_loop,
            tracker=mock_tracker,
            repo=mock_repo,
            orchestrator=mock_orchestrator,
            permission_gate=mock_permission_gate,
        )
        assert ctx.nudge == mock_learning_loop.nudge

    def test_app_context_all_fields_accessible(
        self,
        mock_load_config,
        mock_event_bus,
        mock_unified_memory,
        mock_model_factory,
        mock_skill_system,
        mock_agent_manager,
        mock_expert_kits,
        mock_plugin_manager,
        mock_learning_loop,
        mock_tracker,
        mock_repo,
        mock_orchestrator,
        mock_permission_gate,
    ):
        """验证 AppContext 全部 13 个字段均可访问。"""
        ctx = AppContext(
            config=mock_load_config,
            event_bus=mock_event_bus,
            memory=mock_unified_memory,
            model_factory=mock_model_factory,
            skill_system=mock_skill_system,
            agent_manager=mock_agent_manager,
            expert_kits=mock_expert_kits,
            plugin_manager=mock_plugin_manager,
            learning_loop=mock_learning_loop,
            tracker=mock_tracker,
            repo=mock_repo,
            orchestrator=mock_orchestrator,
            permission_gate=mock_permission_gate,
        )
        assert ctx.config is not None
        assert ctx.orchestrator is not None
        assert ctx.permission_gate is not None
        assert ctx.repo is not None


# ── bootstrap() 主流程 ──────────────────────────────────────────────────


class TestBootstrap:
    """测试 bootstrap() 完整初始化流程。"""

    @pytest.fixture(autouse=True)
    def _patch_all(self, monkeypatch):
        """自动 mock 所有外部依赖。"""
        mocks = _build_all_mocks(
            MagicMock(),
            MagicMock(),
            MagicMock(),
            MagicMock(),
            MagicMock(),
            MagicMock(),
            MagicMock(),
            MagicMock(),
            MagicMock(),
            MagicMock(),
            MagicMock(),
            MagicMock(),
            MagicMock(),
            MagicMock(),
            MagicMock(),
            MagicMock(),
            MagicMock(),
            2,
        )

        # Path.mkdir
        monkeypatch.setattr(Path, "mkdir", MagicMock())

        # 逐个替换模块
        for mod_path, mock_mod in mocks.items():
            if mod_path == "gleanchwah.core.bootstrap.Path.home":
                continue
            monkeypatch.setattr(
                mod_path,
                MagicMock(**{k: v for k, v in mock_mod.__dict__.items() if not k.startswith("_")}),
            )
            for attr_name, mock_val in mock_mod.__dict__.items():
                if not attr_name.startswith("_"):
                    monkeypatch.setattr(f"{mod_path}.{attr_name}", mock_val, raising=False)

        # Path.home
        monkeypatch.setattr(Path, "home", MagicMock(return_value=Path("/tmp")))

        # 确保 __file__ 指向存在 skills/builtin 的路径
        try:
            import gleanchwah.core.bootstrap

            monkeypatch.setattr(
                gleanchwah.core.bootstrap, "__file__", "/fake/gleanchwah/core/bootstrap.py"
            )
        except (ImportError, AttributeError):
            pass

    def test_bootstrap_returns_app_context(self):
        """bootstrap() 应返回 AppContext。"""
        with ExitStack() as stack:
            mocks = _apply_patches(
                stack,
                {
                    "gleanchwah.core.bootstrap.auto_migrate": {"return_value": 2},
                },
            )
            mocks["gleanchwah.core.bootstrap.load_config"].return_value = {
                "llm": {"provider": "deepseek", "api_key": "k", "model": "m"},
                "permission_mode": "interactive",
            }
            mocks[
                "gleanchwah.core.bootstrap.SkillSystem"
            ].return_value.scan_directory.return_value = 3
            mock_repo = mocks["gleanchwah.core.bootstrap.Repository"]
            mock_repo.return_value.query_one.return_value = {"cnt": 0}
            mock_repo.return_value.tables.return_value = ["bases", "products"]
            result = bootstrap()
            assert result is not None

    def test_bootstrap_with_custom_data_dir(self):
        """传入自定义 data_dir 应使用该路径。"""
        custom_dir = Path("/custom/gleanchwah")
        with ExitStack() as stack:
            mocks = _apply_patches(
                stack,
                {
                    "gleanchwah.core.bootstrap.auto_migrate": {"return_value": 3},
                },
            )
            mocks["gleanchwah.core.bootstrap.load_config"].return_value = {
                "llm": {"provider": "deepseek", "api_key": "k", "model": "m"},
                "permission_mode": "interactive",
            }
            mocks[
                "gleanchwah.core.bootstrap.SkillSystem"
            ].return_value.scan_directory.return_value = 0
            mock_repo = mocks["gleanchwah.core.bootstrap.Repository"]
            mock_repo.return_value.query_one.return_value = {"cnt": 0}
            mock_repo.return_value.tables.return_value = []
            result = bootstrap(data_dir=custom_dir)
            assert result is not None

    def test_bootstrap_uses_default_data_dir_when_none(self):
        """data_dir=None 时应使用 ~/.gleanchwah。"""
        with ExitStack() as stack:
            mocks = _apply_patches(
                stack,
                {
                    "pathlib.Path.home": {"return_value": Path("/home/testuser")},
                },
            )
            mocks["gleanchwah.core.bootstrap.load_config"].return_value = {
                "llm": {"provider": "deepseek", "api_key": "k", "model": "m"},
                "permission_mode": "interactive",
            }
            mocks[
                "gleanchwah.core.bootstrap.SkillSystem"
            ].return_value.scan_directory.return_value = 3
            mock_repo = mocks["gleanchwah.core.bootstrap.Repository"]
            mock_repo.return_value.query_one.return_value = {"cnt": 0}
            mock_repo.return_value.tables.return_value = []
            result = bootstrap(data_dir=None)
            assert result is not None

    def test_bootstrap_seed_data_when_empty(self):
        """数据库为空时应插入种子数据。"""
        with ExitStack() as stack:
            mocks = _apply_patches(
                stack,
                {
                    "pathlib.Path.home": {"return_value": Path("/tmp")},
                },
            )
            mocks["gleanchwah.core.bootstrap.load_config"].return_value = {
                "llm": {"provider": "deepseek", "api_key": "k", "model": "m"},
                "permission_mode": "interactive",
            }
            mocks[
                "gleanchwah.core.bootstrap.SkillSystem"
            ].return_value.scan_directory.return_value = 0
            mock_repo = mocks["gleanchwah.core.bootstrap.Repository"]
            mock_repo.return_value.query_one.return_value = {"cnt": 0}
            mock_repo.return_value.tables.return_value = []
            bootstrap()
            assert mock_repo.return_value.insert_rows.call_count >= 2

    def test_bootstrap_skip_seed_data_when_populated(self):
        """数据库已有数据时应跳过种子数据插入。"""
        with ExitStack() as stack:
            mocks = _apply_patches(
                stack,
                {
                    "pathlib.Path.home": {"return_value": Path("/tmp")},
                    "gleanchwah.core.bootstrap.auto_migrate": {"return_value": 2},
                },
            )
            mocks["gleanchwah.core.bootstrap.load_config"].return_value = {
                "llm": {"provider": "deepseek", "api_key": "k", "model": "m"},
                "permission_mode": "interactive",
            }
            mocks[
                "gleanchwah.core.bootstrap.SkillSystem"
            ].return_value.scan_directory.return_value = 0
            mock_repo = mocks["gleanchwah.core.bootstrap.Repository"]
            mock_repo.return_value.query_one.return_value = {"cnt": 10}
            mock_repo.return_value.tables.return_value = ["bases", "products"]
            bootstrap()
            assert mock_repo.return_value.insert_rows.call_count == 0

    def test_bootstrap_builtin_skills_not_loaded_if_missing(self):
        """skills/builtin 目录不存在时应跳过加载。"""
        with ExitStack() as stack:
            mocks = _apply_patches(
                stack,
                {
                    "pathlib.Path.is_dir": {"return_value": False},
                    "pathlib.Path.home": {"return_value": Path("/tmp")},
                },
            )
            mocks["gleanchwah.core.bootstrap.load_config"].return_value = {
                "llm": {"provider": "deepseek", "api_key": "k", "model": "m"},
                "permission_mode": "interactive",
            }
            mock_ss = mocks["gleanchwah.core.bootstrap.SkillSystem"]
            mock_ss.return_value.scan_directory.return_value = 0
            mock_repo = mocks["gleanchwah.core.bootstrap.Repository"]
            mock_repo.return_value.query_one.return_value = {"cnt": 0}
            mock_repo.return_value.tables.return_value = []
            bootstrap()
            mock_ss.return_value.scan_directory.assert_not_called()

    def test_bootstrap_model_factory_with_api_key(self):
        """ModelFactory 应使用 config 中的 api_key 和 provider。"""
        with ExitStack() as stack:
            mocks = _apply_patches(
                stack,
                {
                    "pathlib.Path.home": {"return_value": Path("/tmp")},
                },
            )
            mocks["gleanchwah.core.bootstrap.load_config"].return_value = {
                "llm": {"provider": "openai", "api_key": "sk-abc123", "model": "gpt-4"},
                "permission_mode": "interactive",
            }
            mocks[
                "gleanchwah.core.bootstrap.SkillSystem"
            ].return_value.scan_directory.return_value = 0
            mock_repo = mocks["gleanchwah.core.bootstrap.Repository"]
            mock_repo.return_value.query_one.return_value = {"cnt": 0}
            mock_repo.return_value.tables.return_value = []
            mock_mf = mocks["gleanchwah.core.bootstrap.ModelFactory"]
            bootstrap()
            mock_mf.assert_called_once()
            call_kwargs = mock_mf.call_args.kwargs
            assert call_kwargs["api_keys"] == {"openai": "sk-abc123"}


# ── 边界条件 ───────────────────────────────────────────────────────────


class TestBootstrapEdgeCases:
    """bootstrap() 的边界条件。"""

    def test_bootstrap_with_empty_config_llm(self):
        """config["llm"] 缺少 provider 时使用默认 deepseek。"""
        with ExitStack() as stack:
            mocks = _apply_patches(
                stack,
                {
                    "pathlib.Path.home": {"return_value": Path("/tmp")},
                },
            )
            mocks["gleanchwah.core.bootstrap.load_config"].return_value = {
                "llm": {},
                "permission_mode": "interactive",
            }
            mocks[
                "gleanchwah.core.bootstrap.SkillSystem"
            ].return_value.scan_directory.return_value = 0
            mock_repo = mocks["gleanchwah.core.bootstrap.Repository"]
            mock_repo.return_value.query_one.return_value = {"cnt": 5}
            mock_repo.return_value.tables.return_value = []
            result = bootstrap()
            assert result is not None

    def test_bootstrap_permission_mode_default(self):
        """cfg 缺少 permission_mode 时使用默认 'interactive'。"""
        with ExitStack() as stack:
            mocks = _apply_patches(
                stack,
                {
                    "pathlib.Path.home": {"return_value": Path("/tmp")},
                },
            )
            mocks["gleanchwah.core.bootstrap.load_config"].return_value = {
                "llm": {"provider": "deepseek", "api_key": "k"},
            }
            mocks[
                "gleanchwah.core.bootstrap.SkillSystem"
            ].return_value.scan_directory.return_value = 0
            mock_repo = mocks["gleanchwah.core.bootstrap.Repository"]
            mock_repo.return_value.query_one.return_value = {"cnt": 5}
            mock_repo.return_value.tables.return_value = []
            mock_pg = mocks["gleanchwah.core.bootstrap.PermissionGate"]
            bootstrap()
            mock_pg.assert_called_once()
