from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone

from app.models.enums import RunClassification
from app.models.workout import EnduranceWorkoutContext, StrengthWorkoutContext
from app.storage.exercise_history import ExerciseHistoryRepo
from app.web import cron


class _FakeCursor:
    def __init__(self, rowcount: int = 1, row=None) -> None:
        self.rowcount = rowcount
        self._row = row

    def fetchone(self):
        return self._row


class _RecordingConn:
    def __init__(self) -> None:
        self.queries: list[tuple[str, tuple | None]] = []

    def execute(self, sql: str, params=None):
        self.queries.append((" ".join(sql.split()), params))
        if "COUNT(*)" in sql:
            return _FakeCursor(row=(3,))
        if "SUM(m.metric_value)" in sql and "distance_m" in sql:
            return _FakeCursor(row=(12500.0,))
        if "SUM(m.metric_value)" in sql:
            return _FakeCursor(row=(8400.0,))
        return _FakeCursor(rowcount=2)


class _FakeDB:
    def __init__(self) -> None:
        self.conn = _RecordingConn()

    @contextmanager
    def connection(self):
        yield self.conn


def test_record_strength_session_replaces_child_rows_and_sets_expires_at():
    db = _FakeDB()
    repo = ExerciseHistoryRepo(db, cache_ttl_days=14)
    ctx = StrengthWorkoutContext(
        strava_activity_id=42,
        title="Leg Day",
        start_time=datetime(2026, 7, 1, tzinfo=timezone.utc),
        duration_s=3600,
        total_volume_kg=5000,
        working_set_count=10,
        total_reps=80,
        density_kg_per_min=83.3,
        push_pull_ratio=None,
        upper_lower_ratio=None,
        avg_rpe=None,
        avg_rest_seconds=None,
    )
    repo.record_strength_session(activity_raw_json={"id": 42}, context=ctx)
    sqls = [q for q, _ in db.conn.queries]
    assert any("expires_at" in q and "INSERT INTO activities" in q for q in sqls)
    assert any(q.startswith("DELETE FROM exercise_sets") for q in sqls)
    assert any(q.startswith("DELETE FROM personal_records") for q in sqls)
    assert any(q.startswith("DELETE FROM metrics") for q in sqls)


def test_record_endurance_session_and_cron_queries():
    db = _FakeDB()
    repo = ExerciseHistoryRepo(db, cache_ttl_days=7)
    ectx = EnduranceWorkoutContext(
        strava_activity_id=77,
        sport_type="Run",
        start_time=datetime(2026, 7, 2, tzinfo=timezone.utc),
        distance_m=10000,
        moving_time_s=3000,
        elapsed_time_s=3050,
        avg_hr=152,
        max_hr_observed=175,
        elevation_gain_m=60,
        pace_cv=None,
        grade_adjusted_pace_s_per_km=None,
        decoupling_pct=2.0,
        efficiency_factor=1.3,
        cadence_spm=176,
        cadence_cv=None,
        trimp=65.0,
        suffer_score=None,
        zone1_fade_pct=None,
        classification=RunClassification.EASY_RECOVERY,
        classification_confidence=0.8,
    )
    repo.record_endurance_session(activity_raw_json={"id": 77, "name": "Morning 10k"}, context=ectx)
    sqls = [q for q, _ in db.conn.queries]
    assert any("expires_at" in q and "INSERT INTO activities" in q for q in sqls)
    assert any("DELETE FROM metrics" in q for q in sqls)
    assert any("distance_m" in q for q in sqls)
    assert any("trimp" in q for q in sqls)

    purged = cron.purge_expired_activities(db)
    assert purged == 2

    stats = cron.compute_weekly_stats(db)
    assert stats == {"total_volume_kg": 8400.0, "total_distance_km": 12.5, "session_count": 3}
