"""Transport-agnostic REST API handlers for the built-in VayuFit web dashboard."""
from __future__ import annotations

import base64
import csv
import html
import io
import json
import logging
import re
from datetime import date, datetime, timezone
from typing import Any

from app.agents.data_agent import build_endurance_context, build_strength_context
from app.agents.endurance_analyst import deterministic_endurance_analysis
from app.agents.strength_analyst import deterministic_strength_analysis
from app.metrics.muscle_mapping import normalize_exercise_name
from app.metrics.muscle_resolver import ALLOWED_GROUPS
from app.models.enums import FocusType
from app.models.session import EntityRef, FocusRef, Turn
from app.parsers.gpx_tcx import parse_activity_file
from app.parsers.hevy_strava_description import parse_hevy_strava_description
from app.parsers.quick_run import looks_like_strength_workout, parse_quick_run
from app.security.auth import constant_time_eq
from app.web.dashboard_ui import DASHBOARD_HTML
from app.web.types import WebResponse
from app.web.worker import _fetch_data_for_turn, _format_analysis_sections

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


def handle_ui_get(*, bot_username: str | None = None) -> WebResponse:
    clean = re.sub(r"[^A-Za-z0-9_]", "", (bot_username or "").lstrip("@"))
    bot_handle = html.escape(f"@{clean}") if clean else "Telegram bot"
    rendered = DASHBOARD_HTML.replace("__BOT_HANDLE__", bot_handle)
    return WebResponse(
        status=200,
        body=rendered.encode("utf-8"),
        content_type="text/html; charset=utf-8",
    )


