"""Shared test fakes and helpers for VayuFit (pacepilot-ai) test suite."""
from __future__ import annotations

import base64
import hashlib
import time
from types import SimpleNamespace
from typing import Any

import jwt
from cryptography.fernet import Fernet


def make_qstash_jwt(
    body: bytes,
    *,
    endpoint_url: str,
    signing_key: str,
    iss: str = "Upstash",
    use_hex: bool = False,
    exp_offset_s: int = 300,
    nbf: int | None = None,
) -> str:
    digest = hashlib.sha256(body).digest()
    body_claim = digest.hex() if use_hex else base64.urlsafe_b64encode(digest).decode("ascii")
    payload: dict[str, Any] = {
        "iss": iss,
        "sub": endpoint_url,
        "body": body_claim,
        "exp": int(time.time()) + exp_offset_s,
    }
    if nbf is not None:
        payload["nbf"] = nbf
    return jwt.encode(payload, signing_key, algorithm="HS256")


class FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self.store.get(key)

    def get_del(self, key: str) -> str | None:
        return self.store.pop(key, None)

    def set(self, key: str, value: str, ex: int | None = None) -> None:
        self.store[key] = value

    def set_nx(self, key: str, value: str, ex: int) -> bool:
        if key in self.store:
            return False
        self.store[key] = value
        return True

    def delete(self, key: str) -> None:
        self.store.pop(key, None)

    def expire(self, key: str, seconds: int) -> None:
        pass

    def incr(self, key: str) -> int:
        val = int(self.store.get(key, "0")) + 1
        self.store[key] = str(val)
        return val

    def eval_script(self, script: str, keys: list[str], args: list[str]) -> int:
        key = keys[0]
        expected = args[0]
        if self.store.get(key) == expected:
            del self.store[key]
            return 1
        return 0


class FakeEventLog:
    def __init__(self) -> None:
        self.events: dict[str, dict[str, Any]] = {}

    def try_claim(self, *, provider: str, event_hash: str, payload: dict[str, Any]) -> bool:
        if event_hash in self.events:
            return False
        self.events[event_hash] = {"provider": provider, "status": "processing", "event_hash": event_hash[:12]}
        return True

    def mark_done(self, event_hash: str) -> None:
        if event_hash in self.events:
            self.events[event_hash]["status"] = "done"

    def mark_failed(self, event_hash: str) -> None:
        if event_hash in self.events:
            self.events[event_hash]["status"] = "failed"

    def list_recent(self, limit: int = 10) -> list[dict[str, Any]]:
        return list(self.events.values())[:limit]


def make_test_settings(**overrides: Any) -> SimpleNamespace:
    defaults: dict[str, Any] = {
        "telegram_bot_token": "123456789:AA" + "x" * 33,
        "telegram_webhook_secret": "s" * 24,
        "telegram_owner_chat_id": 42,
        "strava_client_id": "1001",
        "strava_client_secret": "a" * 40,
        "strava_verify_token": "v" * 24,
        "strava_athlete_id": 777,
        "strava_api_base": "https://www.strava.com/api/v3",
        "strava_subscription_id": 999,
        "gemini_api_key": "AIza" + "k" * 35,
        "gemini_model_orchestrator": "gemini-2.5-flash-lite",
        "gemini_model_analyst": "gemini-2.5-flash",
        "gemini_model_conversation": "gemini-2.5-flash",
        "gemini_daily_call_cap": 200,
        "database_url": "postgresql://user:pass@localhost:5432/vayufit",
        "upstash_redis_rest_url": "https://example.upstash.io",
        "upstash_redis_rest_token": "tok",
        "qstash_token": "qtok",
        "qstash_current_signing_key": "sig_current_key_1234567890abcdef1234",
        "qstash_next_signing_key": "sig_next_key_1234567890abcdef1234567",
        "app_url": "https://vayufit.example.com",
        "encryption_key": Fernet.generate_key().decode("ascii"),
        "internal_api_secret": "i" * 32,
        "session_ttl_seconds": 1800,
        "log_level": "INFO",
        "strava_llm_analysis_enabled": True,
        "strava_cache_ttl_days": 7,
        "briefing_min_duration_seconds": 0,
        "briefing_min_distance_meters": 0,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)
