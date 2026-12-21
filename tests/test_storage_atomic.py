from __future__ import annotations

from app.storage.oauth_state import consume_oauth_state, create_oauth_state
from app.storage.redis_lock import RedisLock
from tests.conftest import FakeRedis


def test_oauth_state_is_single_use_atomic():
    redis = FakeRedis()
    create_oauth_state(redis, "nonce-123")
    assert consume_oauth_state(redis, "nonce-123") is True
    assert consume_oauth_state(redis, "nonce-123") is False
    assert consume_oauth_state(redis, "") is False


def test_redis_lock_does_not_delete_another_owners_lock():
    redis = FakeRedis()
    lock_a = RedisLock(redis, "lock:test", max_attempts=1, retry_delay_s=0)
    with lock_a:
        # Simulate TTL expiry and lock_b acquiring the same key with a new token.
        redis.store["lock:test"] = "owner-b-token"
    assert redis.store.get("lock:test") == "owner-b-token"


def test_redis_lock_releases_own_token():
    redis = FakeRedis()
    with RedisLock(redis, "lock:test", max_attempts=1, retry_delay_s=0):
        assert "lock:test" in redis.store
    assert "lock:test" not in redis.store
