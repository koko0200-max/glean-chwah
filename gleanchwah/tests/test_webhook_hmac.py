"""Regression tests for outbound/inbound Webhook HMAC signing (§5.7)."""

from gleanchwah.enterprise.webhooks import (
    WebhookManager,
    sign_payload,
    verify_signature,
)


def test_sign_and_verify_roundtrip():
    secret = "topsecret"
    payload = '{"event":"anomaly.detected"}'
    sig = sign_payload(secret, payload)
    assert sig.startswith("sha256=")
    assert verify_signature(secret, payload, sig) is True


def test_verify_rejects_tampered_payload():
    secret = "topsecret"
    sig = sign_payload(secret, "original")
    assert verify_signature(secret, "tampered", sig) is False


def test_verify_rejects_missing_header():
    assert verify_signature("secret", "x", None) is False
    assert verify_signature("secret", "x", "") is False


def test_verify_inbound_classmethod():
    secret = "s"
    body = "hello"
    sig = sign_payload(secret, body)
    assert WebhookManager.verify_inbound(secret, body, sig) is True
    assert WebhookManager.verify_inbound(secret, body, "sha256=deadbeef") is False
