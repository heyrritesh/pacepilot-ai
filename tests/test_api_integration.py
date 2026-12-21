from __future__ import annotations

import json
from datetime import datetime, timezone
from io import BytesIO
from types import SimpleNamespace

import httpx

from api.index import create_app
from app.memory.session import SessionManager
from app.models.agent_io import (
    ChartParam,
    ChartSelection,
    ConversationReply,
    OrchestratorOutput,
    TargetEntity,
)
from app.models.enums import Intent
from app.models.history import ExerciseBests, SessionBests
from app.models.profile import AthleteProfile
from app.web import cron, oauth_callback, worker
from tests.conftest import FakeEventLog, FakeRedis, make_qstash_jwt, make_test_settings


def _call_wsgi(wsgi_app, method: str, path: str, *, query: str = "", body: bytes = b"", headers: dict | None = None):
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": BytesIO(body),
    }
    for k, v in (headers or {}).items():
        environ["HTTP_" + k.upper().replace("-", "_")] = v
    captured = {}

    def start_response(status, resp_headers):
        captured["status"] = int(status.split()[0])
        captured["headers"] = dict(resp_headers)

    raw = b"".join(wsgi_app(environ, start_response))
    return captured["status"], raw


class _FakeQueue:
    def __init__(self) -> None:
        self.published: list[tuple[str, dict]] = []

    def publish(self, url: str, payload: dict, delay_seconds: int | None = None) -> dict:
        self.published.append((url, payload))
        return {"messageId": "m1"}


class _FakeTelegram:
    def __init__(self) -> None:
        self.messages: list[tuple[int, str]] = []
        self.photos: list[tuple[int, str | None]] = []

    def send_chat_action(self, chat_id: int, action: str = "typing") -> None:
        pass

    def send_markdown(self, chat_id: int, markdown: str, reply_markup=None) -> list[dict]:
        self.messages.append((chat_id, markdown))
        return [{"ok": True, "result": {"message_id": len(self.messages)}}]

    def send_photo(self, chat_id: int, photo: BytesIO, caption_html: str | None = None) -> dict:
        self.photos.append((chat_id, caption_html))
        return {"ok": True, "result": {"message_id": 100 + len(self.photos)}}


class _FakeHistory:
    def __init__(self) -> None:
        self.strength_saved: list[int] = []
        self.endurance_saved: list[int] = []
        self.briefings: list[int] = []

    def get_previous_occurrence(self, key, before):
        return None

    def get_exercise_bests(self, key, *, exclude_activity_id=None):
        return ExerciseBests(heaviest_weight_kg=80.0, best_e1rm_kg=100.0)

    def get_session_bests(self, *, exclude_activity_id=None):
        return SessionBests()

    def get_most_recent_activity_id(self):
        return 555

    def get_recent_prs(self, limit=10):
        return [{"exercise_key": "bench_press", "record_type": "best_e1rm", "value": 100.0, "achieved_at": ""}]

    def get_exercise_e1rm_series(self, key, limit=20):
        return [(datetime(2026, 7, 1, tzinfo=timezone.utc), 95.0), (datetime(2026, 7, 8, tzinfo=timezone.utc), 100.0)]

    def get_volume_trend(self, limit=16):
        return [(datetime(2026, 7, 1, tzinfo=timezone.utc), 3500.0)]

    def get_endurance_load_window(self, *, before, exclude_activity_id=None):
        return {"acute_7d_load": 15000.0, "chronic_28d_load": 56000.0, "median_28d_distance_m": 6000.0}

    def record_strength_session(self, *, activity_raw_json, context):
        self.strength_saved.append(context.strava_activity_id)

    def record_endurance_session(self, *, activity_raw_json, context):
        self.endurance_saved.append(context.strava_activity_id)

    def record_briefing(self, *, source_id, message_ids, analysis_text):
        self.briefings.append(source_id)


class _FakeProfileRepo:
    def __init__(self) -> None:
        self.profile = AthleteProfile(max_hr=190, resting_hr=52, lthr=170)

    def get(self):
        return self.profile

    def update(self, **fields):
        for k, v in fields.items():
            setattr(self.profile, k, v)
        return self.profile


