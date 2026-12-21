"""PostgreSQL persistence for activities, parsed sets, PRs, metrics, and briefings.

Child rows (`exercise_sets`, `personal_records`, `metrics`) are replaced
transactionally per `strava_id` so QStash retries, backfills, and `/last`
re-briefings never create duplicate records. `activities.expires_at` is always
populated from `cache_ttl_days` so daily cache purging works as intended.
"""
from __future__ import annotations

import json
import statistics
from datetime import datetime, timedelta, timezone
from typing import Any

from app.metrics.muscle_mapping import normalize_exercise_name
from app.models.enums import SetType
from app.models.history import ExerciseBests, PreviousOccurrence, SessionBests
from app.models.parsed import RawParsedSet
from app.models.workout import EnduranceWorkoutContext, StrengthWorkoutContext
from app.storage.db import Database

SESSION_PR_KEY = "__session__"


def _json_param(data: Any):
    from psycopg.types.json import Json

    return Json(data)


class ExerciseHistoryRepo:
    def __init__(self, db: Database, *, cache_ttl_days: int = 7) -> None:
        self._db = db
        self._cache_ttl_days = cache_ttl_days

    def _expires_at(self) -> datetime:
        return datetime.now(timezone.utc) + timedelta(days=self._cache_ttl_days)

    def get_previous_occurrence(self, exercise_key: str, before: datetime) -> PreviousOccurrence | None:
        with self._db.connection() as conn:
            row = conn.execute(
                """
                SELECT a.strava_id, a.start_date
                FROM exercise_sets es
                JOIN activities a ON a.strava_id = es.strava_id
                WHERE es.exercise_template_key = %s AND a.start_date < %s
                ORDER BY a.start_date DESC
                LIMIT 1
                """,
                (exercise_key, before),
            ).fetchone()
            if row is None:
                return None
            strava_id, start_date = row

            set_rows = conn.execute(
                """
                SELECT weight_kg, reps, set_type
                FROM exercise_sets
                WHERE strava_id = %s AND exercise_template_key = %s AND set_type != 'warmup'
                ORDER BY set_index
                """,
                (strava_id, exercise_key),
            ).fetchall()

        sets = [RawParsedSet(weight_kg=float(w), reps=int(r), set_type=SetType(t)) for w, r, t in set_rows]
        return PreviousOccurrence(date=start_date, sets=sets)

    def get_exercise_bests(self, exercise_key: str, *, exclude_activity_id: int | None = None) -> ExerciseBests:
        with self._db.connection() as conn:
            if exclude_activity_id is not None:
                pr_rows = conn.execute(
                    """
                    SELECT record_type, MAX(value)
                    FROM personal_records
                    WHERE exercise_template_key = %s AND source_id != %s
                    GROUP BY record_type
                    """,
                    (exercise_key, exclude_activity_id),
                ).fetchall()
                reps_rows = conn.execute(
                    """
                    SELECT weight_kg, MAX(reps)
                    FROM exercise_sets
                    WHERE exercise_template_key = %s AND set_type != 'warmup' AND strava_id != %s
                    GROUP BY weight_kg
                    """,
                    (exercise_key, exclude_activity_id),
                ).fetchall()
            else:
                pr_rows = conn.execute(
                    """
                    SELECT record_type, MAX(value)
                    FROM personal_records
                    WHERE exercise_template_key = %s
                    GROUP BY record_type
                    """,
                    (exercise_key,),
                ).fetchall()
                reps_rows = conn.execute(
                    """
                    SELECT weight_kg, MAX(reps)
                    FROM exercise_sets
                    WHERE exercise_template_key = %s AND set_type != 'warmup'
                    GROUP BY weight_kg
                    """,
                    (exercise_key,),
                ).fetchall()

        by_type = {record_type: float(value) for record_type, value in pr_rows if value is not None}
        return ExerciseBests(
            heaviest_weight_kg=by_type.get("heaviest_weight"),
            best_e1rm_kg=by_type.get("best_e1rm"),
            highest_exercise_volume_kg=by_type.get("highest_exercise_volume"),
            max_reps_at_weight={round(float(w), 2): int(r) for w, r in reps_rows},
        )

    def get_session_bests(self, *, exclude_activity_id: int | None = None) -> SessionBests:
        with self._db.connection() as conn:
            if exclude_activity_id is not None:
                row = conn.execute(
                    """
                    SELECT MAX(value)
                    FROM personal_records
                    WHERE exercise_template_key = %s
                      AND record_type = 'highest_session_volume'
                      AND source_id != %s
                    """,
                    (SESSION_PR_KEY, exclude_activity_id),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT MAX(value)
                    FROM personal_records
                    WHERE exercise_template_key = %s
                      AND record_type = 'highest_session_volume'
                    """,
                    (SESSION_PR_KEY,),
                ).fetchone()
        return SessionBests(highest_session_volume_kg=float(row[0]) if row and row[0] is not None else None)

    def get_most_recent_activity_id(self) -> int | None:
        with self._db.connection() as conn:
            row = conn.execute("SELECT strava_id FROM activities ORDER BY start_date DESC LIMIT 1").fetchone()
        return int(row[0]) if row else None

    def get_activity_raw(self, activity_id: int) -> dict[str, Any] | None:
        """Fetch stored `raw_json` so `/last` works without Strava API access."""
        with self._db.connection() as conn:
            row = conn.execute(
                "SELECT raw_json FROM activities WHERE strava_id = %s",
                (activity_id,),
            ).fetchone()
        if not row or not row[0]:
            return None
        return dict(row[0]) if isinstance(row[0], dict) else json.loads(row[0])

    def get_recent_prs(self, limit: int = 10) -> list[dict[str, Any]]:
        """Fetch the most recently achieved PR rows for `/pr`."""
        with self._db.connection() as conn:
            rows = conn.execute(
                """
                SELECT exercise_template_key, record_type, value, achieved_at
                FROM personal_records
                ORDER BY achieved_at DESC
                LIMIT %s
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "exercise_key": r[0],
                "record_type": r[1],
                "value": float(r[2]),
                "achieved_at": r[3].isoformat() if r[3] else "",
            }
            for r in rows
        ]

    def get_exercise_e1rm_series(self, exercise_key: str, limit: int = 20) -> list[tuple[datetime, float]]:
        """Historical best Epley e1RM per session for charting (`s03_e1rm_trend`)."""
        with self._db.connection() as conn:
            rows = conn.execute(
                """
                SELECT a.start_date,
                       MAX(es.weight_kg * (1.0 + es.reps / 30.0)) AS best_e1rm
                FROM exercise_sets es
                JOIN activities a ON a.strava_id = es.strava_id
                WHERE es.exercise_template_key = %s
                  AND es.set_type != 'warmup'
                  AND es.reps > 0
                  AND es.reps <= 12
                GROUP BY a.strava_id, a.start_date
                ORDER BY a.start_date DESC
                LIMIT %s
                """,
                (exercise_key, limit),
            ).fetchall()
        return [(r[0], float(r[1])) for r in reversed(rows) if r[1] is not None]

    def get_volume_trend(self, limit: int = 16) -> list[tuple[datetime, float]]:
        """Recent lifting session total-volume series for `s02_volume_trend`."""
        with self._db.connection() as conn:
            rows = conn.execute(
                """
                SELECT a.start_date, m.metric_value
                FROM metrics m
                JOIN activities a ON a.strava_id = m.source_id
                WHERE m.source_type = 'activity' AND m.metric_key = 'total_volume_kg'
                ORDER BY a.start_date DESC
                LIMIT %s
                """,
                (limit,),
            ).fetchall()
        return [(r[0], float(r[1])) for r in reversed(rows)]

    def get_endurance_load_window(
        self,
        *,
        before: datetime,
        exclude_activity_id: int | None = None,
    ) -> dict[str, float | None]:
        """Compute rolling 7d/28d distance load and 28d median distance from Postgres."""
        since_28d = before - timedelta(days=28)
        since_7d = before - timedelta(days=7)
        with self._db.connection() as conn:
            if exclude_activity_id is not None:
                rows = conn.execute(
                    """
                    SELECT a.start_date, m.metric_value
                    FROM metrics m
                    JOIN activities a ON a.strava_id = m.source_id
                    WHERE m.source_type = 'activity'
                      AND m.metric_key = 'distance_m'
                      AND a.sport_type != 'WeightTraining'
                      AND a.start_date >= %s
                      AND a.start_date <= %s
                      AND a.strava_id != %s
                    """,
                    (since_28d, before, exclude_activity_id),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT a.start_date, m.metric_value
                    FROM metrics m
                    JOIN activities a ON a.strava_id = m.source_id
                    WHERE m.source_type = 'activity'
                      AND m.metric_key = 'distance_m'
                      AND a.sport_type != 'WeightTraining'
                      AND a.start_date >= %s
                      AND a.start_date <= %s
                    """,
                    (since_28d, before),
                ).fetchall()

        distances_28d = [float(r[1]) for r in rows if r[1] is not None and r[1] > 0]
        distances_7d = [float(r[1]) for r in rows if r[1] is not None and r[0] >= since_7d]
        return {
            "acute_7d_load": sum(distances_7d),
            "chronic_28d_load": sum(distances_28d),
            "median_28d_distance_m": statistics.median(distances_28d) if distances_28d else None,
        }

    def record_strength_session(self, *, activity_raw_json: dict[str, Any], context: StrengthWorkoutContext) -> None:
        """Persist a strength session idempotently (replaces child rows inside one tx)."""
        expires_at = self._expires_at()
        with self._db.connection() as conn:
            conn.execute(
                """
                INSERT INTO activities (strava_id, sport_type, title, start_date, duration_s, raw_json, expires_at)
                VALUES (%s, 'WeightTraining', %s, %s, %s, %s, %s)
                ON CONFLICT (strava_id) DO UPDATE SET
                    title = EXCLUDED.title,
                    start_date = EXCLUDED.start_date,
                    duration_s = EXCLUDED.duration_s,
                    raw_json = EXCLUDED.raw_json,
                    fetched_at = now(),
                    expires_at = EXCLUDED.expires_at
                """,
                (
                    context.strava_activity_id,
                    context.title,
                    context.start_time,
                    context.duration_s,
                    _json_param(activity_raw_json),
                    expires_at,
                ),
            )

            conn.execute("DELETE FROM exercise_sets WHERE strava_id = %s", (context.strava_activity_id,))
            conn.execute("DELETE FROM personal_records WHERE source_id = %s", (context.strava_activity_id,))
            conn.execute(
                "DELETE FROM metrics WHERE source_type = 'activity' AND source_id = %s",
                (context.strava_activity_id,),
            )

            for exercise in context.exercises:
                key = normalize_exercise_name(exercise.exercise_name)
                for s in exercise.sets:
                    conn.execute(
                        """
                        INSERT INTO exercise_sets
                            (strava_id, exercise_name, exercise_template_key, set_index, set_type, weight_kg, reps, rpe, rest_seconds)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            context.strava_activity_id,
                            exercise.exercise_name,
                            key,
                            s.set_index,
                            s.set_type.value,
                            s.weight_kg,
                            s.reps,
                            s.rpe,
                            s.rest_seconds,
                        ),
                    )

            for pr in context.personal_records:
                key = SESSION_PR_KEY if pr.exercise_name == SESSION_PR_KEY else normalize_exercise_name(pr.exercise_name)
                conn.execute(
                    """
                    INSERT INTO personal_records (exercise_template_key, record_type, value, achieved_at, source_id)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (key, pr.record_type.value, pr.value, pr.achieved_at, context.strava_activity_id),
                )

            conn.execute(
                """
                INSERT INTO metrics (source_id, source_type, metric_key, metric_value)
                VALUES (%s, 'activity', 'total_volume_kg', %s)
                """,
                (context.strava_activity_id, context.total_volume_kg),
            )
            for mv in context.volume_by_muscle_group:
                conn.execute(
                    """
                    INSERT INTO metrics (source_id, source_type, metric_key, metric_value)
                    VALUES (%s, 'activity', %s, %s)
                    """,
                    (context.strava_activity_id, f"muscle_volume_kg:{mv.muscle_group}", mv.volume_kg),
                )

    def record_endurance_session(self, *, activity_raw_json: dict[str, Any], context: EnduranceWorkoutContext) -> None:
        """Persist an endurance session idempotently (replaces child metrics inside one tx)."""
        expires_at = self._expires_at()
        with self._db.connection() as conn:
            conn.execute(
                """
                INSERT INTO activities (strava_id, sport_type, title, start_date, duration_s, raw_json, expires_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (strava_id) DO UPDATE SET
                    sport_type = EXCLUDED.sport_type,
                    title = EXCLUDED.title,
                    start_date = EXCLUDED.start_date,
                    duration_s = EXCLUDED.duration_s,
                    raw_json = EXCLUDED.raw_json,
                    fetched_at = now(),
                    expires_at = EXCLUDED.expires_at
                """,
                (
                    context.strava_activity_id,
                    context.sport_type,
                    activity_raw_json.get("name") or context.sport_type,
                    context.start_time,
                    int(context.elapsed_time_s),
                    _json_param(activity_raw_json),
                    expires_at,
                ),
            )

            conn.execute(
                "DELETE FROM metrics WHERE source_type = 'activity' AND source_id = %s",
                (context.strava_activity_id,),
            )
            conn.execute(
                """
                INSERT INTO metrics (source_id, source_type, metric_key, metric_value)
                VALUES (%s, 'activity', 'distance_m', %s)
                """,
                (context.strava_activity_id, context.distance_m),
            )
            if context.trimp is not None:
                conn.execute(
                    """
                    INSERT INTO metrics (source_id, source_type, metric_key, metric_value)
                    VALUES (%s, 'activity', 'trimp', %s)
                    """,
                    (context.strava_activity_id, context.trimp),
                )

    def record_briefing(
        self,
        *,
        source_id: int,
        message_ids: list[int],
        analysis_text: str,
    ) -> None:
        """Persist sent briefing metadata for auditability."""
        with self._db.connection() as conn:
            conn.execute(
                """
                INSERT INTO briefings (source_id, message_ids, analysis_text)
                VALUES (%s, %s, %s)
                """,
                (source_id, json.dumps(message_ids), analysis_text),
            )

    def delete_activity(self, activity_id: int) -> bool:
        """Delete an activity and all linked child rows (`sets`, `PRs`, `briefings`, `metrics`)."""
        with self._db.connection() as conn:
            conn.execute(
                "DELETE FROM metrics WHERE source_type = 'activity' AND source_id = %s",
                (activity_id,),
            )
            cursor = conn.execute(
                "DELETE FROM activities WHERE strava_id = %s",
                (activity_id,),
            )
            return cursor.rowcount > 0
