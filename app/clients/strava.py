"""Strava API v3 client with locked OAuth refresh, rate-limit tracking, retry/backoff, and pagination."""
from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager
from typing import Any, Protocol

import httpx
from pydantic import BaseModel

logger = logging.getLogger(__name__)

STRAVA_TOKEN_URL = "https://www.strava.com/oauth/token"
REFRESH_SAFETY_MARGIN_S = 300
RATE_LIMIT_WARN_THRESHOLD = 0.8
_REDIS_RATE_LIMIT_KEY = "strava:rate_limit"


class StravaTokens(BaseModel):
    access_token: str
    refresh_token: str
    expires_at: int  # Unix timestamp


class TokenStore(Protocol):
    def get(self) -> StravaTokens: ...
    def save(self, tokens: StravaTokens) -> None: ...


class RateLimitCache(Protocol):
    def get(self, key: str) -> str | None: ...
    def set(self, key: str, value: str, ex: int | None = None) -> None: ...


class StravaRateLimitExceeded(RuntimeError):
    """Raised when a non-essential Strava call is skipped above the safety threshold."""


class RateLimitState(BaseModel):
    limit_15min: int | None = None
    usage_15min: int | None = None
    limit_daily: int | None = None
    usage_daily: int | None = None

    def pct_15min(self) -> float | None:
        if not self.limit_15min or self.usage_15min is None:
            return None
        return self.usage_15min / self.limit_15min

    def pct_daily(self) -> float | None:
        if not self.limit_daily or self.usage_daily is None:
            return None
        return self.usage_daily / self.limit_daily

    def over_threshold(self, threshold: float = RATE_LIMIT_WARN_THRESHOLD) -> bool:
        return any(pct is not None and pct > threshold for pct in (self.pct_15min(), self.pct_daily()))


