from __future__ import annotations

import base64
import json
from io import BytesIO
from types import SimpleNamespace

from api.index import create_app
from app.models.history import ExerciseBests, SessionBests
from app.models.profile import AthleteProfile
from tests.conftest import FakeEventLog, FakeRedis, make_test_settings


def _wsgi_call(wsgi_app, method: str, path: str, *, query: str = "", body: bytes = b"", headers: dict | None = None):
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


class _FakeDashboardRepo:
    def get_overview(self):
        return {
            "volume_7d_kg": 4200.0,
            "distance_7d_km": 10.5,
            "sessions_7d": 3,
            "total_activities": 12,
            "total_prs": 5,
            "profile": {"training_goal": "Hybrid", "max_hr": 190, "resting_hr": 52, "lthr": 170, "bodyweight_kg": 75.0, "weight_unit": "kg", "distance_unit": "km"},
        }

    def list_activities(self, limit=30):
        return [{"id": 1, "sport_type": "WeightTraining", "title": "Push", "start_date": "2026-07-01T10:00:00+00:00", "duration_s": 3600, "total_volume_kg": 4200.0, "distance_km": None, "pr_count": 2}]

    def get_activity_detail(self, activity_id):
        if activity_id != 1:
            return None
        return {"id": 1, "sport_type": "WeightTraining", "title": "Push", "start_date": "2026-07-01T10:00:00+00:00", "duration_s": 3600, "sets": [], "metrics": {"total_volume_kg": 4200.0}, "prs": [], "analysis_text": "Solid!"}

    def list_prs(self, limit=50):
        return [{"exercise_key": "bench_press", "exercise_label": "Bench Press", "record_type": "best_e1rm", "value": 100.0, "achieved_at": "2026-07-01T10:00:00+00:00", "activity_id": 1}]

    def list_exercises(self):
        return [{"key": "bench_press", "name": "Bench Press (Barbell)"}]

    def get_volume_trend(self):
        return [{"date": "2026-07-01", "title": "Push", "volume_kg": 4200.0}]

    def get_exercise_e1rm_series(self, exercise_key):
        return [{"date": "2026-07-01", "e1rm_kg": 100.0, "top_weight_kg": 80.0}]

    def get_muscle_volume_totals(self, days=30):
        return [{"muscle": "Chest", "volume_kg": 2400.0}]

    def get_activity_calendar(self, weeks=12):
        return {"2026-07-01": 1}

    def export_all_data(self):
        return {
            "exported_at": "2026-07-01T10:00:00+00:00",
            "activities": [{"id": 1, "sport_type": "WeightTraining", "title": "Push", "start_date": "2026-07-01", "duration_s": 3600}],
            "sets": [{"activity_id": 1, "start_date": "2026-07-01", "activity_title": "Push", "exercise_name": "Bench Press", "set_index": 0, "set_type": "normal", "weight_kg": 80.0, "reps": 8}],
            "personal_records": [{"activity_id": 1, "exercise_key": "bench_press", "record_type": "best_e1rm", "value": 100.0, "achieved_at": "2026-07-01"}],
        }


class _FakeProfileRepo:
    def __init__(self):
        self.profile = AthleteProfile(max_hr=190, resting_hr=52)

    def get(self):
        return self.profile

    def update(self, **fields):
        for k, v in fields.items():
            setattr(self.profile, k, v)
        return self.profile


class _FakeHistory:
    def __init__(self):
        self.strength_saved = 0
        self.endurance_saved = 0
        self.briefings_saved = 0
        self.deleted_ids: list[int] = []

    def get_previous_occurrence(self, key, before):
        return None

    def get_exercise_bests(self, key, *, exclude_activity_id=None):
        return ExerciseBests()

    def get_session_bests(self, *, exclude_activity_id=None):
        return SessionBests()

    def get_endurance_load_window(self, *, before, exclude_activity_id=None):
        return {"acute_7d_load": 0.0, "chronic_28d_load": 0.0, "median_28d_distance_m": None}

    def record_strength_session(self, *, activity_raw_json, context):
        self.strength_saved += 1

    def record_endurance_session(self, *, activity_raw_json, context):
        self.endurance_saved += 1

    def record_briefing(self, *, source_id, message_ids, analysis_text):
        self.briefings_saved += 1

    def delete_activity(self, activity_id: int) -> bool:
        if activity_id == 1:
            self.deleted_ids.append(activity_id)
            return True
        return False


