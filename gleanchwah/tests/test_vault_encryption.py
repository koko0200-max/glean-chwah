"""Tests — SecureVault authenticated encryption (pure stdlib, no cryptography dep)."""

import base64
import json
import secrets

import pytest

from gleanchwah.security.vault import SecureVault, protect_config, reveal_config


def test_raw_key_roundtrip():
    v = SecureVault(key=secrets.token_bytes(32))
    ct = v.encrypt("sk-secret-12345")
    assert ct != "sk-secret-12345"
    assert v.decrypt(ct) == "sk-secret-12345"


def test_different_nonce_each_time():
    v = SecureVault(key=b"k" * 32)
    assert v.encrypt("x") != v.encrypt("x")


def test_is_encrypted_detection():
    v = SecureVault(key=b"k" * 32)
    ct = v.encrypt("t")
    assert v.is_encrypted(ct) is True
    assert v.is_encrypted("plaintext") is False
    assert v.is_encrypted("") is False
    # a plain JSON dict is NOT a vault token
    assert v.is_encrypted(json.dumps({"a": 1})) is False


def test_empty_string():
    v = SecureVault(key=b"k" * 32)
    assert v.encrypt("") == ""
    assert v.decrypt("") == ""


def test_passphrase_derivation_roundtrip():
    v = SecureVault(passphrase="correct horse battery")
    ct = v.encrypt("topsecret")
    assert v.decrypt(ct) == "topsecret"
    tok = json.loads(ct)
    assert tok["kdf"] == "pbkdf2"
    assert "salt" in tok


def test_tamper_detection():
    v = SecureVault(key=b"k" * 32)
    ct = v.encrypt("integrity")
    tok = json.loads(ct)
    raw = bytearray(base64.b64decode(tok["c"]))
    raw[0] ^= 0x01
    tok["c"] = base64.b64encode(bytes(raw)).decode()
    with pytest.raises((ValueError, RuntimeError, Exception)):  # noqa: B017
        v.decrypt(json.dumps(tok))


def test_no_cryptography_dependency():
    import gleanchwah.security.vault as m

    # The old implementation exposed AESGCM; the new one must not.
    assert not hasattr(m, "AESGCM")
    # A fresh instance with a machine-local key must still work.
    v = SecureVault()
    ct = v.encrypt("hello")
    assert v.decrypt(ct) == "hello"


def test_protect_reveal_config_roundtrip():
    cfg = {"llm": {"api_key": "sk-real-key", "model": "x"}}
    protected = protect_config(cfg)
    assert protected["llm"]["api_key"] != "sk-real-key"
    assert protected["llm"].get("__encrypted") is True
    revealed = reveal_config(protected)
    assert revealed["llm"]["api_key"] == "sk-real-key"
