from __future__ import annotations

import time
from contextlib import nullcontext
from io import BytesIO
from types import SimpleNamespace

import httpx
import pytest

from app.clients.gemini import DailyCallCounter, GeminiClient, GeminiDailyCapExceeded
from app.clients.strava import StravaClient, StravaRateLimitExceeded, StravaTokens
from app.clients.telegram import TelegramClient
from pydantic import BaseModel
from tests.conftest import FakeRedis


class _MemTokenStore:
    def __init__(self, tokens: StravaTokens) -> None:
        self.tokens = tokens

    def get(self) -> StravaTokens:
        return self.tokens

    def save(self, tokens: StravaTokens) -> None:
        self.tokens = tokens


def test_strava_refreshes_token_retries_429_and_paginates():
    calls: list[str] = []
    attempt = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path == "/oauth/token":
            return httpx.Response(
                200,
                json={"access_token": "new_acc", "refresh_token": "new_ref", "expires_at": int(time.time()) + 3600},
            )
        if request.url.path == "/api/v3/athlete":
            attempt["n"] += 1
            if attempt["n"] == 1:
                return httpx.Response(429, headers={"Retry-After": "0"})
            return httpx.Response(
                200,
                headers={"X-RateLimit-Limit": "200,2000", "X-RateLimit-Usage": "10,50"},
                json={"id": 777},
            )
        if request.url.path == "/api/v3/athlete/activities":
            page = request.url.params["page"]
            if page == "1":
                return httpx.Response(200, json=[{"id": 1}, {"id": 2}])
            return httpx.Response(200, json=[{"id": 3}])
        return httpx.Response(404)

    store = _MemTokenStore(StravaTokens(access_token="old", refresh_token="ref", expires_at=int(time.time()) - 10))
    redis = FakeRedis()
    client = StravaClient(
        client_id="cid",
        client_secret="csec",
        api_base="https://www.strava.com/api/v3",
        token_store=store,
        lock_factory=nullcontext,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        rate_limit_cache=redis,
        sleep_fn=lambda _: None,
    )

    assert client.get_athlete()["id"] == 777
    assert store.tokens.access_token == "new_acc"
    assert "strava:rate_limit" in redis.store

    items = list(client.iter_athlete_activities(per_page=2))
    assert [i["id"] for i in items] == [1, 2, 3]


def test_strava_skips_non_essential_when_rate_limit_high():
    store = _MemTokenStore(StravaTokens(access_token="acc", refresh_token="ref", expires_at=int(time.time()) + 3600))
    client = StravaClient(
        client_id="cid",
        client_secret="csec",
        api_base="https://www.strava.com/api/v3",
        token_store=store,
        lock_factory=nullcontext,
    )
    client.rate_limit.limit_15min = 100
    client.rate_limit.usage_15min = 95
    with pytest.raises(StravaRateLimitExceeded):
        client.get_athlete_zones()


def test_telegram_retries_plain_text_on_400_and_sends_photo():
    seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/sendMessage"):
            import json

            payload = json.loads(request.content)
            seen.append(payload)
            if "parse_mode" in payload:
                return httpx.Response(400, json={"ok": False, "error_code": 400})
            return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})
        if request.url.path.endswith("/sendPhoto"):
            return httpx.Response(200, json={"ok": True, "result": {"message_id": 2}})
        return httpx.Response(200, json={"ok": True, "result": {"username": "VayuFitBot"}})

    tg = TelegramClient("tok", http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    res = tg.send_message(42, "<b>hello</b>")
    assert res["ok"] is True
    assert len(seen) == 2
    assert "parse_mode" not in seen[1]
    assert seen[1]["text"] == "hello"
    assert tg.send_photo(42, BytesIO(b"png"), caption_html="chart")["ok"] is True
    assert tg.get_me()["result"]["username"] == "VayuFitBot"


class _SampleSchema(BaseModel):
    answer: str


def test_gemini_daily_cap_and_retry():
    redis = FakeRedis()
    calls = {"n": 0}

    class _FakeModels:
        def generate_content(self, *, model, contents, config):
            calls["n"] += 1
            if calls["n"] == 1:
                return SimpleNamespace(parsed=None, text="not-json")
            return SimpleNamespace(parsed=_SampleSchema(answer="ok"), text=None)

    client = GeminiClient(SimpleNamespace(models=_FakeModels()), DailyCallCounter(redis, cap=2), sleep_fn=lambda _: None)
    out = client.generate_structured(model="m", prompt="p", response_schema=_SampleSchema, max_retries=1)
    assert out.answer == "ok"
    assert client.daily_usage() == (2, 2)

    with pytest.raises(GeminiDailyCapExceeded):
        client.generate_structured(model="m", prompt="p", response_schema=_SampleSchema)
