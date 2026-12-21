from __future__ import annotations

import json
from datetime import date
from io import BytesIO
from types import SimpleNamespace

from api.index import create_app
from app.metrics.coaching import (
    compute_muscle_frequency_gaps,
    compute_push_pull_summary,
    compute_relative_strength,
    compute_rep_range_mix,
    detect_stalled_lifts,
    recommend_next_weights,
)
from app.models.profile import AthleteProfile
from app.web import worker
from tests.conftest import FakeEventLog, FakeRedis, make_test_settings


def test_stalled_lifts_frequency_gaps_weights_and_relative_strength():
    series = {
        "bench_press": {
            "name": "Bench Press (Barbell)",
            "points": [
                {"e1rm_kg": 100.0, "top_weight_kg": 80.0},
                {"e1rm_kg": 99.0, "top_weight_kg": 80.0},
                {"e1rm_kg": 100.0, "top_weight_kg": 80.0},
            ],
        },
        "squat": {
            "name": "Squat (Barbell)",
            "points": [
                {"e1rm_kg": 120.0, "top_weight_kg": 100.0},
                {"e1rm_kg": 124.0, "top_weight_kg": 102.5},
                {"e1rm_kg": 128.0, "top_weight_kg": 105.0},
            ],
        },
    }
    stalled = detect_stalled_lifts(series)
    assert len(stalled) == 1
    assert stalled[0]["exercise_key"] == "bench_press"
    assert "deload" in stalled[0]["recommendation"].lower()

    gaps = compute_muscle_frequency_gaps({"chest": 2, "back": 1})
    gap_names = {g["muscle"] for g in gaps}
    assert "Chest" not in gap_names
    assert "Back" in gap_names and "Quads" in gap_names

    recs = recommend_next_weights(
        [
            {"exercise_key": "bench_press", "exercise_name": "Bench Press (Barbell)", "top_weight_kg": 80.0, "reps_at_top": 8},
            {"exercise_key": "squat", "exercise_name": "Squat (Barbell)", "top_weight_kg": 100.0, "reps_at_top": 10},
        ],
        {"bench_press"},
    )
    by_key = {r["exercise_key"]: r for r in recs}
    assert by_key["bench_press"]["status"] == "deload"
    assert by_key["bench_press"]["target_weight_kg"] == 72.5
    assert by_key["squat"]["status"] == "progress"
    assert by_key["squat"]["target_weight_kg"] == 102.5

    low_recs = recommend_next_weights(
        [{"exercise_key": "squat", "exercise_name": "Squat (Barbell)", "top_weight_kg": 100.0, "reps_at_top": 10}],
        set(),
        low_readiness=True,
    )
    assert low_recs[0]["status"] == "recover"

    rel = compute_relative_strength([{"exercise_name": "Squat", "best_e1rm_kg": 150.0}], 75.0)
    assert rel[0]["ratio_bw"] == 2.0


def test_push_pull_and_rep_range_mix():
    pp = compute_push_pull_summary({"chest": 1000.0, "triceps": 500.0, "back": 1400.0})
    assert pp["status"] == "balanced"
    assert pp["ratio"] == 1.07

    rm = compute_rep_range_mix([3, 5, 8, 10, 12, 15, 20])
    assert rm["counts"] == {"strength": 2, "hypertrophy": 3, "endurance": 2}
    assert rm["total_sets"] == 7


class _MemMuscleRepo:
    def __init__(self):
        self.rows: dict[str, tuple[str, list[str], list[str], str]] = {}

    def save(self, key, display, primary, secondary, *, source="llm"):
        self.rows[key] = (display, primary, secondary, source)

    def all(self):
        return [(k, d, p, s, src) for k, (d, p, s, src) in self.rows.items()]


class _MemReadinessRepo:
    def __init__(self):
        self.entries: dict[str, dict] = {}

    def upsert(self, *, log_date: date, bodyweight_kg=None, sleep_hours=None, soreness=None, energy=None, notes=""):
        rec = {
            "log_date": log_date.isoformat(),
            "bodyweight_kg": bodyweight_kg,
            "sleep_hours": sleep_hours,
            "soreness": soreness,
            "energy": energy,
            "notes": notes,
        }
        self.entries[log_date.isoformat()] = rec
        return rec

    def list_recent(self, limit=30):
        return list(self.entries.values())

    def latest(self):
        return list(self.entries.values())[-1] if self.entries else None

    def delete(self, log_date: date) -> bool:
        return self.entries.pop(log_date.isoformat(), None) is not None


