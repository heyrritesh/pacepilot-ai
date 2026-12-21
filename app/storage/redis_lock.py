"""Owner-safe distributed lock over Redis SET NX EX + Lua compare-and-delete."""
from __future__ import annotations

import logging
import time
import uuid

from app.storage.redis import UpstashRedis

logger = logging.getLogger(__name__)

_RELEASE_LUA = (
    "if redis.call('GET', KEYS[1]) == ARGV[1] then "
    "return redis.call('DEL', KEYS[1]) else return 0 end"
)


class RedisLock:
    def __init__(
        self,
        redis: UpstashRedis,
        key: str,
        ttl_seconds: int = 10,
        max_attempts: int = 50,
        retry_delay_s: float = 0.1,
    ) -> None:
        self._redis = redis
        self._key = key
        self._ttl = ttl_seconds
        self._max_attempts = max_attempts
        self._retry_delay_s = retry_delay_s
        self._owner_token = uuid.uuid4().hex
        self._acquired = False

    def __enter__(self) -> RedisLock:
        for _ in range(self._max_attempts):
            if self._redis.set_nx(self._key, self._owner_token, self._ttl):
                self._acquired = True
                return self
            time.sleep(self._retry_delay_s)
        logger.warning("Could not acquire Redis lock %s after %d attempts; proceeding.", self._key, self._max_attempts)
        return self

    def __exit__(self, *exc_info: object) -> None:
        if not self._acquired:
            return
        try:
            self._redis.eval_script(_RELEASE_LUA, [self._key], [self._owner_token])
        except Exception:
            logger.exception("Failed releasing Redis lock %s", self._key)
        finally:
            self._acquired = False