def test_dashboard_ui_and_api_endpoints():
    hist = _FakeHistory()
    profile_repo = _FakeProfileRepo()
    deps = SimpleNamespace(profile_repo=profile_repo, exercise_history=hist, muscle_resolver=None)
    app = create_app(
        settings=make_test_settings(dashboard_password=None),
        db=object(),
        redis=FakeRedis(),
        event_log=FakeEventLog(),
        queue=object(),
        token_store=object(),
        telegram=object(),
        worker_deps=deps,
        dashboard_repo=_FakeDashboardRepo(),
    )

    st, html = _wsgi_call(app, "GET", "/")
    assert st == 200 and b"VayuFit" in html and b"chartVolume" in html

    for ep in (
        "/api/dashboard/overview",
        "/api/dashboard/activities",
        "/api/dashboard/prs",
        "/api/dashboard/exercises",
        "/api/dashboard/charts/volume",
        "/api/dashboard/charts/muscles",
        "/api/dashboard/charts/calendar",
    ):
        st, body = _wsgi_call(app, "GET", ep)
        assert st == 200, ep
        assert json.loads(body)

    st, body = _wsgi_call(app, "GET", "/api/dashboard/activity", query="id=1")
    assert st == 200 and json.loads(body)["analysis_text"] == "Solid!"

    st, _ = _wsgi_call(app, "GET", "/api/dashboard/activity", query="id=999")
    assert st == 404

    st, body = _wsgi_call(app, "GET", "/api/dashboard/charts/e1rm", query="exercise=Bench%20Press")
    assert st == 200 and json.loads(body)["points"][0]["e1rm_kg"] == 100.0

    # Profile update
    st, body = _wsgi_call(
        app,
        "POST",
        "/api/dashboard/profile",
        body=json.dumps({"training_goal": "Sub-22 5k", "max_hr": 192}).encode(),
    )
    assert st == 200 and profile_repo.get().training_goal == "Sub-22 5k"

    # Ingest lifting paste (generates & persists AI/deterministic coaching report)
    st, body = _wsgi_call(
        app,
        "POST",
        "/api/dashboard/ingest",
        body=json.dumps({"text": "Bench Press (Barbell)\nSet 1: 80 kg x 8\n"}).encode(),
    )
    ingest_data = json.loads(body)
    assert st == 200 and hist.strength_saved == 1 and hist.briefings_saved == 1
    assert ingest_data["analysis_text"] and ingest_data["headline"]

    # Delete workout (found + not found)
    st, body = _wsgi_call(app, "DELETE", "/api/dashboard/activity", query="id=1")
    assert st == 200 and json.loads(body)["deleted"] is True and hist.deleted_ids == [1]
    st, _ = _wsgi_call(app, "DELETE", "/api/dashboard/activity", query="id=999")
    assert st == 404

    # Export JSON and CSV
    st, body = _wsgi_call(app, "GET", "/api/dashboard/export", query="format=json")
    assert st == 200 and json.loads(body)["activities"][0]["id"] == 1
    st, body = _wsgi_call(app, "GET", "/api/dashboard/export", query="format=csv")
    assert st == 200 and b"record_kind" in body and b"Bench Press" in body

    # Ingest 1-line run
    st, body = _wsgi_call(
        app,
        "POST",
        "/api/dashboard/ingest",
        body=json.dumps({"text": "Run 5.2 km in 29 min avg hr 150"}).encode(),
    )
    assert st == 200 and hist.endurance_saved == 1

    # Ingest GPX file
    gpx = b'<?xml version="1.0"?><gpx version="1.1"><trk><name>Test</name><trkseg><trkpt lat="12.97" lon="77.59"><time>2026-07-01T10:00:00Z</time></trkpt><trkpt lat="12.98" lon="77.59"><time>2026-07-01T10:05:00Z</time></trkpt></trkseg></trk></gpx>'
    st, body = _wsgi_call(
        app,
        "POST",
        "/api/dashboard/ingest",
        body=json.dumps({"filename": "test.gpx", "content_base64": base64.b64encode(gpx).decode()}).encode(),
    )
    assert st == 200 and hist.endurance_saved == 2


