"""Regression tests for secret resolution (§5.7)."""

from gleanchwah.security.secrets import SecretResolution, SecretVault, redact, resolve_secret


def test_redact_masks_all_but_tail():
    masked = redact("sk-1234567890")
    assert masked.endswith("7890")
    assert masked.startswith("*")
    assert len(masked) == len("sk-1234567890")
    assert redact("") == "<empty>"
    assert redact("ab") == "**"


def test_resolve_prefers_env_over_plaintext(monkeypatch):
    monkeypatch.setenv("MY_KEY", "from_env")
    res = resolve_secret("llm", env_var="MY_KEY", plaintext="from_config")
    assert res.value == "from_env"
    assert res.source == "env"
    assert res.used_plaintext is False


def test_resolve_falls_back_to_plaintext_and_flags(monkeypatch):
    monkeypatch.delenv("MY_KEY", raising=False)
    res = resolve_secret("llm", env_var="MY_KEY", plaintext="from_config")
    assert res.value == "from_config"
    assert res.source == "plaintext"
    assert res.used_plaintext is True


def test_resolve_vault_beats_plaintext(monkeypatch):
    monkeypatch.delenv("MY_KEY", raising=False)
    res = resolve_secret("llm", env_var="MY_KEY", vault_value="from_vault", plaintext="from_config")
    assert res.value == "from_vault"
    assert res.source == "vault"


def test_resolve_missing_required(monkeypatch):
    monkeypatch.delenv("MY_KEY", raising=False)
    res = resolve_secret("llm", env_var="MY_KEY", required=True)
    assert res.value is None
    assert res.source == "missing"


def test_secret_vault_resolves_from_store(monkeypatch):
    monkeypatch.delenv("MY_KEY", raising=False)
    vault = SecretVault({"llm": "vault_val"})
    res = vault.resolve("llm", env_var="MY_KEY", plaintext="cfg")
    assert res.value == "vault_val"
    assert isinstance(res, SecretResolution)
