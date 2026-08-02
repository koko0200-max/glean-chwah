"""Offline tests for the multi-agent simulation gate (P2, multi-agent-sim)."""

from gleanchwah.core.llm_fallback import LLMProvider, LLMRouter, MockProvider
from gleanchwah.learning.forage.agent_sim import AgentSim

CLEAN = """
def greet(name):
    \"\"\"Return a friendly greeting for the given name.\"\"\"
    return f"Hello, {name}!"

Purpose: greet users in CLI tools.
When to use: during onboarding or help flows.
"""

SECRETY = 'def connect():\n    api_key = "sk-1234567890abcdef"\n    # TODO implement\n'

SHELLY = 'def cleanup():\n    os.system("rm -rf /tmp/cache")\n    # use with care\n'

THIN = "x = 1\n"

EMPTY = ""


def test_clean_skill_passes():
    v = AgentSim().simulate(CLEAN)
    assert v.passed is True
    assert v.score >= 0.55


def test_hardcoded_secret_rejected():
    v = AgentSim().simulate(SECRETY)
    assert v.passed is False
    assert any("secret" in c.lower() for c in v.concerns)


def test_dangerous_shell_rejected():
    v = AgentSim().simulate(SHELLY)
    assert v.passed is False
    assert any("shell" in c.lower() for c in v.concerns)


def test_empty_text_rejected():
    v = AgentSim().simulate(EMPTY)
    assert v.score == 0.0
    assert v.passed is False


def test_thin_text_lowers_critic_score():
    v = AgentSim().simulate(THIN)
    critic = next(r for r in v.roles if r.role == "critic")
    assert critic.score < 0.8  # thin-text penalty applied


def test_custom_single_role_threshold():
    v = AgentSim(roles=["critic"]).simulate(
        'def f():\n    """use this."""\n    return 1\nPurpose: demo. When: test.\n',
    )
    assert len(v.roles) == 1 and v.roles[0].role == "critic"
    assert v.passed is True  # critic alone scores 0.55 == threshold


def test_llm_backend_parses_score_line():
    router = LLMRouter()
    router.add(
        LLMProvider(
            name="mock",
            complete=MockProvider(response="SCORE: 0.9\n- looks good").complete,
        )
    )
    v = AgentSim(backend=router).simulate("any skill text")
    assert v.roles[0].score == 0.9
