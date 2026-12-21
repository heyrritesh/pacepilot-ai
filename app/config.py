"""Centralized application configuration for VayuFit (pacepilot-ai).

Strava is optional (`STRAVA_ENABLED=false` by default) so VayuFit runs
completely free using Telegram workout paste, 1-line run logs, and `.gpx`/`.tcx`
uploads. Enable `STRAVA_ENABLED=true` only if you have a Strava API app.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── Telegram ──────────────────────────────────────────────────────────────
    telegram_bot_token: str
    telegram_webhook_secret: str
    telegram_owner_chat_id: int

    # ── Strava (Optional — set STRAVA_ENABLED=true to use Strava API/webhooks) ─
    strava_enabled: bool = False
    strava_client_id: str | None = None
    strava_client_secret: str | None = None
    strava_verify_token: str | None = None
    strava_athlete_id: int | None = None
    strava_api_base: str = "https://www.strava.com/api/v3"
    strava_subscription_id: int | None = None

    # ── Gemini ────────────────────────────────────────────────────────────────
    gemini_api_key: str
    gemini_model_orchestrator: str = "gemini-3.1-flash-lite"
    gemini_model_analyst: str = "gemini-3.5-flash-lite"
    gemini_model_conversation: str = "gemini-3.5-flash-lite"
    gemini_daily_call_cap: int = 200

    # ── Storage & Queue ───────────────────────────────────────────────────────
    database_url: str
    upstash_redis_rest_url: str
    upstash_redis_rest_token: str
    qstash_token: str
    qstash_current_signing_key: str
    qstash_next_signing_key: str

    # ── Application & Security ────────────────────────────────────────────────
    app_url: str = ""
    encryption_key: str
    internal_api_secret: str
    dashboard_password: str | None = None
    session_ttl_seconds: int = 1800
    log_level: str = "INFO"
    strava_llm_analysis_enabled: bool = True
    strava_cache_ttl_days: int = 7
    briefing_min_duration_seconds: int = 0
    briefing_min_distance_meters: int = 0

    # ── Athlete Profile Defaults ──────────────────────────────────────────────
    max_hr: int | None = None
    resting_hr: int | None = None
    lthr: int | None = None
    bodyweight_kg: float | None = None
    weight_unit: Literal["kg", "lbs"] = "kg"
    distance_unit: Literal["km", "mi"] = "km"
    training_goal: str = "Hybrid — lifting + running, general fitness"

    @field_validator(
        "strava_client_id",
        "strava_client_secret",
        "strava_verify_token",
        "strava_subscription_id",
        "strava_athlete_id",
        "dashboard_password",
        "max_hr",
        "resting_hr",
        "lthr",
        "bodyweight_kg",
        mode="before",
    )
    @classmethod
    def _empty_string_to_none(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("app_url")
    @classmethod
    def _strip_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @field_validator("encryption_key")
    @classmethod
    def _validate_fernet_key(cls, value: str) -> str:
        if len(value) != 44 or not value.endswith("="):
            raise ValueError(
                "ENCRYPTION_KEY must be a valid 44-character Fernet key. Generate with: "
                'python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'
            )
        return value

    @field_validator("telegram_webhook_secret", "internal_api_secret")
    @classmethod
    def _validate_min_secret_length(cls, value: str) -> str:
        if len(value) < 16:
            raise ValueError("Secret must be at least 16 characters long.")
        return value

    @field_validator("gemini_daily_call_cap", "session_ttl_seconds", "strava_cache_ttl_days")
    @classmethod
    def _validate_positive_int(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("Must be a positive integer.")
        return value

    @model_validator(mode="after")
    def _validate_strava_when_enabled(self) -> Settings:
        if not self.strava_enabled:
            return self
        missing = [
            name
            for name in ("strava_client_id", "strava_client_secret", "strava_verify_token", "strava_athlete_id")
            if getattr(self, name) in (None, "")
        ]
        if missing:
            raise ValueError(f"STRAVA_ENABLED=true requires: {', '.join(missing)}")
        if self.strava_verify_token and len(self.strava_verify_token) < 16:
            raise ValueError("STRAVA_VERIFY_TOKEN must be at least 16 characters long.")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return process-cached Settings loaded from environment / `.env`."""
    return Settings()  # type: ignore[call-arg]
