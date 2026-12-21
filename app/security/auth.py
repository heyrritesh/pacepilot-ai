"""Endpoint authentication and webhook verification helpers.

All secret comparisons use constant-time HMAC digests. Verification functions
return plain booleans so callers control HTTP status codes without leaking
endpoint internals via tracebacks.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import time

import jwt


def constant_time_eq(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def verify_telegram_secret(header_value: str | None, expected: str) -> bool:
    if not header_value:
        return False
    return constant_time_eq(header_value, expected)


def is_owner_chat(chat_id: int, owner_chat_id: int) -> bool:
    return chat_id == owner_chat_id


def verify_strava_verify_token(token: str | None, expected: str) -> bool:
    if not token:
        return False
    return constant_time_eq(token, expected)


def verify_strava_webhook_identity(
    subscription_id: int | None,
    owner_id: int | None,
    expected_subscription_id: int,
    expected_athlete_id: int,
) -> bool:
    return subscription_id == expected_subscription_id and owner_id == expected_athlete_id


def event_hash(provider: str, object_id: str, aspect_type: str, event_time: int) -> str:
    """Deterministic SHA-256 idempotency key for incoming webhook events."""
    raw = f"{provider}|{object_id}|{aspect_type}|{event_time}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _normalize_b64(value: str) -> str:
    """Normalize standard/URL-safe base64 digests with trailing padding removed."""
    return value.replace("+", "-").replace("/", "_").rstrip("=")


def verify_qstash_signature(
    signature: str | None,
    body: bytes,
    *,
    endpoint_url: str,
    current_signing_key: str,
    next_signing_key: str,
    now_ts: float | None = None,
) -> bool:
    """Verify QStash's HS256 `Upstash-Signature` JWT against current/next keys.

    Note: QStash encodes the `body` claim as base64(sha256(raw_body)), NOT hex.
    Both standard and URL-safe alphabets (padded or unpadded) are normalized
    before constant-time comparison. Go's zero `nbf` (-62135596800) is naturally
    less than `now`, so checking `now < nbf` remains safe.
    """
    if not signature:
        return False

    expected_b64 = _normalize_b64(
        base64.urlsafe_b64encode(hashlib.sha256(body).digest()).decode("ascii")
    )
    now = now_ts if now_ts is not None else time.time()

    for key in (current_signing_key, next_signing_key):
        if not key:
            continue
        try:
            payload = jwt.decode(
                signature,
                key,
                algorithms=["HS256"],
                options={"verify_aud": False, "verify_exp": False, "verify_nbf": False},
            )
        except jwt.InvalidTokenError:
            continue

        if payload.get("iss") != "Upstash":
            continue
        if payload.get("sub") != endpoint_url:
            continue

        claimed_body = payload.get("body")
        if not isinstance(claimed_body, str):
            continue
        if not constant_time_eq(_normalize_b64(claimed_body), expected_b64):
            continue

        exp = payload.get("exp")
        if exp is not None and now > float(exp):
            continue
        nbf = payload.get("nbf")
        if nbf is not None and now < float(nbf):
            continue

        return True

    return False