def handle_api_get(
    path: str,
    query: dict[str, str],
    headers: dict[str, str],
    *,
    dashboard_repo: Any,
    worker_deps: Any | None = None,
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

        if path == "/api/dashboard/export":
            return _handle_export(dashboard_repo, query.get("format", "json").lower())

        if path == "/api/dashboard/chat/history":
            return _handle_chat_history(worker_deps)

        if path == "/api/dashboard/insights":
            readiness_repo = getattr(worker_deps, "readiness_repo", None)
            latest_r = readiness_repo.latest() if readiness_repo is not None else None
            return WebResponse.json(200, dashboard_repo.get_training_insights(latest_readiness=latest_r))

        if path == "/api/dashboard/charts/analytics":
            days = min(max(int(query.get("days", "30")), 1), 365)
            return WebResponse.json(200, dashboard_repo.get_chart_analytics(days=days))

        if path == "/api/dashboard/muscles":
            return WebResponse.json(
                200,
                {
                    "mappings": dashboard_repo.list_learned_muscles(),
                    "allowed_groups": sorted(ALLOWED_GROUPS),
                },
            )

        if path == "/api/dashboard/readiness":
            readiness_repo = getattr(worker_deps, "readiness_repo", None)
            if readiness_repo is None:
                return WebResponse.json(200, {"entries": []})
            limit = min(max(int(query.get("limit", "30")), 1), 180)
            return WebResponse.json(200, {"entries": readiness_repo.list_recent(limit=limit)})

        return WebResponse.json(404, {"error": "not found"})
    except ValueError as exc:
        return WebResponse.json(400, {"error": str(exc)})
    except Exception:
        logger.exception("Dashboard GET %s failed.", path)
        return WebResponse.json(500, {"error": "internal error"})


def handle_api_delete(
    path: str,
    query: dict[str, str],
    headers: dict[str, str],
    *,
    exercise_history: Any,
    worker_deps: Any | None = None,
    dashboard_password: str | None = None,
) -> WebResponse:
    if not is_authorized(headers, dashboard_password):
        return WebResponse.json(401, {"error": "unauthorized"})

    try:
        if path == "/api/dashboard/activity":
            raw_id = query.get("id")
            if not raw_id:
                return WebResponse.json(400, {"error": "missing id"})
            deleted = exercise_history.delete_activity(int(raw_id))
            if not deleted:
                return WebResponse.json(404, {"error": "activity not found"})
            return WebResponse.json(200, {"deleted": True, "id": int(raw_id)})
        if path == "/api/dashboard/readiness":
            raw_date = query.get("date")
            if not raw_date:
                return WebResponse.json(400, {"error": "missing date"})
            repo = getattr(worker_deps, "readiness_repo", None)
            if repo is None:
                return WebResponse.json(503, {"error": "Readiness repository is unavailable."})
            deleted = repo.delete(date.fromisoformat(raw_date))
            if not deleted:
                return WebResponse.json(404, {"error": "readiness entry not found"})
            return WebResponse.json(200, {"deleted": True, "date": raw_date})
        return WebResponse.json(404, {"error": "not found"})
    except ValueError as exc:
        return WebResponse.json(400, {"error": str(exc)})
    except Exception:
        logger.exception("Dashboard DELETE %s failed.", path)
        return WebResponse.json(500, {"error": "internal error"})


def handle_api_post(
    path: str,
    headers: dict[str, str],
    body: bytes,
    *,
    profile_repo: Any,
    exercise_history: Any,
    muscle_resolver: Any | None = None,
    worker_deps: Any | None = None,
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
            return _handle_ingest(
                payload,
                profile_repo=profile_repo,
                exercise_history=exercise_history,
                muscle_resolver=muscle_resolver,
                worker_deps=worker_deps,
            )

        if path == "/api/dashboard/activity/delete":
            raw_id = payload.get("id")
            if raw_id is None:
                return WebResponse.json(400, {"error": "missing id"})
            deleted = exercise_history.delete_activity(int(raw_id))
            if not deleted:
                return WebResponse.json(404, {"error": "activity not found"})
            return WebResponse.json(200, {"deleted": True, "id": int(raw_id)})

        if path == "/api/dashboard/chat":
            return _handle_chat_message(payload, worker_deps)

        if path == "/api/dashboard/chat/forget":
            return _handle_chat_forget(worker_deps)

        if path == "/api/dashboard/muscles":
            return _handle_muscle_override(payload, worker_deps)

        if path == "/api/dashboard/readiness":
            return _handle_readiness_upsert(payload, profile_repo=profile_repo, worker_deps=worker_deps)

        return WebResponse.json(404, {"error": "not found"})
    except ValueError as exc:
        return WebResponse.json(400, {"error": str(exc)})
    except Exception:
        logger.exception("Dashboard POST %s failed.", path)
        return WebResponse.json(500, {"error": "internal error"})


def _handle_export(dashboard_repo: Any, fmt: str) -> WebResponse:
    data = dashboard_repo.export_all_data()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["record_kind", "activity_id", "date", "title_or_exercise", "set_type_or_metric", "weight_or_value", "reps"])
        for a in data["activities"]:
            writer.writerow(["activity", a["id"], a["start_date"], a["title"], a["sport_type"], a["duration_s"], ""])
        for s in data["sets"]:
            writer.writerow(["set", s["activity_id"], s["start_date"], s["exercise_name"], s["set_type"], s["weight_kg"], s["reps"]])
        for p in data["personal_records"]:
            writer.writerow(["pr", p["activity_id"], p["achieved_at"], p["exercise_key"], p["record_type"], p["value"], ""])
        return WebResponse(
            status=200,
            body=buf.getvalue().encode("utf-8"),
            content_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="vayufit-export-{stamp}.csv"'},
        )
    if fmt == "json":
        return WebResponse(
            status=200,
            body=json.dumps(data, indent=2).encode("utf-8"),
            content_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="vayufit-export-{stamp}.json"'},
        )
    return WebResponse.json(400, {"error": "format must be 'json' or 'csv'"})


def _handle_chat_history(worker_deps: Any | None) -> WebResponse:
    session_mgr = getattr(worker_deps, "session_manager", None)
    owner_chat_id = getattr(worker_deps, "owner_chat_id", None)
    if session_mgr is None or owner_chat_id is None:
        return WebResponse.json(200, {"focus": None, "turns": []})
    state = session_mgr.load(owner_chat_id)
    if state is None:
        return WebResponse.json(200, {"focus": None, "turns": []})
    return WebResponse.json(
        200,
        {
            "focus": state.focus.label if state.focus else None,
            "turns": [{"role": t.role, "text": t.text, "ts": t.ts} for t in state.turns],
        },
    )


def _handle_chat_forget(worker_deps: Any | None) -> WebResponse:
    session_mgr = getattr(worker_deps, "session_manager", None)
    owner_chat_id = getattr(worker_deps, "owner_chat_id", None)
    if session_mgr is not None and owner_chat_id is not None:
        session_mgr.forget(owner_chat_id)
    return WebResponse.json(200, {"cleared": True})


def _handle_muscle_override(payload: dict[str, Any], worker_deps: Any | None) -> WebResponse:
    repo = getattr(worker_deps, "muscle_map_repo", None)
    if repo is None:
        return WebResponse.json(503, {"error": "Muscle-map repository is unavailable."})

    display_name = str(payload.get("display_name") or "").strip()
    primary = [str(g).strip().lower() for g in (payload.get("primary_groups") or []) if str(g).strip()]
    secondary = [str(g).strip().lower() for g in (payload.get("secondary_groups") or []) if str(g).strip()]
    if not display_name or not primary:
        return WebResponse.json(400, {"error": "display_name and at least one primary muscle group are required."})
    invalid = [g for g in primary + secondary if g not in ALLOWED_GROUPS]
    if invalid:
        return WebResponse.json(400, {"error": f"Invalid muscle group(s): {invalid}"})
    secondary = [g for g in secondary if g not in primary]
    key = normalize_exercise_name(display_name)
    repo.save(key, display_name, primary, secondary, source="manual")
    return WebResponse.json(
        200,
        {
            "exercise_key": key,
            "display_name": display_name,
            "primary_groups": primary,
            "secondary_groups": secondary,
            "source": "manual",
        },
    )


def _handle_readiness_upsert(
    payload: dict[str, Any],
    *,
    profile_repo: Any,
    worker_deps: Any | None,
) -> WebResponse:
    repo = getattr(worker_deps, "readiness_repo", None)
    if repo is None:
        return WebResponse.json(503, {"error": "Readiness repository is unavailable."})

    raw_date = str(payload.get("log_date") or "").strip()
    log_date = date.fromisoformat(raw_date) if raw_date else datetime.now(timezone.utc).date()

    def _opt_float(name: str) -> float | None:
        v = payload.get(name)
        return None if v in (None, "") else float(v)

    def _opt_int(name: str) -> int | None:
        v = payload.get(name)
        return None if v in (None, "") else int(v)

    bw = _opt_float("bodyweight_kg")
    sleep = _opt_float("sleep_hours")
    sore = _opt_int("soreness")
    energy = _opt_int("energy")
    if bw is not None and bw <= 0:
        return WebResponse.json(400, {"error": "bodyweight_kg must be positive."})
    if sleep is not None and not (0 <= sleep <= 24):
        return WebResponse.json(400, {"error": "sleep_hours must be between 0 and 24."})
    if sore is not None and not (1 <= sore <= 10):
        return WebResponse.json(400, {"error": "soreness must be between 1 and 10."})
    if energy is not None and not (1 <= energy <= 10):
        return WebResponse.json(400, {"error": "energy must be between 1 and 10."})

    entry = repo.upsert(
        log_date=log_date,
        bodyweight_kg=bw,
        sleep_hours=sleep,
        soreness=sore,
        energy=energy,
        notes=str(payload.get("notes") or "")[:300],
    )
    if bw is not None:
        try:
            profile_repo.update(bodyweight_kg=bw)
        except Exception:
            logger.exception("Could not mirror readiness bodyweight to athlete_profile.")
    return WebResponse.json(200, {"entry": entry})


def _handle_chat_message(payload: dict[str, Any], worker_deps: Any | None) -> WebResponse:
    text = str(payload.get("message") or "").strip()
    if not text:
        return WebResponse.json(400, {"error": "message is required"})

    session_mgr = getattr(worker_deps, "session_manager", None)
    orchestrator = getattr(worker_deps, "orchestrator", None)
    conversation = getattr(worker_deps, "conversation", None)
    profile_repo = getattr(worker_deps, "profile_repo", None)
    owner_chat_id = getattr(worker_deps, "owner_chat_id", None)
    if any(x is None for x in (session_mgr, orchestrator, conversation, profile_repo, owner_chat_id)):
        return WebResponse.json(503, {"error": "AI coaching chat is not wired in this environment."})

    profile = profile_repo.get()
    state, _ = session_mgr.get_or_create(owner_chat_id)
    session_context = state.prompt_context_block()
    route = orchestrator.route(session_context=session_context, user_message=text)

    now_ts = datetime.now(timezone.utc).timestamp()
    for resolved in route.resolved_pronouns:
        state.push_entity(EntityRef(type="resolved", ref=resolved.resolved_to, label=resolved.resolved_to, ts=now_ts))

    fetched_data = _fetch_data_for_turn(route, worker_deps)
    reply = conversation.reply(
        training_goal=profile.training_goal,
        session_context=session_context,
        recent_turns="\n".join(f"{t.role}: {t.text}" for t in state.turns[-6:]),
        fetched_data_json=json.dumps(fetched_data),
        raw_activity_text="",
        user_message=text,
    )

    state.push_turn(Turn(role="user", text=text, ts=now_ts, intent=route.intent))
    state.push_turn(Turn(role="assistant", text=reply.reply_markdown, ts=now_ts))
    if reply.updated_focus and reply.updated_focus.type in {t.value for t in FocusType}:
        state.set_focus(
            FocusRef(
                type=FocusType(reply.updated_focus.type),
                ref=reply.updated_focus.ref,
                label=reply.updated_focus.ref,
                set_at=now_ts,
                set_by="user_mention",
            )
        )
    session_mgr.save(state)
    return WebResponse.json(
        200,
        {
            "reply": reply.reply_markdown,
            "intent": route.intent.value,
            "focus": state.focus.label if state.focus else None,
            "turns": [{"role": t.role, "text": t.text, "ts": t.ts} for t in state.turns],
        },
    )


def _set_focus_after_ingest(worker_deps: Any | None, focus: FocusRef) -> None:
    session_mgr = getattr(worker_deps, "session_manager", None)
    owner_chat_id = getattr(worker_deps, "owner_chat_id", None)
    if session_mgr is None or owner_chat_id is None:
        return
    try:
        state, _ = session_mgr.get_or_create(owner_chat_id, fallback_focus=focus)
        state.set_focus(focus)
        state.mode = "conversation"
        session_mgr.save(state)
    except Exception:
        logger.exception("Failed updating Redis session focus after web ingest.")


def _persist_briefing_safe(exercise_history: Any, source_id: int, analysis_text: str) -> None:
    recorder = getattr(exercise_history, "record_briefing", None)
    if callable(recorder):
        try:
            recorder(source_id=source_id, message_ids=[], analysis_text=analysis_text)
        except Exception:
            logger.exception("Failed persisting web briefing for activity %s.", source_id)


def _handle_ingest(
    payload: dict[str, Any],
    *,
    profile_repo: Any,
    exercise_history: Any,
    muscle_resolver: Any | None,
    worker_deps: Any | None,
) -> WebResponse:
    now = datetime.now(timezone.utc)
    activity_id = int(now.timestamp() * 1000)

    if payload.get("filename") and payload.get("content_base64"):
        raw_bytes = base64.b64decode(payload["content_base64"])
        activity, streams, laps = parse_activity_file(raw_bytes, str(payload["filename"]), activity_id=activity_id)
        return _save_endurance(
            activity,
            streams,
            laps,
            profile_repo=profile_repo,
            exercise_history=exercise_history,
            worker_deps=worker_deps,
        )

    text = str(payload.get("text") or "").strip()
    if not text:
        return WebResponse.json(400, {"error": "Provide either `text` or `filename` + `content_base64`."})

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

        profile = profile_repo.get()
        analyst = getattr(worker_deps, "strength_analyst", None)
        llm_enabled = bool(getattr(worker_deps, "llm_analysis_enabled", False))
        if llm_enabled and analyst is not None:
            analysis = analyst.analyze(
                context=ctx,
                recent_history_json="[]",
                raw_activity_text=text,
                training_goal=profile.training_goal,
            )
        else:
            analysis = deterministic_strength_analysis(ctx)

        analysis_text = f"{analysis.headline}\n\n" + _format_analysis_sections(
            analysis.what_went_well,
            analysis.what_to_improve,
            analysis.next_session,
            analysis.watch_out,
        )
        _persist_briefing_safe(exercise_history, ctx.strava_activity_id, analysis_text)
        _set_focus_after_ingest(
            worker_deps,
            FocusRef(
                type=FocusType.WORKOUT,
                ref=str(ctx.strava_activity_id),
                label=ctx.title,
                set_at=now.timestamp(),
                set_by="briefing",
            ),
        )
        return WebResponse.json(
            200,
            {
                "id": ctx.strava_activity_id,
                "sport_type": "WeightTraining",
                "title": ctx.title,
                "summary": f"{ctx.total_volume_kg:.0f} kg across {ctx.working_set_count} working sets ({len(ctx.personal_records)} PRs)",
                "headline": analysis.headline,
                "analysis_text": analysis_text,
            },
        )

    quick = parse_quick_run(text, activity_id=activity_id, now=now)
    if quick is not None:
        activity, streams, laps = quick
        activity["source"] = "web_dashboard"
        return _save_endurance(
            activity,
            streams,
            laps,
            profile_repo=profile_repo,
            exercise_history=exercise_history,
            worker_deps=worker_deps,
        )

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
    worker_deps: Any | None,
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

    analyst = getattr(worker_deps, "endurance_analyst", None)
    llm_enabled = bool(getattr(worker_deps, "llm_analysis_enabled", False))
    if llm_enabled and analyst is not None:
        analysis = analyst.analyze(
            context=ctx,
            recent_history_json=json.dumps(window),
            raw_activity_text=activity.get("description") or "",
            training_goal=profile.training_goal,
        )
    else:
        analysis = deterministic_endurance_analysis(ctx)

    analysis_text = (
        f"{analysis.headline}\n\n"
        + _format_analysis_sections(analysis.what_went_well, analysis.what_to_improve, analysis.next_session, None)
        + f"\n\n{analysis.load_context}"
    )
    _persist_briefing_safe(exercise_history, ctx.strava_activity_id, analysis_text)
    _set_focus_after_ingest(
        worker_deps,
        FocusRef(
            type=FocusType.ACTIVITY,
            ref=str(ctx.strava_activity_id),
            label=activity.get("name") or ctx.sport_type,
            set_at=start_time.timestamp(),
            set_by="briefing",
        ),
    )
    return WebResponse.json(
        200,
        {
            "id": ctx.strava_activity_id,
            "sport_type": ctx.sport_type,
            "title": activity.get("name") or ctx.sport_type,
            "summary": f"{ctx.distance_m / 1000:.2f} km in {ctx.moving_time_s / 60:.0f} min ({ctx.classification.value})",
            "headline": analysis.headline,
            "analysis_text": analysis_text,
        },
    )