class StravaClient:
    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        api_base: str,
        token_store: TokenStore,
        lock_factory: Callable[[], AbstractContextManager[Any]],
        http_client: httpx.Client | None = None,
        rate_limit_cache: RateLimitCache | None = None,
        max_retries: int = 2,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._api_base = api_base.rstrip("/")
        self._token_store = token_store
        self._lock_factory = lock_factory
        self._http = http_client or httpx.Client(timeout=15.0)
        self._rate_limit_cache = rate_limit_cache
        self._max_retries = max_retries
        self._sleep = sleep_fn
        self.rate_limit = self._load_cached_rate_limit()

    # ── Auth / Token Refresh ──────────────────────────────────────────────────

    def _ensure_fresh_token(self) -> str:
        tokens = self._token_store.get()
        if tokens.expires_at - time.time() >= REFRESH_SAFETY_MARGIN_S:
            return tokens.access_token

        with self._lock_factory():
            tokens = self._token_store.get()
            if tokens.expires_at - time.time() < REFRESH_SAFETY_MARGIN_S:
                tokens = self._refresh(tokens.refresh_token)
                self._token_store.save(tokens)
        return tokens.access_token

    def _refresh(self, refresh_token: str) -> StravaTokens:
        response = self._http.post(
            STRAVA_TOKEN_URL,
            data={
                "client_id": self._client_id,
                "client_secret": self._client_secret,
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
            },
        )
        response.raise_for_status()
        data = response.json()
        return StravaTokens(
            access_token=data["access_token"],
            refresh_token=data.get("refresh_token", refresh_token),
            expires_at=int(data["expires_at"]),
        )

    # ── Rate Limits ───────────────────────────────────────────────────────────

    def _load_cached_rate_limit(self) -> RateLimitState:
        if self._rate_limit_cache is None:
            return RateLimitState()
        try:
            raw = self._rate_limit_cache.get(_REDIS_RATE_LIMIT_KEY)
            if raw:
                return RateLimitState.model_validate_json(raw)
        except Exception:
            logger.debug("Could not load cached Strava rate-limit state.")
        return RateLimitState()

    def _update_rate_limit(self, headers: httpx.Headers) -> None:
        limit = headers.get("X-RateLimit-Limit")
        usage = headers.get("X-RateLimit-Usage")
        if not limit or not usage:
            return
        try:
            limit_15, limit_daily = (int(x.strip()) for x in limit.split(","))
            usage_15, usage_daily = (int(x.strip()) for x in usage.split(","))
        except ValueError:
            return
        self.rate_limit = RateLimitState(
            limit_15min=limit_15,
            usage_15min=usage_15,
            limit_daily=limit_daily,
            usage_daily=usage_daily,
        )
        if self._rate_limit_cache is not None:
            try:
                self._rate_limit_cache.set(_REDIS_RATE_LIMIT_KEY, self.rate_limit.model_dump_json(), ex=900)
            except Exception:
                logger.debug("Could not cache Strava rate-limit state.")

    # ── HTTP Plumbing ─────────────────────────────────────────────────────────

    def _request(self, method: str, path: str, *, essential: bool = True, **kwargs: Any) -> httpx.Response:
        if not essential and self.rate_limit.over_threshold():
            raise StravaRateLimitExceeded(
                f"Skipping non-essential Strava request {path} — usage above {RATE_LIMIT_WARN_THRESHOLD:.0%}."
            )

        token = self._ensure_fresh_token()
        headers = dict(kwargs.pop("headers", {}))
        headers["Authorization"] = f"Bearer {token}"

        last_response: httpx.Response | None = None
        for attempt in range(self._max_retries + 1):
            response = self._http.request(method, f"{self._api_base}{path}", headers=headers, **kwargs)
            self._update_rate_limit(response.headers)
            last_response = response

            if response.status_code == 429:
                if not essential:
                    raise StravaRateLimitExceeded(f"Strava returned HTTP 429 for non-essential {path}.")
                if attempt < self._max_retries:
                    retry_after = response.headers.get("Retry-After")
                    delay = float(retry_after) if retry_after and retry_after.isdigit() else (2.0**attempt)
                    logger.warning("Strava 429 on %s; retrying in %.1fs.", path, min(delay, 10.0))
                    self._sleep(min(delay, 10.0))
                    continue
                raise StravaRateLimitExceeded(f"Strava returned HTTP 429 for {path} after retries.")

            if response.status_code >= 500 and attempt < self._max_retries:
                delay = 0.5 * (2**attempt)
                logger.warning("Strava %d on %s; retrying in %.1fs.", response.status_code, path, delay)
                self._sleep(delay)
                continue

            response.raise_for_status()
            return response

        assert last_response is not None
        last_response.raise_for_status()
        return last_response

    # ── Endpoints ─────────────────────────────────────────────────────────────

    def get_athlete(self) -> dict[str, Any]:
        return self._request("GET", "/athlete").json()

    def get_activity(self, activity_id: int) -> dict[str, Any]:
        return self._request("GET", f"/activities/{activity_id}").json()

    def get_activity_streams(
        self,
        activity_id: int,
        keys: list[str],
        resolution: str = "high",
    ) -> dict[str, Any]:
        params = {"keys": ",".join(keys), "key_by_type": "true", "resolution": resolution}
        return self._request("GET", f"/activities/{activity_id}/streams", params=params).json()

    def get_activity_laps(self, activity_id: int) -> list[dict[str, Any]]:
        return self._request("GET", f"/activities/{activity_id}/laps").json()

    def get_activity_zones(self, activity_id: int) -> list[dict[str, Any]]:
        return self._request("GET", f"/activities/{activity_id}/zones", essential=False).json()

    def get_athlete_zones(self) -> dict[str, Any]:
        return self._request("GET", "/athlete/zones", essential=False).json()

    def get_athlete_activities(
        self,
        *,
        before: int | None = None,
        after: int | None = None,
        page: int = 1,
        per_page: int = 30,
    ) -> list[dict[str, Any]]:
        params: dict[str, int] = {"page": page, "per_page": per_page}
        if before is not None:
            params["before"] = before
        if after is not None:
            params["after"] = after
        return self._request("GET", "/athlete/activities", params=params, essential=False).json()

    def iter_athlete_activities(
        self,
        *,
        before: int | None = None,
        after: int | None = None,
        per_page: int = 50,
        max_pages: int = 20,
    ) -> Iterator[dict[str, Any]]:
        """Yield activities across pages until a short page or `max_pages` is reached."""
        for page in range(1, max_pages + 1):
            batch = self.get_athlete_activities(before=before, after=after, page=page, per_page=per_page)
            if not batch:
                break
            yield from batch
            if len(batch) < per_page:
                break
