from __future__ import annotations

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.config import Settings


def _env_kwargs(**overrides):
    base = {
        "telegram_bot_token": "123456:token",
        "telegram_webhook_secret": "w" * 16,
        "telegram_owner_chat_id": 123,
        "strava_client_id": "1234",
        "strava_client_secret": "sec",
        "strava_verify_token": "v" * 16,
        "strava_athlete_id": 456,
        "gemini_api_key": "AIza" + "a" * 30,
        "database_url": "postgresql://u:p@localhost/db",
        "upstash_redis_rest_url": "https://redis.upstash.io",
        "upstash_redis_rest_token": "tok",
        "qstash_token": "qt",
        "qstash_current_signing_key": "k1",
        "qstash_next_signing_key": "k2",
        "app_url": "https://vayufit.vercel.app/",
        "encryption_key": Fernet.generate_key().decode(),
        "internal_api_secret": "i" * 16,
    }
    base.update(overrides)
    return base


def test_settings_strips_trailing_slash_and_parses_blank_optionals():
    s = Settings(_env_file=None, **_env_kwargs(strava_subscription_id="", max_hr="", lthr=""))
    assert s.app_url == "https://vayufit.vercel.app"
    assert s.strava_subscription_id is None
    assert s.max_hr is None
    assert s.lthr is None


def test_settings_rejects_short_secret():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **_env_kwargs(internal_api_secret="too-short"))


def test_settings_rejects_invalid_fernet_key():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **_env_kwargs(encryption_key="not-a-valid-key"))


def test_settings_rejects_non_positive_caps():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **_env_kwargs(gemini_daily_call_cap=0))