def test_dashboard_auth_guard_when_password_set():
    deps = SimpleNamespace(profile_repo=_FakeProfileRepo(), exercise_history=_FakeHistory(), muscle_resolver=None)
    app = create_app(
        settings=make_test_settings(dashboard_password="super-secret-password"),
        db=object(),
        redis=FakeRedis(),
        event_log=FakeEventLog(),
        queue=object(),
        token_store=object(),
        telegram=object(),
        worker_deps=deps,
        dashboard_repo=_FakeDashboardRepo(),
    )

    st, _ = _wsgi_call(app, "GET", "/api/dashboard/overview")
    assert st == 401

    st, _ = _wsgi_call(app, "GET", "/api/dashboard/overview", headers={"X-Dashboard-Key": "wrong"})
    assert st == 401

    st, _ = _wsgi_call(app, "GET", "/api/dashboard/overview", headers={"X-Dashboard-Key": "super-secret-password"})
    assert st == 200


def test_dashboard_chat_lifecycle():
    from app.memory.session import SessionManager
    from app.models.agent_io import ConversationReply, OrchestratorOutput
    from app.models.enums import Intent

    deps = SimpleNamespace(
        owner_chat_id=42,
        profile_repo=_FakeProfileRepo(),
        exercise_history=_FakeHistory(),
        muscle_resolver=None,
        session_manager=SessionManager(FakeRedis(), 1800),
        orchestrator=SimpleNamespace(
            route=lambda **kw: OrchestratorOutput(intent=Intent.HISTORY_QUERY, needs_data=["none"])
        ),
        conversation=SimpleNamespace(
            reply=lambda **kw: ConversationReply(reply_markdown="Your push/pull looks balanced.")
        ),
        db=None,
    )
    app = create_app(
        settings=make_test_settings(dashboard_password=None),
        db=object(),
        redis=FakeRedis(),
        event_log=FakeEventLog(),
        queue=object(),
        token_store=object(),
        telegram=object(),
        worker_deps=deps,
        dashboard_repo=_FakeDashboardRepo(),
    )

    st, body = _wsgi_call(app, "POST", "/api/dashboard/chat", body=json.dumps({"message": "How is my balance?"}).encode())
    assert st == 200
    data = json.loads(body)
    assert "balanced" in data["reply"]
    assert len(data["turns"]) == 2

    st, body = _wsgi_call(app, "GET", "/api/dashboard/chat/history")
    assert st == 200 and len(json.loads(body)["turns"]) == 2

    st, _ = _wsgi_call(app, "POST", "/api/dashboard/chat/forget", body=b"{}")
    assert st == 200

    st, body = _wsgi_call(app, "GET", "/api/dashboard/chat/history")
    assert st == 200 and json.loads(body)["turns"] == []


def test_dashboard_injects_dynamic_bot_handle():
    fake_tg = SimpleNamespace(get_me=lambda: {"ok": True, "result": {"username": "CustomCoach_bot"}})
    deps = SimpleNamespace(profile_repo=_FakeProfileRepo(), exercise_history=_FakeHistory(), muscle_resolver=None)
    app = create_app(
        settings=make_test_settings(dashboard_password=None),
        db=object(),
        redis=FakeRedis(),
        event_log=FakeEventLog(),
        queue=object(),
        token_store=object(),
        telegram=fake_tg,
        worker_deps=deps,
        dashboard_repo=_FakeDashboardRepo(),
    )
    st, html = _wsgi_call(app, "GET", "/")
    assert st == 200
    assert b"@CustomCoach_bot" in html
    assert b"__BOT_HANDLE__" not in html
    assert b"@vayufit_bot" not in html.lower()
