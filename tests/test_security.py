from __future__ import annotations

import logging

import pytest

from app.security.auth import (
    constant_time_eq,
    event_hash,
    is_owner_chat,
    verify_qstash_signature,
    verify_strava_verify_token,
    verify_strava_webhook_identity,
    verify_telegram_secret,
)
from app.security.crypto import TokenCipher
from app.security.redact import RedactingFilter, redact
from tests.conftest import make_qstash_jwt


def test_constant_time_and_webhook_helpers():
    assert constant_time_eq("abc", "abc")
    assert not constant_time_eq("abc", "abd")
    assert verify_telegram_secret("secret123", "secret123")
    assert not verify_telegram_secret(None, "secret123")
    assert is_owner_chat(42, 42)
    assert not is_owner_chat(99, 42)
    assert verify_strava_verify_token("tok", "tok")
    assert verify_strava_webhook_identity(10, 20, 10, 20)
    assert not verify_strava_webhook_identity(11, 20, 10, 20)


def test_event_hash_is_deterministic():
    assert event_hash("strava", "123", "create", 1000) == event_hash("strava", "123", "create", 1000)
    assert event_hash("strava", "123", "create", 1000) != event_hash("strava", "123", "update", 1000)


def test_qstash_accepts_base64_and_rejects_hex():
    body = b'{"kind":"telegram_update"}'
    url = "https://vayufit.example.com/api/worker"
    cur_key = "c" * 32
    next_key = "n" * 32
    valid = make_qstash_jwt(body, endpoint_url=url, signing_key=cur_key, nbf=-62135596800)
    assert verify_qstash_signature(
        valid, body, endpoint_url=url, current_signing_key=cur_key, next_signing_key=next_key
    )

    next_key_sig = make_qstash_jwt(body, endpoint_url=url, signing_key=next_key)
    assert verify_qstash_signature(
        next_key_sig, body, endpoint_url=url, current_signing_key=cur_key, next_signing_key=next_key
    )

    hex_sig = make_qstash_jwt(body, endpoint_url=url, signing_key=cur_key, use_hex=True)
    assert not verify_qstash_signature(
        hex_sig, body, endpoint_url=url, current_signing_key=cur_key, next_signing_key=next_key
    )

    expired = make_qstash_jwt(body, endpoint_url=url, signing_key=cur_key, exp_offset_s=-10)
    assert not verify_qstash_signature(
        expired, body, endpoint_url=url, current_signing_key=cur_key, next_signing_key=next_key
    )


def test_token_cipher_roundtrip():
    from cryptography.fernet import Fernet

    cipher = TokenCipher(Fernet.generate_key().decode())
    ct = cipher.encrypt("super-secret-refresh-token")
    assert ct != "super-secret-refresh-token"
    assert cipher.decrypt(ct) == "super-secret-refresh-token"

    wrong = TokenCipher(Fernet.generate_key().decode())
    with pytest.raises(ValueError):
        wrong.decrypt(ct)


def test_redact_and_logging_filter():
    raw = "token=123456789:AA" + "a" * 30 + " key=AIza" + "b" * 35 + " Authorization: Bearer secret_token_value_1234"
    cleaned = redact(raw)
    assert "AA" + "a" * 30 not in cleaned
    assert "AIza" + "b" * 35 not in cleaned
    assert "secret_token_value_1234" not in cleaned
    assert "[REDACTED]" in cleaned

    flt = RedactingFilter()
    rec = logging.LogRecord("t", logging.INFO, "", 1, "bad %s", ("a" * 40,), None)
    assert flt.filter(rec)
    assert rec.args == ("[REDACTED]",)