class _FakeStrava:
    def get_activity(self, activity_id: int) -> dict:
        return {
            "id": activity_id,
            "sport_type": "WeightTraining",
            "name": "Push Day",
            "start_date": "2026-07-10T10:00:00Z",
            "elapsed_time": 3600,
            "moving_time": 3600,
            "description": "Logged with hevyapp.com\n\nBench Press (Barbell)\nSet 1: 80 kg x 5\n",
        }

    def get_activity_streams(self, activity_id: int, keys: list[str], resolution: str = "high") -> dict:
        return {}

    def get_activity_laps(self, activity_id: int) -> list[dict]:
        return []


def _build_deps(telegram=None, history=None, **overrides):
    redis = FakeRedis()
    tg = telegram or _FakeTelegram()
    hist = history or _FakeHistory()
    event_log = FakeEventLog()
    return worker.WorkerDeps(
        owner_chat_id=42,
        training_goal_default="Hybrid",
        strava=_FakeStrava(),
        telegram=tg,
        orchestrator=SimpleNamespace(
            route=lambda **kw: OrchestratorOutput(
                intent=Intent.CHART_REQUEST,
                target_entity=TargetEntity(type="exercise", ref="Bench Press"),
                needs_data=["exercise_history"],
                needs_chart=True,
                route_to="chart",
            )
        ),
        strength_analyst=SimpleNamespace(
            analyze=lambda **kw: (_ for _ in ()).throw(AssertionError("LLM should be disabled"))
        ),
        endurance_analyst=SimpleNamespace(
            analyze=lambda **kw: (_ for _ in ()).throw(AssertionError("LLM should be disabled"))
        ),
        chart_agent=SimpleNamespace(
            select=lambda **kw: ChartSelection(
                chart_id="s03_e1rm_trend",
                params=[ChartParam(key="exercise", value="Bench Press")],
                caption="Bench e1RM progress",
            )
        ),
        conversation=SimpleNamespace(reply=lambda **kw: ConversationReply(reply_markdown="Here is your chart.")),
        session_manager=SessionManager(redis, 1800),
        profile_repo=_FakeProfileRepo(),
        exercise_history=hist,
        event_log=event_log,
        gemini_usage_fn=lambda: (5, 200),
        **overrides,
    )


def test_wsgi_routes_health_webhooks_and_cron_auth():
    settings = make_test_settings()
    queue = _FakeQueue()
    event_log = FakeEventLog()
    tg = _FakeTelegram()
    deps = _build_deps(telegram=tg)
    wsgi_app = create_app(
        settings=settings,
        db=object(),
        redis=FakeRedis(),
        event_log=event_log,
        queue=queue,
        token_store=object(),
        telegram=tg,
        worker_deps=deps,
    )

    st, body = _call_wsgi(wsgi_app, "GET", "/api/health")
    assert st == 200 and json.loads(body)["service"] == "vayufit"

    st, _ = _call_wsgi(wsgi_app, "DELETE", "/api/health")
    assert st == 405

    st, body = _call_wsgi(
        wsgi_app,
        "GET",
        "/api/webhook/strava",
        query=f"hub.verify_token={settings.strava_verify_token}&hub.challenge=abc123",
    )
    assert st == 200 and json.loads(body)["hub.challenge"] == "abc123"

    st, _ = _call_wsgi(wsgi_app, "GET", "/api/cron/purge_cache")
    assert st == 401

    # Invalid Telegram secret silently returns 200 and enqueues nothing.
    st, _ = _call_wsgi(wsgi_app, "POST", "/api/webhook/telegram", body=b"{}")
    assert st == 200 and queue.published == []

    # Valid Telegram owner update includes event_hash for dedupe.
    tg_body = json.dumps({"update_id": 101, "message": {"chat": {"id": 42}, "text": "/start"}}).encode()
    st, _ = _call_wsgi(
        wsgi_app,
        "POST",
        "/api/webhook/telegram",
        body=tg_body,
        headers={"X-Telegram-Bot-Api-Secret-Token": settings.telegram_webhook_secret},
    )
    assert st == 200 and len(queue.published) == 1
    assert "event_hash" in queue.published[0][1]

    # Valid Strava event enqueues once and deduplicates repeat.
    strava_body = json.dumps(
        {
            "subscription_id": settings.strava_subscription_id,
            "owner_id": settings.strava_athlete_id,
            "object_type": "activity",
            "aspect_type": "create",
            "object_id": 555,
            "event_time": 1700000000,
        }
    ).encode()
    st1, b1 = _call_wsgi(wsgi_app, "POST", "/api/webhook/strava", body=strava_body)
    st2, b2 = _call_wsgi(wsgi_app, "POST", "/api/webhook/strava", body=strava_body)
    assert st1 == 200 and json.loads(b1)["status"] == "queued"
    assert st2 == 200 and json.loads(b2)["status"] == "duplicate"


