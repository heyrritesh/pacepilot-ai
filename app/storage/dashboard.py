"""Read-only analytics queries powering the VayuFit web dashboard."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.storage.db import Database


class DashboardRepo:
    def __init__(self, db: Database) -> None:
        self._db = db

    def get_overview(self) -> dict[str, Any]:
        since_7d = datetime.now(timezone.utc) - timedelta(days=7)
        with self._db.connection() as conn:
            vol_7d = conn.execute(
                """
                SELECT COALESCE(SUM(m.metric_value), 0)
                FROM metrics m
                JOIN activities a ON a.strava_id = m.source_id
                WHERE m.source_type = 'activity'
                  AND m.metric_key = 'total_volume_kg'
                  AND a.start_date >= %s
                """,
                (since_7d,),
            ).fetchone()
            dist_7d = conn.execute(
                """
                SELECT COALESCE(SUM(m.metric_value), 0)
                FROM metrics m
                JOIN activities a ON a.strava_id = m.source_id
                WHERE m.source_type = 'activity'
                  AND m.metric_key = 'distance_m'
                  AND a.sport_type != 'WeightTraining'
                  AND a.start_date >= %s
                """,
                (since_7d,),
            ).fetchone()
            sessions_7d = conn.execute(
                "SELECT COUNT(*) FROM activities WHERE start_date >= %s",
                (since_7d,),
            ).fetchone()
            total_activities = conn.execute("SELECT COUNT(*) FROM activities").fetchone()
            total_prs = conn.execute("SELECT COUNT(*) FROM personal_records").fetchone()
            profile_row = conn.execute(
                "SELECT training_goal, max_hr, resting_hr, lthr, bodyweight_kg, weight_unit, distance_unit "
                "FROM athlete_profile WHERE id = 1"
            ).fetchone()

        return {
            "volume_7d_kg": float(vol_7d[0]) if vol_7d and vol_7d[0] is not None else 0.0,
            "distance_7d_km": (float(dist_7d[0]) if dist_7d and dist_7d[0] is not None else 0.0) / 1000.0,
            "sessions_7d": int(sessions_7d[0]) if sessions_7d and sessions_7d[0] is not None else 0,
            "total_activities": int(total_activities[0]) if total_activities else 0,
            "total_prs": int(total_prs[0]) if total_prs else 0,
            "profile": {
                "training_goal": profile_row[0] if profile_row else "Hybrid — lifting + running, general fitness",
                "max_hr": profile_row[1] if profile_row else None,
                "resting_hr": profile_row[2] if profile_row else None,
                "lthr": profile_row[3] if profile_row else None,
                "bodyweight_kg": profile_row[4] if profile_row else None,
                "weight_unit": profile_row[5] if profile_row else "kg",
                "distance_unit": profile_row[6] if profile_row else "km",
            },
        }

    def list_activities(self, limit: int = 30) -> list[dict[str, Any]]:
        with self._db.connection() as conn:
            rows = conn.execute(
                """
                SELECT a.strava_id,
                       a.sport_type,
                       a.title,
                       a.start_date,
                       a.duration_s,
                       (SELECT m.metric_value FROM metrics m
                         WHERE m.source_type = 'activity' AND m.source_id = a.strava_id
                           AND m.metric_key = 'total_volume_kg' LIMIT 1) AS total_volume_kg,
                       (SELECT m.metric_value FROM metrics m
                         WHERE m.source_type = 'activity' AND m.source_id = a.strava_id
                           AND m.metric_key = 'distance_m' LIMIT 1) AS distance_m,
                       (SELECT COUNT(*) FROM personal_records p WHERE p.source_id = a.strava_id) AS pr_count
                FROM activities a
                ORDER BY a.start_date DESC
                LIMIT %s
                """,
                (limit,),
            ).fetchall()

        return [
            {
                "id": int(r[0]),
                "sport_type": r[1],
                "title": r[2],
                "start_date": r[3].isoformat() if r[3] else "",
                "duration_s": int(r[4] or 0),
                "total_volume_kg": float(r[5]) if r[5] is not None else None,
                "distance_km": (float(r[6]) / 1000.0) if r[6] is not None else None,
                "pr_count": int(r[7] or 0),
            }
            for r in rows
        ]

    def get_activity_detail(self, activity_id: int) -> dict[str, Any] | None:
        with self._db.connection() as conn:
            row = conn.execute(
                "SELECT strava_id, sport_type, title, start_date, duration_s FROM activities WHERE strava_id = %s",
                (activity_id,),
            ).fetchone()
            if row is None:
                return None

            sets_rows = conn.execute(
                """
                SELECT exercise_name, set_index, set_type, weight_kg, reps
                FROM exercise_sets
                WHERE strava_id = %s
                ORDER BY id ASC
                """,
                (activity_id,),
            ).fetchall()
            metrics_rows = conn.execute(
                """
                SELECT metric_key, metric_value
                FROM metrics
                WHERE source_type = 'activity' AND source_id = %s
                ORDER BY metric_key
                """,
                (activity_id,),
            ).fetchall()
            pr_rows = conn.execute(
                """
                SELECT exercise_template_key, record_type, value
                FROM personal_records
                WHERE source_id = %s
                ORDER BY id ASC
                """,
                (activity_id,),
            ).fetchall()
            briefing_row = conn.execute(
                """
                SELECT analysis_text, sent_at
                FROM briefings
                WHERE source_id = %s
                ORDER BY sent_at DESC
                LIMIT 1
                """,
                (activity_id,),
            ).fetchone()

        return {
            "id": int(row[0]),
            "sport_type": row[1],
            "title": row[2],
            "start_date": row[3].isoformat() if row[3] else "",
            "duration_s": int(row[4] or 0),
            "sets": [
                {
                    "exercise_name": s[0],
                    "set_index": int(s[1]),
                    "set_type": s[2],
                    "weight_kg": float(s[3]),
                    "reps": int(s[4]),
                }
                for s in sets_rows
            ],
            "metrics": {m[0]: float(m[1]) for m in metrics_rows},
            "prs": [
                {"exercise_key": p[0], "record_type": p[1], "value": float(p[2])}
                for p in pr_rows
            ],
            "analysis_text": briefing_row[0] if briefing_row else None,
            "briefed_at": briefing_row[1].isoformat() if briefing_row and briefing_row[1] else None,
        }

    def list_prs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._db.connection() as conn:
            rows = conn.execute(
                """
                SELECT exercise_template_key, record_type, value, achieved_at, source_id
                FROM personal_records
                ORDER BY achieved_at DESC
                LIMIT %s
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "exercise_key": r[0],
                "exercise_label": (
                    "Session Total" if r[0] == "__session__" else str(r[0]).replace("_", " ").title()
                ),
                "record_type": r[1],
                "value": float(r[2]),
                "achieved_at": r[3].isoformat() if r[3] else "",
                "activity_id": int(r[4]),
            }
            for r in rows
        ]

    def list_exercises(self) -> list[dict[str, str]]:
        with self._db.connection() as conn:
            rows = conn.execute(
                """
                SELECT exercise_template_key, MIN(exercise_name)
                FROM exercise_sets
                GROUP BY exercise_template_key
                ORDER BY MIN(exercise_name)
                """
            ).fetchall()
        return [{"key": r[0], "name": r[1]} for r in rows]

    def get_volume_trend(self, limit: int = 24) -> list[dict[str, Any]]:
        with self._db.connection() as conn:
            rows = conn.execute(
                """
                SELECT a.start_date, a.title, m.metric_value
                FROM metrics m
                JOIN activities a ON a.strava_id = m.source_id
                WHERE m.source_type = 'activity' AND m.metric_key = 'total_volume_kg'
                ORDER BY a.start_date DESC
                LIMIT %s
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "date": r[0].strftime("%Y-%m-%d") if r[0] else "",
                "title": r[1],
                "volume_kg": float(r[2]),
            }
            for r in reversed(rows)
        ]

    def get_exercise_e1rm_series(self, exercise_key: str, limit: int = 24) -> list[dict[str, Any]]:
        with self._db.connection() as conn:
            rows = conn.execute(
                """
                SELECT a.start_date,
                       MAX(es.weight_kg * (1.0 + es.reps / 30.0)) AS best_e1rm,
                       MAX(es.weight_kg) AS top_weight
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
        return [
            {
                "date": r[0].strftime("%Y-%m-%d") if r[0] else "",
                "e1rm_kg": round(float(r[1]), 1),
                "top_weight_kg": float(r[2]),
            }
            for r in reversed(rows)
            if r[1] is not None
        ]

    def get_muscle_volume_totals(self, days: int = 30) -> list[dict[str, Any]]:
        since = datetime.now(timezone.utc) - timedelta(days=days)
        with self._db.connection() as conn:
            rows = conn.execute(
                """
                SELECT REPLACE(m.metric_key, 'muscle_volume_kg:', '') AS muscle,
                       SUM(m.metric_value) AS total_vol
                FROM metrics m
                JOIN activities a ON a.strava_id = m.source_id
                WHERE m.source_type = 'activity'
                  AND m.metric_key LIKE 'muscle_volume_kg:%%'
                  AND a.start_date >= %s
                GROUP BY muscle
                ORDER BY total_vol DESC
                """,
                (since,),
            ).fetchall()
        return [{"muscle": str(r[0]).title(), "volume_kg": round(float(r[1]), 1)} for r in rows]

    def get_activity_calendar(self, weeks: int = 12) -> dict[str, int]:
        since = datetime.now(timezone.utc) - timedelta(days=weeks * 7)
        with self._db.connection() as conn:
            rows = conn.execute(
                """
                SELECT to_char(start_date AT TIME ZONE 'UTC', 'YYYY-MM-DD') AS day,
                       COUNT(*)
                FROM activities
                WHERE start_date >= %s
                GROUP BY day
                ORDER BY day ASC
                """,
                (since,),
            ).fetchall()
        return {str(r[0]): int(r[1]) for r in rows}

    def export_all_data(self) -> dict[str, Any]:
        """Export all activities, sets, and PRs for downloadable JSON/CSV backups."""
        with self._db.connection() as conn:
            act_rows = conn.execute(
                """
                SELECT strava_id, sport_type, title, start_date, duration_s
                FROM activities
                ORDER BY start_date DESC
                """
            ).fetchall()
            set_rows = conn.execute(
                """
                SELECT es.strava_id, a.start_date, a.title, es.exercise_name,
                       es.set_index, es.set_type, es.weight_kg, es.reps
                FROM exercise_sets es
                JOIN activities a ON a.strava_id = es.strava_id
                ORDER BY a.start_date DESC, es.id ASC
                """
            ).fetchall()
            pr_rows = conn.execute(
                """
                SELECT source_id, exercise_template_key, record_type, value, achieved_at
                FROM personal_records
                ORDER BY achieved_at DESC
                """
            ).fetchall()
        return {
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "activities": [
                {
                    "id": int(r[0]),
                    "sport_type": r[1],
                    "title": r[2],
                    "start_date": r[3].isoformat() if r[3] else "",
                    "duration_s": int(r[4] or 0),
                }
                for r in act_rows
            ],
            "sets": [
                {
                    "activity_id": int(r[0]),
                    "start_date": r[1].isoformat() if r[1] else "",
                    "activity_title": r[2],
                    "exercise_name": r[3],
                    "set_index": int(r[4]),
                    "set_type": r[5],
                    "weight_kg": float(r[6]),
                    "reps": int(r[7]),
                }
                for r in set_rows
            ],
            "personal_records": [
                {
                    "activity_id": int(r[0]),
                    "exercise_key": r[1],
                    "record_type": r[2],
                    "value": float(r[3]),
                    "achieved_at": r[4].isoformat() if r[4] else "",
                }
                for r in pr_rows
            ],
        }

    def list_learned_muscles(self) -> list[dict[str, Any]]:
        with self._db.connection() as conn:
            rows = conn.execute(
                """
                SELECT exercise_key, display_name, primary_groups, secondary_groups, source, updated_at
                FROM learned_exercise_muscles
                ORDER BY display_name ASC
                """
            ).fetchall()
        return [
            {
                "exercise_key": r[0],
                "display_name": r[1],
                "primary_groups": list(r[2] or []),
                "secondary_groups": list(r[3] or []),
                "source": r[4],
                "updated_at": r[5].isoformat() if r[5] else "",
            }
            for r in rows
        ]

    def get_training_insights(self, latest_readiness: dict[str, Any] | None = None) -> dict[str, Any]:
        from app.metrics.coaching import (
            compute_muscle_frequency_gaps,
            compute_relative_strength,
            detect_stalled_lifts,
            recommend_next_weights,
        )

        since_7d = datetime.now(timezone.utc) - timedelta(days=7)
        with self._db.connection() as conn:
            series_rows = conn.execute(
                """
                SELECT es.exercise_template_key,
                       MIN(es.exercise_name) AS display_name,
                       a.start_date,
                       MAX(es.weight_kg * (1.0 + es.reps / 30.0)) AS best_e1rm,
                       MAX(es.weight_kg) AS top_weight
                FROM exercise_sets es
                JOIN activities a ON a.strava_id = es.strava_id
                WHERE es.set_type != 'warmup' AND es.reps > 0 AND es.reps <= 12
                GROUP BY es.exercise_template_key, a.strava_id, a.start_date
                ORDER BY es.exercise_template_key, a.start_date ASC
                """
            ).fetchall()

            latest_rows = conn.execute(
                """
                SELECT DISTINCT ON (es.exercise_template_key)
                       es.exercise_template_key,
                       es.exercise_name,
                       es.weight_kg,
                       es.reps,
                       a.start_date
                FROM exercise_sets es
                JOIN activities a ON a.strava_id = es.strava_id
                WHERE es.set_type != 'warmup'
                ORDER BY es.exercise_template_key, a.start_date DESC, es.weight_kg DESC, es.reps DESC
                """
            ).fetchall()

            freq_rows = conn.execute(
                """
                SELECT REPLACE(m.metric_key, 'muscle_volume_kg:', '') AS muscle,
                       COUNT(DISTINCT a.start_date::date) AS days_trained
                FROM metrics m
                JOIN activities a ON a.strava_id = m.source_id
                WHERE m.source_type = 'activity'
                  AND m.metric_key LIKE 'muscle_volume_kg:%%'
                  AND a.start_date >= %s
                GROUP BY muscle
                """,
                (since_7d,),
            ).fetchall()

            bw_row = conn.execute(
                "SELECT bodyweight_kg FROM athlete_profile WHERE id = 1"
            ).fetchone()

        series_by_ex: dict[str, dict[str, Any]] = {}
        best_e1rms: list[dict[str, Any]] = []
        for key, name, _dt, e1rm, top_w in series_rows:
            if e1rm is None:
                continue
            bucket = series_by_ex.setdefault(key, {"name": name, "points": []})
            bucket["points"].append({"e1rm_kg": float(e1rm), "top_weight_kg": float(top_w or 0.0)})
        for key, info in series_by_ex.items():
            best_e1rms.append(
                {
                    "exercise_key": key,
                    "exercise_name": info["name"],
                    "best_e1rm_kg": max(p["e1rm_kg"] for p in info["points"]),
                }
            )

        stalled = detect_stalled_lifts(series_by_ex)
        stalled_keys = {item["exercise_key"] for item in stalled}
        days_map = {str(r[0]): int(r[1]) for r in freq_rows}
        freq_gaps = compute_muscle_frequency_gaps(days_map)

        low_readiness = False
        if latest_readiness:
            sleep = latest_readiness.get("sleep_hours")
            sore = latest_readiness.get("soreness")
            energy = latest_readiness.get("energy")
            if (sleep is not None and sleep < 6.0) or (sore is not None and sore >= 8) or (energy is not None and energy <= 3):
                low_readiness = True

        latest_list = [
            {
                "exercise_key": r[0],
                "exercise_name": r[1],
                "top_weight_kg": float(r[2]),
                "reps_at_top": int(r[3]),
            }
            for r in latest_rows
        ]
        recommendations = recommend_next_weights(latest_list, stalled_keys, low_readiness=low_readiness)

        bodyweight = (
            float(latest_readiness["bodyweight_kg"])
            if latest_readiness and latest_readiness.get("bodyweight_kg")
            else (float(bw_row[0]) if bw_row and bw_row[0] is not None else None)
        )
        relative_strength = compute_relative_strength(best_e1rms, bodyweight)

        return {
            "stalled_lifts": stalled,
            "frequency_gaps": freq_gaps,
            "next_session_weights": recommendations[:12],
            "relative_strength": relative_strength[:10],
            "bodyweight_kg": bodyweight,
            "low_readiness_active": low_readiness,
            "latest_readiness": latest_readiness,
        }

    def get_chart_analytics(self, days: int = 30) -> dict[str, Any]:
        from app.metrics.coaching import compute_push_pull_summary, compute_rep_range_mix

        since = datetime.now(timezone.utc) - timedelta(days=days)
        with self._db.connection() as conn:
            muscle_rows = conn.execute(
                """
                SELECT REPLACE(m.metric_key, 'muscle_volume_kg:', '') AS muscle,
                       SUM(m.metric_value)
                FROM metrics m
                JOIN activities a ON a.strava_id = m.source_id
                WHERE m.source_type = 'activity'
                  AND m.metric_key LIKE 'muscle_volume_kg:%%'
                  AND a.start_date >= %s
                GROUP BY muscle
                """,
                (since,),
            ).fetchall()

            rep_rows = conn.execute(
                """
                SELECT es.reps
                FROM exercise_sets es
                JOIN activities a ON a.strava_id = es.strava_id
                WHERE es.set_type != 'warmup' AND a.start_date >= %s
                """,
                (since,),
            ).fetchall()

            run_rows = conn.execute(
                """
                SELECT a.start_date,
                       a.title,
                       a.duration_s,
                       m.metric_value AS distance_m
                FROM activities a
                JOIN metrics m ON m.source_id = a.strava_id
                WHERE m.source_type = 'activity'
                  AND m.metric_key = 'distance_m'
                  AND a.sport_type != 'WeightTraining'
                ORDER BY a.start_date DESC
                LIMIT 20
                """
            ).fetchall()

        muscle_map = {str(r[0]): float(r[1]) for r in muscle_rows}
        push_pull = compute_push_pull_summary(muscle_map)
        rep_mix = compute_rep_range_mix([int(r[0]) for r in rep_rows if r[0] is not None])
        running_trend = []
        for dt, title, dur_s, dist_m in reversed(run_rows):
            d_km = float(dist_m or 0.0) / 1000.0
            pace_min_per_km = ((float(dur_s or 0.0) / 60.0) / d_km) if d_km > 0 else None
            running_trend.append(
                {
                    "date": dt.strftime("%Y-%m-%d") if dt else "",
                    "title": title,
                    "distance_km": round(d_km, 2),
                    "pace_min_per_km": round(pace_min_per_km, 2) if pace_min_per_km is not None else None,
                }
            )

        return {
            "push_pull": push_pull,
            "rep_range_mix": rep_mix,
            "running_trend": running_trend,
        }
