"""Single-use CSRF OAuth state tokens backed by Redis with atomic GETDEL."""
from __future__ import annotations

from app.storage.redis import UpstashRedis

_PREFIX = "oauth_state:"


def create_oauth_state(redis: UpstashRedis, state: str, ttl_seconds: int = 600) -> None:
    redis.set(f"{_PREFIX}{state}", "1", ex=ttl_seconds)


def consume_oauth_state(redis: UpstashRedis, state: str) -> bool:
    """Atomically consume a CSRF state token; True only on the first valid use."""
    if not state:
        return False
    return redis.get_del(f"{_PREFIX}{state}") is not None