def test_worker_dispatches_deterministic_briefing_chart_commands_and_dedupe():
    settings = make_test_settings()
    tg = _FakeTelegram()
    hist = _FakeHistory()
    deps = _build_deps(telegram=tg, history=hist, llm_analysis_enabled=False)
    url = f"{settings.app_url}/api/worker"

    # 1. Strength briefing runs deterministically when llm_analysis_enabled=False & persists briefing.
    payload = json.dumps({"kind": "strava_activity", "object_id": 555, "aspect_type": "create"}).encode()
    sig = make_qstash_jwt(payload, endpoint_url=url, signing_key=settings.qstash_current_signing_key)
    resp = worker.handle_post(
        {"Upstash-Signature": sig},
        payload,
        endpoint_url=url,
        current_signing_key=settings.qstash_current_signing_key,
        next_signing_key=settings.qstash_next_signing_key,
        deps=deps,
    )
    assert resp.status == 200
    assert hist.strength_saved == [555]
    assert hist.briefings == [555]
    assert len(tg.photos) == 1

    # 2. Telegram update_id dedupe prevents duplicate processing.
    chat_payload = json.dumps(
        {
            "kind": "telegram_update",
            "event_hash": "tg-dup-1",
            "update": {"update_id": 1, "message": {"chat": {"id": 42}, "text": "chart my bench"}},
        }
    ).encode()
    sig2 = make_qstash_jwt(chat_payload, endpoint_url=url, signing_key=settings.qstash_current_signing_key)
    r1 = worker.handle_post(
        {"Upstash-Signature": sig2},
        chat_payload,
        endpoint_url=url,
        current_signing_key=settings.qstash_current_signing_key,
        next_signing_key=settings.qstash_next_signing_key,
        deps=deps,
    )
    r2 = worker.handle_post(
        {"Upstash-Signature": sig2},
        chat_payload,
        endpoint_url=url,
        current_signing_key=settings.qstash_current_signing_key,
        next_signing_key=settings.qstash_next_signing_key,
        deps=deps,
    )
    assert json.loads(r1.body)["status"] == "done"
    assert json.loads(r2.body)["status"] == "duplicate"
    # In-conversation chart was actually rendered and sent!
    assert len(tg.photos) == 2

    # 3. Real commands (/start, /pr, /debug, /profile goal).
    worker.process_telegram_update({"message": {"chat": {"id": 42}, "text": "/start"}}, deps)
    assert any("VayuFit" in m for _, m in tg.messages)
    worker.process_telegram_update({"message": {"chat": {"id": 42}, "text": "/pr"}}, deps)
    assert any("Bench Press" in m for _, m in tg.messages)
    worker.process_telegram_update({"message": {"chat": {"id": 42}, "text": "/debug"}}, deps)
    assert any("5/200" in m for _, m in tg.messages)
    worker.process_telegram_update({"message": {"chat": {"id": 42}, "text": "/profile goal Sub-40 10k"}}, deps)
    assert deps.profile_repo.get().training_goal == "Sub-40 10k"


def test_oauth_callback_rejects_wrong_athlete_and_cron_text():
    class _Saver:
        def __init__(self):
            self.saved = False

        def save(self, tokens):
            self.saved = True

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"access_token": "a", "refresh_token": "r", "expires_at": 9999999999, "athlete": {"id": 888}},
        )

    saver = _Saver()
    resp = oauth_callback.handle_get(
        {"code": "c", "state": "s"},
        consume_state=lambda s: True,
        client_id="cid",
        client_secret="sec",
        token_store=saver,
        expected_athlete_id=777,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    assert resp.status == 403
    assert saver.saved is False

    text = cron.weekly_digest_text(total_volume_kg=12000, total_distance_km=18.5, session_count=5)
    assert "VayuFit" in text and "12000 kg" in text and "18.5 km" in text
