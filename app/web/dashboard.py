"""Transport-agnostic REST API handlers for the built-in VayuFit web dashboard."""
from __future__ import annotations

import base64
import json
import logging
from datetime import datetime, timezone
from typing import Any

from app.agents.data_agent import build_endurance_context, build_strength_context
from app.metrics.muscle_mapping import normalize_exercise_name
from app.parsers.gpx_tcx import parse_activity_file
from app.parsers.hevy_strava_description import parse_hevy_strava_description
from app.parsers.quick_run import looks_like_strength_workout, parse_quick_run
from app.security.auth import constant_time_eq
from app.web.dashboard_ui import DASHBOARD_HTML
from app.web.types import WebResponse

logger = logging.getLogger(__name__)


def is_authorized(headers: dict[str, str], expected_password: str | None) -> bool:
    """If `DASHBOARD_PASSWORD` is unset, allow open local access; otherwise check header."""
    if not expected_password:
        return True
    provided = headers.get("X-Dashboard-Key") or headers.get("x-dashboard-key")
    if not provided:
        auth = headers.get("Authorization") or ""
        if auth.startswith("Bearer "):
            provided = auth[7:].strip()
    if not provided:
        return False
    return constant_time_eq(provided, expected_password)


def handle_ui_get() -> WebResponse:
    return WebResponse(
        status=200,
        body=DASHBOARD_HTML.encode("utf-8"),
        content_type="text/html; charset=utf-8",
    )


def handle_api_get(
    path: str,
    query: dict[str, str],
    headers: dict[str, str],
    *,
    dashboard_repo: Any,
    dashboard_password: str | None = None,
) -> WebResponse:
    if not is_authorized(headers, dashboard_password):
        return WebResponse.json(401, {"error": "unauthorized"})

    try:
        if path == "/api/dashboard/overview":
            return WebResponse.json(200, dashboard_repo.get_overview())

        if path == "/api/dashboard/activities":
            limit = min(max(int(query.get("limit", "30")), 1), 100)
            return WebResponse.json(200, {"activities": dashboard_repo.list_activities(limit=limit)})

        if path == "/api/dashboard/activity":
            raw_id = query.get("id")
            if not raw_id:
                return WebResponse.json(400, {"error": "missing id"})
            detail = dashboard_repo.get_activity_detail(int(raw_id))
            if detail is None:
                return WebResponse.json(404, {"error": "activity not found"})
            return WebResponse.json(200, detail)

        if path == "/api/dashboard/prs":
            limit = min(max(int(query.get("limit", "50")), 1), 200)
            return WebResponse.json(200, {"prs": dashboard_repo.list_prs(limit=limit)})

        if path == "/api/dashboard/exercises":
            return WebResponse.json(200, {"exercises": dashboard_repo.list_exercises()})

        if path == "/api/dashboard/charts/volume":
            return WebResponse.json(200, {"points": dashboard_repo.get_volume_trend()})

        if path == "/api/dashboard/charts/e1rm":
            ex = query.get("exercise", "").strip()
            if not ex:
                return WebResponse.json(400, {"error": "missing exercise"})
            return WebResponse.json(
                200,
                {"exercise": ex, "points": dashboard_repo.get_exercise_e1rm_series(normalize_exercise_name(ex))},
            )

        if path == "/api/dashboard/charts/muscles":
            days = min(max(int(query.get("days", "30")), 1), 365)
            return WebResponse.json(200, {"muscles": dashboard_repo.get_muscle_volume_totals(days=days)})

        if path == "/api/dashboard/charts/calendar":
            weeks = min(max(int(query.get("weeks", "12")), 1), 52)
            return WebResponse.json(200, {"days": dashboard_repo.get_activity_calendar(weeks=weeks)})

        return WebResponse.json(404, {"error": "not found"})
    except ValueError as exc:
        return WebResponse.json(400, {"error": str(exc)})
    except Exception:
        logger.exception("Dashboard GET %s failed.", path)
        return WebResponse.json(500, {"error": "internal error"})


def handle_api_post(
    path: str,
    headers: dict[str, str],
    body: bytes,
    *,
    profile_repo: Any,
    exercise_history: Any,
    muscle_resolver: Any | None = None,
    dashboard_password: str | None = None,
) -> WebResponse:
    if not is_authorized(headers, dashboard_password):
        return WebResponse.json(401, {"error": "unauthorized"})

    try:
        payload = json.loads(body or b"{}")
    except (json.JSONDecodeError, TypeError):
        return WebResponse.json(400, {"error": "invalid JSON body"})

    try:
        if path == "/api/dashboard/profile":
            allowed = {"training_goal", "max_hr", "resting_hr", "lthr", "bodyweight_kg", "weight_unit", "distance_unit"}
            updates = {k: v for k, v in payload.items() if k in allowed}
            if "weight_unit" in updates and updates["weight_unit"] not in {"kg", "lbs"}:
                return WebResponse.json(400, {"error": "weight_unit must be 'kg' or 'lbs'"})
            if "distance_unit" in updates and updates["distance_unit"] not in {"km", "mi"}:
                return WebResponse.json(400, {"error": "distance_unit must be 'km' or 'mi'"})
            profile = profile_repo.update(**updates)
            return WebResponse.json(200, {"profile": profile.model_dump()})

        if path == "/api/dashboard/ingest":
            return _handle_ingest(payload, profile_repo=profile_repo, exercise_history=exercise_history, muscle_resolver=muscle_resolver)

        return WebResponse.json(404, {"error": "not found"})
    except ValueError as exc:
        return WebResponse.json(400, {"error": str(exc)})
    except Exception:
        logger.exception("Dashboard POST %s failed.", path)
        return WebResponse.json(500, {"error": "internal error"})