class _FakeProfileRepo:
    def __init__(self):
        self.profile = AthleteProfile(bodyweight_kg=75.0)

    def get(self):
        return self.profile

    def update(self, **fields):
        for k, v in fields.items():
            setattr(self.profile, k, v)
        return self.profile


class _FakeDashboardRepo:
    def list_learned_muscles(self):
        return [{"exercise_key": "cable_fly", "display_name": "Cable Fly", "primary_groups": ["chest"], "secondary_groups": [], "source": "manual"}]

    def get_training_insights(self, latest_readiness=None):
        return {"stalled_lifts": [], "frequency_gaps": [], "next_session_weights": [], "relative_strength": [], "low_readiness_active": False}

    def get_chart_analytics(self, days=30):
        return {"push_pull": {"push_kg": 1000, "pull_kg": 1000, "ratio": 1.0, "status": "balanced"}, "rep_range_mix": {"counts": {"strength": 2, "hypertrophy": 4, "endurance": 0}, "percentages": {}, "total_sets": 6}, "running_trend": []}


def _wsgi(app, method, path, query="", body=b""):
    cap = {}

    def sr(status, headers):
        cap["status"] = int(status.split()[0])

    raw = b"".join(
        app(
            {"REQUEST_METHOD": method, "PATH_INFO": path, "QUERY_STRING": query, "CONTENT_LENGTH": str(len(body)), "wsgi.input": BytesIO(body)},
            sr,
        )
    )
    return cap["status"], raw


def test_muscles_telegram_command_and_dashboard_apis():
    muscle_repo = _MemMuscleRepo()
    readiness_repo = _MemReadinessRepo()
    profile_repo = _FakeProfileRepo()
    sent: list[str] = []
    tg = SimpleNamespace(send_markdown=lambda cid, md, reply_markup=None: (sent.append(md), [{"ok": True}])[1])

    deps = SimpleNamespace(
        owner_chat_id=42,
        telegram=tg,
        muscle_map_repo=muscle_repo,
        readiness_repo=readiness_repo,
        profile_repo=profile_repo,
        exercise_history=SimpleNamespace(delete_activity=lambda aid: False),
        muscle_resolver=None,
    )

    # Telegram /muscles override + invalid group rejection
    worker._handle_command("/muscles Cable Pullover = back | chest", 42, deps)
    assert muscle_repo.rows["cable_pullover"][3] == "manual"
    worker._handle_command("/muscles Weird Lift = lasers", 42, deps)
    assert "Invalid group" in sent[-1]
    worker._handle_command("/muscles", 42, deps)
    assert "Cable Pullover" in sent[-1]

    app = create_app(
        settings=make_test_settings(dashboard_password=None),
        db=object(),
        redis=FakeRedis(),
        event_log=FakeEventLog(),
        queue=object(),
        token_store=object(),
        telegram=tg,
        worker_deps=deps,
        dashboard_repo=_FakeDashboardRepo(),
    )

    # Muscles REST API
    st, body = _wsgi(app, "GET", "/api/dashboard/muscles")
    assert st == 200 and json.loads(body)["mappings"][0]["source"] == "manual"
    st, _ = _wsgi(app, "POST", "/api/dashboard/muscles", body=json.dumps({"display_name": "Face Pull", "primary_groups": ["shoulders"], "secondary_groups": ["back"]}).encode())
    assert st == 200 and muscle_repo.rows["face_pull"][3] == "manual"

    # Readiness REST API + bodyweight mirror
    st, _ = _wsgi(app, "POST", "/api/dashboard/readiness", body=json.dumps({"log_date": "2026-12-21", "bodyweight_kg": 74.2, "sleep_hours": 7.5, "soreness": 4, "energy": 8}).encode())
    assert st == 200 and profile_repo.get().bodyweight_kg == 74.2
    st, body = _wsgi(app, "GET", "/api/dashboard/readiness")
    assert st == 200 and len(json.loads(body)["entries"]) == 1
    st, _ = _wsgi(app, "DELETE", "/api/dashboard/readiness", query="date=2026-12-21")
    assert st == 200 and readiness_repo.latest() is None

    # Insights & Analytics charts APIs
    st, _ = _wsgi(app, "GET", "/api/dashboard/insights")
    assert st == 200
    st, body = _wsgi(app, "GET", "/api/dashboard/charts/analytics")
    assert st == 200 and json.loads(body)["push_pull"]["status"] == "balanced"
