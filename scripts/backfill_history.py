"""Backfill recent Strava strength and endurance activities into PostgreSQL."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone

from app.agents.data_agent import build_endurance_context, build_strength_context
from app.config import get_settings
from app.metrics.muscle_mapping import normalize_exercise_name
from app.metrics.muscle_resolver import MuscleMapResolver
from app.parsers.hevy_strava_description import parse_hevy_strava_description
from app.platform.bootstrap import build_database, build_gemini_client, build_redis, build_strava_client
from app.storage.exercise_history import ExerciseHistoryRepo
from app.storage.muscle_map import LearnedMuscleMapRepo
from app.storage.profile import ProfileRepo


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill historical Strava workouts into VayuFit.")
    parser.add_argument("--days", type=int, default=90, help="Number of days back to fetch.")
    args = parser.parse_args()

    settings = get_settings()
    db = build_database(settings)
    redis = build_redis(settings)
    strava = build_strava_client(settings, db, redis)
    history = ExerciseHistoryRepo(db, cache_ttl_days=settings.strava_cache_ttl_days)
    profile = ProfileRepo(db).get()
    gemini = build_gemini_client(settings, redis) if settings.strava_llm_analysis_enabled else None
    resolver = MuscleMapResolver(
        LearnedMuscleMapRepo(db),
        gemini,
        settings.gemini_model_orchestrator if gemini else None,
    )

    after_ts = int((datetime.now(timezone.utc) - timedelta(days=args.days)).timestamp())
    summaries = list(strava.iter_athlete_activities(after=after_ts))
    # Process chronologically so PRs and previous-session comparisons build naturally.
    summaries.sort(key=lambda a: a["start_date"])

    strength_count = 0
    endurance_count = 0
    for summary in summaries:
        activity_id = int(summary["id"])
        activity = strava.get_activity(activity_id)
        sport_type = activity.get("sport_type") or activity.get("type")
        start_time = datetime.fromisoformat(activity["start_date"].replace("Z", "+00:00"))

        if sport_type == "WeightTraining":
            parsed = parse_hevy_strava_description(
                activity.get("description") or "",
                activity.get("name", "Workout"),
            )
            prev_map = {}
            bests_map = {}
            for ex in parsed.exercises:
                key = normalize_exercise_name(ex.exercise_name)
                prev = history.get_previous_occurrence(key, before=start_time)
                if prev:
                    prev_map[key] = prev
                bests_map[key] = history.get_exercise_bests(key, exclude_activity_id=activity_id)
            ctx = build_strength_context(
                activity,
                previous_occurrences=prev_map,
                exercise_bests=bests_map,
                session_bests=history.get_session_bests(exclude_activity_id=activity_id),
                resolver=resolver,
            )
            history.record_strength_session(activity_raw_json=activity, context=ctx)
            strength_count += 1
        else:
            streams = strava.get_activity_streams(
                activity_id,
                ["time", "heartrate", "distance", "altitude", "velocity_smooth", "cadence", "grade_smooth", "moving"],
            )
            laps = strava.get_activity_laps(activity_id)
            window = history.get_endurance_load_window(before=start_time, exclude_activity_id=activity_id)
            ectx = build_endurance_context(
                activity,
                streams,
                laps,
                profile=profile,
                median_28d_distance_m=window["median_28d_distance_m"],
                acute_7d_load=float(window["acute_7d_load"] or 0.0),
                chronic_28d_load=float(window["chronic_28d_load"] or 0.0),
            )
            history.record_endurance_session(activity_raw_json=activity, context=ectx)
            endurance_count += 1

    print(f"Backfill complete: {strength_count} strength, {endurance_count} endurance sessions.")


if __name__ == "__main__":
    main()