def _handle_ingest(
    payload: dict[str, Any],
    *,
    profile_repo: Any,
    exercise_history: Any,
    muscle_resolver: Any | None,
) -> WebResponse:
    now = datetime.now(timezone.utc)
    activity_id = int(now.timestamp() * 1000)

    # Branch 1: GPX/TCX file upload
    if payload.get("filename") and payload.get("content_base64"):
        raw_bytes = base64.b64decode(payload["content_base64"])
        activity, streams, laps = parse_activity_file(raw_bytes, str(payload["filename"]), activity_id=activity_id)
        return _save_endurance(activity, streams, laps, profile_repo=profile_repo, exercise_history=exercise_history)

    text = str(payload.get("text") or "").strip()
    if not text:
        return WebResponse.json(400, {"error": "Provide either `text` or `filename` + `content_base64`."})

    # Branch 2: Strength workout paste
    if looks_like_strength_workout(text):
        first = next((ln.strip() for ln in text.splitlines() if ln.strip() and "hevy" not in ln.lower()), "Strength Session")
        title = first[:60] if not looks_like_strength_workout(first) else "Strength Session"
        activity = {
            "id": activity_id,
            "name": title,
            "sport_type": "WeightTraining",
            "type": "WeightTraining",
            "start_date": now.isoformat().replace("+00:00", "Z"),
            "elapsed_time": 3600,
            "moving_time": 3600,
            "description": text,
            "source": "web_dashboard",
        }
        parsed = parse_hevy_strava_description(text, title)
        prev_map = {}
        bests_map = {}
        for ex in parsed.exercises:
            key = normalize_exercise_name(ex.exercise_name)
            prev = exercise_history.get_previous_occurrence(key, before=now)
            if prev:
                prev_map[key] = prev
            bests_map[key] = exercise_history.get_exercise_bests(key, exclude_activity_id=activity_id)
        session_bests = exercise_history.get_session_bests(exclude_activity_id=activity_id)
        ctx = build_strength_context(
            activity,
            previous_occurrences=prev_map,
            exercise_bests=bests_map,
            session_bests=session_bests,
            resolver=muscle_resolver,
        )
        exercise_history.record_strength_session(activity_raw_json=activity, context=ctx)
        return WebResponse.json(
            200,
            {
                "id": ctx.strava_activity_id,
                "sport_type": "WeightTraining",
                "title": ctx.title,
                "summary": f"{ctx.total_volume_kg:.0f} kg across {ctx.working_set_count} working sets ({len(ctx.personal_records)} PRs)",
            },
        )

    # Branch 3: 1-line run/walk/ride log
    quick = parse_quick_run(text, activity_id=activity_id, now=now)
    if quick is not None:
        activity, streams, laps = quick
        activity["source"] = "web_dashboard"
        return _save_endurance(activity, streams, laps, profile_repo=profile_repo, exercise_history=exercise_history)

    return WebResponse.json(
        400,
        {"error": "Could not recognize a workout. Paste Hevy sets (e.g. `80 kg x 8`) or a run like `Run 5 km in 28 min`."},
    )


def _save_endurance(
    activity: dict[str, Any],
    streams: dict[str, Any],
    laps: list[dict[str, Any]],
    *,
    profile_repo: Any,
    exercise_history: Any,
) -> WebResponse:
    profile = profile_repo.get()
    start_time = datetime.fromisoformat(activity["start_date"].replace("Z", "+00:00"))
    window = exercise_history.get_endurance_load_window(before=start_time, exclude_activity_id=int(activity["id"]))
    ctx = build_endurance_context(
        activity,
        streams,
        laps,
        profile=profile,
        median_28d_distance_m=window["median_28d_distance_m"],
        acute_7d_load=float(window["acute_7d_load"] or 0.0),
        chronic_28d_load=float(window["chronic_28d_load"] or 0.0),
    )
    exercise_history.record_endurance_session(activity_raw_json=activity, context=ctx)
    return WebResponse.json(
        200,
        {
            "id": ctx.strava_activity_id,
            "sport_type": ctx.sport_type,
            "title": activity.get("name") or ctx.sport_type,
            "summary": f"{ctx.distance_m / 1000:.2f} km in {ctx.moving_time_s / 60:.0f} min ({ctx.classification.value})",
        },
    )
