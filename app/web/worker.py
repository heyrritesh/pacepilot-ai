"""Worker entrypoint (`/api/worker`) — executes briefings, commands, charts, and chat turns."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from typing import Any, Protocol

from app.agents.chart_agent import ChartAgent
from app.agents.conversation import ConversationAgent
from app.agents.data_agent import build_endurance_context, build_strength_context
from app.agents.endurance_analyst import EnduranceAnalystAgent, deterministic_endurance_analysis
from app.agents.orchestrator import OrchestratorAgent
from app.agents.strength_analyst import StrengthAnalystAgent, deterministic_strength_analysis
from app.charts import endurance as endurance_charts
from app.charts import strength as strength_charts
from app.memory.session import SessionManager, contains_pronoun, soft_confirmation_prefix
from app.metrics.muscle_mapping import normalize_exercise_name
from app.models.agent_io import OrchestratorOutput
from app.models.enums import FocusType
from app.models.session import EntityRef, FocusRef, LastChart, Turn
from app.models.workout import EnduranceWorkoutContext, StrengthWorkoutContext
from app.parsers.gpx_tcx import parse_activity_file
from app.parsers.hevy_strava_description import parse_hevy_strava_description
from app.parsers.quick_run import looks_like_strength_workout, parse_quick_run
from app.security.auth import verify_qstash_signature
from app.storage.db import Database
from app.storage.event_log import EventLog
from app.storage.exercise_history import ExerciseHistoryRepo
from app.storage.profile import ProfileRepo
from app.web.cron import compute_weekly_stats
from app.web.types import WebResponse

logger = logging.getLogger(__name__)

BRIEFING_HOOK_KEYBOARD: dict[str, Any] = {
    "inline_keyboard": [
        [
            {"text": "📊 Chart", "callback_data": "chart"},
            {"text": "📈 vs last time", "callback_data": "compare"},
            {"text": "🎯 Next session", "callback_data": "next"},
            {"text": "❓ Ask", "callback_data": "ask"},
        ]
    ]
}


class StravaLike(Protocol):
    def get_activity(self, activity_id: int) -> dict[str, Any]: ...
    def get_activity_streams(
        self, activity_id: int, keys: list[str], resolution: str = "high"
    ) -> dict[str, Any]: ...
    def get_activity_laps(self, activity_id: int) -> list[dict[str, Any]]: ...


class TelegramLike(Protocol):
    def send_markdown(
        self, chat_id: int, markdown: str, reply_markup: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]: ...
    def send_photo(self, chat_id: int, photo: BytesIO, caption_html: str | None = None) -> dict[str, Any]: ...
    def send_chat_action(self, chat_id: int, action: str = "typing") -> None: ...


class TokenStoreLike(Protocol):
    def clear(self) -> None: ...


@dataclass
class WorkerDeps:
    owner_chat_id: int
    training_goal_default: str
    strava: StravaLike | None
    telegram: TelegramLike
    telegram: TelegramLike
    orchestrator: OrchestratorAgent
    strength_analyst: StrengthAnalystAgent
    endurance_analyst: EnduranceAnalystAgent
    chart_agent: ChartAgent
    conversation: ConversationAgent
    session_manager: SessionManager
    profile_repo: ProfileRepo
    exercise_history: ExerciseHistoryRepo
    event_log: EventLog
    muscle_resolver: Any | None = None
    db: Database | None = None
    token_store: TokenStoreLike | None = None
    llm_analysis_enabled: bool = True
    briefing_min_duration_seconds: int = 0
    briefing_min_distance_meters: int = 0
    gemini_usage_fn: Any | None = None
    muscle_map_repo: Any | None = None
    readiness_repo: Any | None = None


def handle_post(
    headers: dict[str, str],
    body: bytes,
    *,
    endpoint_url: str,
    current_signing_key: str,
    next_signing_key: str,
    deps: WorkerDeps,
) -> WebResponse:
    signature = headers.get("Upstash-Signature") or headers.get("upstash-signature")
    if not verify_qstash_signature(
        signature,
        body,
        endpoint_url=endpoint_url,
        current_signing_key=current_signing_key,
        next_signing_key=next_signing_key,
    ):
        return WebResponse.json(401, {"error": "invalid signature"})

    payload = json.loads(body)
    kind = payload.get("kind")
    event_hash = payload.get("event_hash")

    # Deduplicate retried Telegram updates via event_log
    if kind == "telegram_update" and event_hash:
        claimed = deps.event_log.try_claim(
            provider="telegram",
            event_hash=event_hash,
            payload={"update_id": (payload.get("update") or {}).get("update_id")},
        )
        if not claimed:
            return WebResponse.json(200, {"status": "duplicate"})

    try:
        if kind == "strava_activity":
            process_strava_activity(payload, deps)
        elif kind == "strava_deauthorized":
            process_strava_deauthorized(deps)
        elif kind == "telegram_non_owner":
            process_telegram_non_owner(payload, deps)
        elif kind == "telegram_update":
            process_telegram_update(payload["update"], deps)
        else:
            logger.warning("Unknown worker payload kind: %s", kind)
    except Exception:
        logger.exception("Worker failed processing kind=%s", kind)
        if event_hash:
            deps.event_log.mark_failed(event_hash)
        return WebResponse.json(200, {"status": "error_logged"})

    if event_hash:
        deps.event_log.mark_done(event_hash)
    return WebResponse.json(200, {"status": "done"})


# ── Strava Activity Pipeline ──────────────────────────────────────────────────


def _meets_briefing_threshold(activity: dict[str, Any], deps: WorkerDeps) -> bool:
    duration_s = float(activity.get("moving_time") or activity.get("elapsed_time") or 0)
    distance_m = float(activity.get("distance") or 0)
    sport_type = activity.get("sport_type") or activity.get("type")
    if deps.briefing_min_duration_seconds > 0 and duration_s < deps.briefing_min_duration_seconds:
        return False
    if (
        sport_type != "WeightTraining"
        and deps.briefing_min_distance_meters > 0
        and distance_m < deps.briefing_min_distance_meters
    ):
        return False
    return True


def process_strava_activity(payload: dict[str, Any], deps: WorkerDeps) -> None:
    if payload.get("aspect_type") == "delete":
        return
    if deps.strava is None:
        logger.warning("Received strava_activity event while Strava integration is disabled.")
        return

    activity = deps.strava.get_activity(int(payload["object_id"]))
    if not _meets_briefing_threshold(activity, deps):
        logger.info("Skipping briefing for activity %s (below configured threshold).", activity.get("id"))
        return

    sport_type = activity.get("sport_type") or activity.get("type")
    if sport_type == "WeightTraining":
        _run_strength_briefing(activity, deps)
    else:
        _run_endurance_briefing(activity, deps)


def _run_strength_briefing(activity: dict[str, Any], deps: WorkerDeps) -> None:
    activity_id = int(activity["id"])
    start_time = datetime.fromisoformat(activity["start_date"].replace("Z", "+00:00"))
    parsed = parse_hevy_strava_description(activity.get("description") or "", activity.get("name", "Workout"))

    previous_occurrences = {}
    exercise_bests = {}
    for ex in parsed.exercises:
        key = normalize_exercise_name(ex.exercise_name)
        prev = deps.exercise_history.get_previous_occurrence(key, before=start_time)
        if prev:
            previous_occurrences[key] = prev
        exercise_bests[key] = deps.exercise_history.get_exercise_bests(key, exclude_activity_id=activity_id)
    session_bests = deps.exercise_history.get_session_bests(exclude_activity_id=activity_id)

    context = build_strength_context(
        activity,
        previous_occurrences=previous_occurrences,
        exercise_bests=exercise_bests,
        session_bests=session_bests,
        resolver=deps.muscle_resolver,
    )
    deps.exercise_history.record_strength_session(activity_raw_json=activity, context=context)

    profile = deps.profile_repo.get()
    if deps.llm_analysis_enabled:
        analysis = deps.strength_analyst.analyze(
            context=context,
            recent_history_json="[]",
            raw_activity_text=activity.get("description") or "",
            training_goal=profile.training_goal,
        )
    else:
        analysis = deterministic_strength_analysis(context)

    chart_bytes = (
        strength_charts.s01_volume_by_muscle(context.volume_by_muscle_group)
        if context.volume_by_muscle_group
        else None
    )
    analysis_text = _format_analysis_sections(
        analysis.what_went_well,
        analysis.what_to_improve,
        analysis.next_session,
        analysis.watch_out,
    )
    message_ids = _send_briefing_burst(
        deps,
        headline=f"⚡ {analysis.headline}",
        breakdown=_format_strength_breakdown(context),
        chart=chart_bytes,
        chart_caption="Volume by muscle group",
        analysis=analysis_text,
        focus=FocusRef(
            type=FocusType.WORKOUT,
            ref=str(context.strava_activity_id),
            label=context.title,
            set_at=start_time.timestamp(),
            set_by="briefing",
        ),
    )
    _persist_briefing(deps, context.strava_activity_id, message_ids, analysis_text)


def _run_endurance_briefing(
    activity: dict[str, Any],
    deps: WorkerDeps,
    *,
    streams_override: dict[str, Any] | None = None,
    laps_override: list[dict[str, Any]] | None = None,
) -> None:
    activity_id = int(activity["id"])
    start_time = datetime.fromisoformat(activity["start_date"].replace("Z", "+00:00"))
    if streams_override is not None:
        streams = streams_override
    elif deps.strava is not None:
        streams = deps.strava.get_activity_streams(
            activity_id,
            ["time", "heartrate", "distance", "altitude", "velocity_smooth", "cadence", "grade_smooth", "moving"],
        )
    else:
        streams = {}
    if laps_override is not None:
        laps = laps_override
    elif deps.strava is not None:
        laps = deps.strava.get_activity_laps(activity_id)
    else:
        laps = []
    profile = deps.profile_repo.get()

    load_window = _safe_load_window(deps, before=start_time, exclude_activity_id=activity_id)
    context = build_endurance_context(
        activity,
        streams,
        laps,
        profile=profile,
        median_28d_distance_m=load_window["median_28d_distance_m"],
        acute_7d_load=float(load_window["acute_7d_load"] or 0.0),
        chronic_28d_load=float(load_window["chronic_28d_load"] or 0.0),
    )
    deps.exercise_history.record_endurance_session(activity_raw_json=activity, context=context)

    if deps.llm_analysis_enabled:
        analysis = deps.endurance_analyst.analyze(
            context=context,
            recent_history_json=json.dumps(load_window),
            raw_activity_text=activity.get("description") or "",
            training_goal=profile.training_goal,
        )
    else:
        analysis = deterministic_endurance_analysis(context)

    chart_bytes = (
        endurance_charts.e01_hr_zone_distribution(context.zone_distribution)
        if context.zone_distribution
        else None
    )
    analysis_text = (
        _format_analysis_sections(analysis.what_went_well, analysis.what_to_improve, analysis.next_session, None)
        + f"\n\n{analysis.load_context}"
    )
    message_ids = _send_briefing_burst(
        deps,
        headline=f"⚡ {analysis.headline}",
        breakdown=_format_endurance_breakdown(context),
        chart=chart_bytes,
        chart_caption="Time in HR zone",
        analysis=analysis_text,
        focus=FocusRef(
            type=FocusType.ACTIVITY,
            ref=str(context.strava_activity_id),
            label=f"{context.sport_type} — {start_time:%d %b}",
            set_at=start_time.timestamp(),
            set_by="briefing",
        ),
    )
    _persist_briefing(deps, context.strava_activity_id, message_ids, analysis_text)


def _safe_load_window(
    deps: WorkerDeps,
    *,
    before: datetime,
    exclude_activity_id: int,
) -> dict[str, float | None]:
    getter = getattr(deps.exercise_history, "get_endurance_load_window", None)
    if callable(getter):
        try:
            return getter(before=before, exclude_activity_id=exclude_activity_id)
        except Exception:
            logger.exception("Failed to query endurance load window; using zeros.")
    return {"acute_7d_load": 0.0, "chronic_28d_load": 0.0, "median_28d_distance_m": None}


def _persist_briefing(
    deps: WorkerDeps,
    activity_id: int,
    message_ids: list[int],
    analysis_text: str,
) -> None:
    recorder = getattr(deps.exercise_history, "record_briefing", None)
    if callable(recorder):
        try:
            recorder(source_id=activity_id, message_ids=message_ids, analysis_text=analysis_text)
        except Exception:
            logger.exception("Failed persisting briefing record for activity %s.", activity_id)


def _send_briefing_burst(
    deps: WorkerDeps,
    *,
    headline: str,
    breakdown: str,
    chart: BytesIO | None,
    chart_caption: str,
    analysis: str,
    focus: FocusRef,
) -> list[int]:
    chat_id = deps.owner_chat_id
    deps.telegram.send_chat_action(chat_id)
    responses: list[dict[str, Any]] = []
    responses.extend(deps.telegram.send_markdown(chat_id, headline))
    responses.extend(deps.telegram.send_markdown(chat_id, breakdown))
    if chart is not None:
        responses.append(deps.telegram.send_photo(chat_id, chart, caption_html=chart_caption))
    responses.extend(deps.telegram.send_markdown(chat_id, analysis))
    responses.extend(
        deps.telegram.send_markdown(
            chat_id,
            "💬 Ask me anything about this session",
            reply_markup=BRIEFING_HOOK_KEYBOARD,
        )
    )

    message_ids = [
        int(r["result"]["message_id"])
        for r in responses
        if isinstance(r, dict) and isinstance(r.get("result"), dict) and "message_id" in r["result"]
    ]

    state, _ = deps.session_manager.get_or_create(chat_id, fallback_focus=focus)
    state.set_focus(focus)
    state.mode = "conversation"
    deps.session_manager.save(state)
    return message_ids


def _format_analysis_sections(
    went_well: list[str],
    to_improve: list[str],
    next_session: str,
    watch_out: str | None,
) -> str:
    lines = ["**What went well**"]
    lines += [f"- {item}" for item in went_well]
    lines.append("\n**What to improve**")
    lines += [f"- {item}" for item in to_improve]
    lines.append(f"\n**Next session**\n{next_session}")
    if watch_out:
        lines.append(f"\n**Watch out**\n{watch_out}")
    return "\n".join(lines)


def _format_strength_breakdown(context: StrengthWorkoutContext) -> str:
    lines = [
        f"**{context.title}**",
        f"Total volume: {context.total_volume_kg:.0f}kg over {context.working_set_count} working sets",
    ]
    for ex in context.exercises:
        lines.append(f"- {ex.exercise_name}: {ex.working_set_count} sets, top set {ex.top_set_weight_kg:g}kg")
    return "\n".join(lines)


def _format_endurance_breakdown(context: EnduranceWorkoutContext) -> str:
    return (
        f"**{context.sport_type}** — {context.distance_m / 1000:.2f}km in {context.moving_time_s / 60:.0f} min\n"
        f"Classification: {context.classification.value} (confidence {context.classification_confidence:.0%})"
    )


# ── Deauthorization & Non-Owner Handling ──────────────────────────────────────


def process_strava_deauthorized(deps: WorkerDeps) -> None:
    if deps.token_store is not None:
        try:
            deps.token_store.clear()
        except Exception:
            logger.exception("Failed clearing stored Strava tokens after deauthorization.")
    deps.telegram.send_markdown(
        deps.owner_chat_id,
        "⚠️ Strava revoked VayuFit's authorization. Stored tokens have been cleared — run "
        "`scripts/bootstrap_oauth.py` to reconnect.",
    )


def process_telegram_non_owner(payload: dict[str, Any], deps: WorkerDeps) -> None:
    deps.telegram.send_markdown(payload["chat_id"], "This VayuFit bot is private.")


# ── Telegram Commands & Conversation ──────────────────────────────────────────


def process_telegram_update(update: dict[str, Any], deps: WorkerDeps) -> None:
    raw_msg = update.get("message")
    message = raw_msg or (update.get("callback_query") or {}).get("message")
    if message is None:
        return
    chat_id = int(message["chat"]["id"])
    document = (raw_msg or {}).get("document")
    text = (raw_msg or {}).get("text", "") or ""
    callback_data = (update.get("callback_query") or {}).get("data")

    if document:
        _handle_document_upload(document, chat_id, deps, update_id=update.get("update_id"))
        return
    if text.startswith("/"):
        _handle_command(text, chat_id, deps)
        return
    if callback_data:
        _handle_callback(callback_data, chat_id, deps)
        return

    # Direct Strava-free ingestion: pasted Hevy workout or 1-line run/walk/ride log.
    if looks_like_strength_workout(text):
        _handle_pasted_strength_workout(text, chat_id, deps, update_id=update.get("update_id"))
        return

    quick_run = parse_quick_run(text, activity_id=_synthetic_activity_id(update.get("update_id")))
    if quick_run is not None:
        activity, streams, laps = quick_run
        _run_endurance_briefing(activity, deps, streams_override=streams, laps_override=laps)
        return

    _handle_conversation_turn(text, chat_id, deps)


def _synthetic_activity_id(update_id: Any = None) -> int:
    if update_id is not None:
        return 9_000_000_000 + int(update_id)
    return int(datetime.now(timezone.utc).timestamp() * 1000)


def _handle_pasted_strength_workout(
    text: str,
    chat_id: int,
    deps: WorkerDeps,
    *,
    update_id: Any = None,
) -> None:
    first_line = next((line.strip() for line in text.splitlines() if line.strip() and "hevy" not in line.lower()), "Strength Session")
    title = first_line[:60] if not looks_like_strength_workout(first_line) else "Strength Session"
    now = datetime.now(timezone.utc)
    activity = {
        "id": _synthetic_activity_id(update_id),
        "name": title,
        "sport_type": "WeightTraining",
        "type": "WeightTraining",
        "start_date": now.isoformat().replace("+00:00", "Z"),
        "elapsed_time": 3600,
        "moving_time": 3600,
        "description": text,
        "source": "telegram_paste",
    }
    _run_strength_briefing(activity, deps)


def _handle_document_upload(
    document: dict[str, Any],
    chat_id: int,
    deps: WorkerDeps,
    *,
    update_id: Any = None,
) -> None:
    filename = str(document.get("file_name") or "")
    if not filename.lower().endswith((".gpx", ".tcx")):
        deps.telegram.send_markdown(
            chat_id,
            "Unsupported file type. Send a `.gpx` or `.tcx` workout export, paste a Hevy workout, or type e.g. `Run 5 km in 28 min`.",
        )
        return
    get_path = getattr(deps.telegram, "get_file_path", None)
    download = getattr(deps.telegram, "download_file", None)
    if not callable(get_path) or not callable(download):
        deps.telegram.send_markdown(chat_id, "File download is unavailable in this environment.")
        return
    try:
        file_path = get_path(str(document["file_id"]))
        raw_bytes = download(file_path)
        activity, streams, laps = parse_activity_file(
            raw_bytes,
            filename,
            activity_id=_synthetic_activity_id(update_id),
        )
    except Exception as exc:
        logger.exception("Failed parsing uploaded workout file %s.", filename)
        deps.telegram.send_markdown(chat_id, f"Could not parse `{filename}`: {exc}")
        return
    _run_endurance_briefing(activity, deps, streams_override=streams, laps_override=laps)


def _handle_command(text: str, chat_id: int, deps: WorkerDeps) -> None:
    parts = text.strip().split(maxsplit=1)
    command = parts[0].split("@", maxsplit=1)[0].lower()
    args = parts[1].strip() if len(parts) > 1 else ""

    if command == "/start":
        deps.telegram.send_markdown(
            chat_id,
            "👋 I'm **VayuFit** (Strava-free mode ready).\n\n"
            "How to log workouts right here:\n"
            "- **Lift:** Paste your Hevy workout text (or `Bench Press` / `80 kg x 8`)\n"
            "- **Run/Walk:** Type e.g. `Run 5.2 km in 29 min` (optional `avg hr 152`)\n"
            "- **GPS File:** Send a `.gpx` or `.tcx` file as a document\n\n"
            "After each briefing, ask me anything about it for 30 minutes. Try `/help` for commands.",
        )
    elif command == "/help":
        deps.telegram.send_markdown(
            chat_id,
            "**VayuFit Commands**\n"
            "- Paste a workout / send `.gpx` or `.tcx` / type `Run 5 km in 28 min`\n"
            "- `/last` — re-analyze your most recent workout\n"
            "- `/week` — trailing 7-day volume, distance, and sessions\n"
            "- `/pr` — recent personal records\n"
            "- `/chart [exercise]` — render a progress chart\n"
            "- `/compare` — compare your latest session to last time\n"
            "- `/profile [goal <text>]` — view profile or update your training goal\n"
            "- `/muscles [exercise = primary | secondary]` — view or override learned muscle mappings\n"
            "- `/forget` — clear current conversation memory\n"
            "- `/debug` — recent event log and API call usage",
        )
    elif command == "/muscles":
        _handle_muscles_command(args, chat_id, deps)
    elif command == "/last":
        _handle_last_command(chat_id, deps)
    elif command == "/week":
        _handle_week_command(chat_id, deps)
    elif command == "/pr":
        _handle_pr_command(chat_id, deps)
    elif command == "/chart":
        _handle_chart_command(args, chat_id, deps)
    elif command == "/compare":
        _handle_conversation_turn("Compare this session to last time.", chat_id, deps)
    elif command == "/profile":
        _handle_profile_command(args, chat_id, deps)
    elif command == "/forget":
        deps.session_manager.forget(chat_id)
        deps.telegram.send_markdown(chat_id, "Cleared. Fresh start.")
    elif command == "/debug":
        _handle_debug_command(chat_id, deps)
    else:
        deps.telegram.send_markdown(chat_id, "Unknown command. Try `/help`.")


def _handle_last_command(chat_id: int, deps: WorkerDeps) -> None:
    activity_id = deps.exercise_history.get_most_recent_activity_id()
    if activity_id is None:
        deps.telegram.send_markdown(
            chat_id,
            "Nothing logged yet — paste a lifting workout, type `Run 5 km in 28 min`, or send a `.gpx`/`.tcx` file.",
        )
        return
    activity = None
    get_raw = getattr(deps.exercise_history, "get_activity_raw", None)
    if callable(get_raw):
        activity = get_raw(activity_id)
    if (not activity or not activity.get("start_date")) and deps.strava is not None:
        activity = deps.strava.get_activity(activity_id)
    if not activity or not activity.get("start_date"):
        deps.telegram.send_markdown(chat_id, "Latest workout payload has expired or is unavailable.")
        return
    sport_type = activity.get("sport_type") or activity.get("type")
    if sport_type == "WeightTraining":
        _run_strength_briefing(activity, deps)
    else:
        _run_endurance_briefing(activity, deps)


def _handle_week_command(chat_id: int, deps: WorkerDeps) -> None:
    if deps.db is None:
        deps.telegram.send_markdown(chat_id, "Weekly summary is unavailable without a database connection.")
        return
    stats = compute_weekly_stats(deps.db)
    deps.telegram.send_markdown(
        chat_id,
        "**Trailing 7 Days**\n"
        f"- Lifting volume: {stats['total_volume_kg']:.0f} kg\n"
        f"- Endurance distance: {stats['total_distance_km']:.1f} km\n"
        f"- Sessions logged: {stats['session_count']}",
    )


def _handle_pr_command(chat_id: int, deps: WorkerDeps) -> None:
    getter = getattr(deps.exercise_history, "get_recent_prs", None)
    if not callable(getter):
        deps.telegram.send_markdown(chat_id, "PR lookup is unavailable in this environment.")
        return
    prs = getter(limit=10)
    if not prs:
        deps.telegram.send_markdown(chat_id, "No personal records recorded yet.")
        return
    lines = ["**Recent Personal Records**"]
    for pr in prs:
        label = pr["exercise_key"].replace("_", " ").title() if pr["exercise_key"] != "__session__" else "Session Total"
        lines.append(f"- {label} (`{pr['record_type']}`): **{pr['value']:.1f}**")
    deps.telegram.send_markdown(chat_id, "\n".join(lines))


def _handle_chart_command(args: str, chat_id: int, deps: WorkerDeps) -> None:
    if args:
        _render_and_send_exercise_chart(args, chat_id, deps)
        return
    trend_fn = getattr(deps.exercise_history, "get_volume_trend", None)
    if callable(trend_fn):
        points = trend_fn(limit=16)
        if points:
            photo = strength_charts.s02_volume_trend(points)
            deps.telegram.send_photo(chat_id, photo, caption_html="Recent session volume trend")
            return
    deps.telegram.send_markdown(chat_id, "Pass an exercise name (e.g. `/chart Bench Press`) or ask naturally.")


def _handle_muscles_command(args: str, chat_id: int, deps: WorkerDeps) -> None:
    from app.metrics.muscle_resolver import ALLOWED_GROUPS

    repo = deps.muscle_map_repo
    if repo is None:
        deps.telegram.send_markdown(chat_id, "Muscle-map repository is unavailable in this environment.")
        return

    if not args:
        rows = repo.all()
        if not rows:
            deps.telegram.send_markdown(
                chat_id,
                "No LLM-learned muscle mappings yet.\n"
                "Override syntax: `/muscles Bench Press = chest | triceps, shoulders`",
            )
            return
        lines = ["**Learned Exercise Muscle Mappings**"]
        for _key, display, primary, secondary, source in rows[:25]:
            sec = f" | secondary: {', '.join(secondary)}" if secondary else ""
            lines.append(f"- {display} (`{source}`): **{', '.join(primary)}**{sec}")
        lines.append("\nOverride: `/muscles <name> = <primary1,primary2> | <secondary1,secondary2>`")
        deps.telegram.send_markdown(chat_id, "\n".join(lines))
        return

    if "=" not in args:
        deps.telegram.send_markdown(
            chat_id,
            "Usage: `/muscles <exercise> = <primary1,primary2> | <secondary1,secondary2>`\n"
            f"Allowed groups: `{', '.join(sorted(ALLOWED_GROUPS))}`",
        )
        return

    name_part, groups_part = args.split("=", maxsplit=1)
    display_name = name_part.strip()
    prim_raw, sec_raw = (groups_part.split("|", maxsplit=1) + [""])[:2]
    primary = [g.strip().lower() for g in prim_raw.split(",") if g.strip()]
    secondary = [g.strip().lower() for g in sec_raw.split(",") if g.strip()]

    invalid = [g for g in primary + secondary if g not in ALLOWED_GROUPS]
    if invalid or not display_name or not primary:
        deps.telegram.send_markdown(
            chat_id,
            f"Invalid group(s) or missing primary group. Allowed: `{', '.join(sorted(ALLOWED_GROUPS))}`",
        )
        return

    secondary = [g for g in secondary if g not in primary]
    key = normalize_exercise_name(display_name)
    repo.save(key, display_name, primary, secondary, source="manual")
    deps.telegram.send_markdown(
        chat_id,
        f"Saved manual override for **{display_name}**: primary `{', '.join(primary)}`"
        + (f", secondary `{', '.join(secondary)}`" if secondary else "")
        + ". Auto-resolve will never overwrite this.",
    )


def _handle_debug_command(chat_id: int, deps: WorkerDeps) -> None:
    lines = ["**VayuFit Diagnostics**"]
    if callable(deps.gemini_usage_fn):
        try:
            used, cap = deps.gemini_usage_fn()
            lines.append(f"- Gemini calls today (UTC): `{used}/{cap}`")
        except Exception:
            lines.append("- Gemini calls today: unavailable")
    recent_fn = getattr(deps.event_log, "list_recent", None)
    if callable(recent_fn):
        try:
            events = recent_fn(limit=5)
            lines.append(f"- Recent events: `{len(events)}`")
            for ev in events:
                lines.append(f"  - {ev['provider']} `{ev['status']}` ({ev['event_hash']})")
        except Exception:
            lines.append("- Recent events: unavailable")
    deps.telegram.send_markdown(chat_id, "\n".join(lines))


def _handle_profile_command(args: str, chat_id: int, deps: WorkerDeps) -> None:
    if not args:
        profile = deps.profile_repo.get()
        deps.telegram.send_markdown(
            chat_id,
            "**Athlete Profile**\n"
            f"- Goal: {profile.training_goal}\n"
            f"- MAX_HR: {profile.max_hr}\n"
            f"- RESTING_HR: {profile.resting_hr}\n"
            f"- LTHR: {profile.lthr}\n"
            f"- Bodyweight: {profile.bodyweight_kg}{profile.weight_unit}\n"
            f"- Units: {profile.weight_unit}/{profile.distance_unit}",
        )
        return

    if args.lower().startswith("goal "):
        new_goal = args[5:].strip()
        if not new_goal:
            deps.telegram.send_markdown(chat_id, "Usage: `/profile goal <your new goal>`")
            return
        deps.profile_repo.update(training_goal=new_goal)
        deps.telegram.send_markdown(
            chat_id,
            f"Updated! Training goal is now: **{new_goal}**.",
        )
        return

    deps.telegram.send_markdown(chat_id, "Usage: `/profile` or `/profile goal <your new goal>`")


def _handle_callback(callback_data: str, chat_id: int, deps: WorkerDeps) -> None:
    deps.session_manager.get_or_create(chat_id)
    if callback_data == "ask":
        deps.telegram.send_markdown(chat_id, "Go ahead — ask anything about your workout.")
        return
    if callback_data == "chart":
        _handle_chart_command("", chat_id, deps)
        return
    _handle_conversation_turn(f"[{callback_data}]", chat_id, deps)


def _fetch_data_for_turn(route: OrchestratorOutput, deps: WorkerDeps) -> dict[str, Any]:
    if "none" in route.needs_data or route.target_entity is None:
        return {}

    target = route.target_entity
    if target.type == "exercise":
        key = normalize_exercise_name(target.ref)
        bests = deps.exercise_history.get_exercise_bests(key)
        previous = deps.exercise_history.get_previous_occurrence(key, before=datetime.now(timezone.utc))
        found = bool(
            previous or bests.heaviest_weight_kg or bests.best_e1rm_kg or bests.highest_exercise_volume_kg
        )
        return {
            "exercise": target.ref,
            "found_in_history": found,
            "bests": bests.model_dump(),
            "most_recent_occurrence": previous.model_dump(mode="json") if previous else None,
        }

    if target.type == "period" and deps.db is not None:
        stats = compute_weekly_stats(deps.db)
        return {"period": target.ref or "last_7_days", **stats}

    return {}


def _render_and_send_exercise_chart(exercise_name: str, chat_id: int, deps: WorkerDeps, caption: str = "") -> bool:
    series_fn = getattr(deps.exercise_history, "get_exercise_e1rm_series", None)
    if not callable(series_fn):
        return False
    key = normalize_exercise_name(exercise_name)
    points = series_fn(key)
    if not points:
        return False
    photo = strength_charts.s03_e1rm_trend(exercise_name, points)
    deps.telegram.send_photo(chat_id, photo, caption_html=caption or f"e1RM trend — {exercise_name}")
    return True


def _maybe_send_conversation_chart(
    *,
    route: OrchestratorOutput,
    fetched_data: dict[str, Any],
    session_context: str,
    user_message: str,
    chat_id: int,
    deps: WorkerDeps,
) -> LastChart | None:
    if not (route.needs_chart or route.route_to == "chart"):
        return None
    try:
        selection = deps.chart_agent.select(
            session_context=session_context,
            available_data_keys_json=json.dumps(list(fetched_data.keys())),
            trigger_reason=user_message,
            default_chart_id="s02_volume_trend",
        )
        params = {p.key: p.value for p in selection.params}
        exercise_name = params.get("exercise") or (
            route.target_entity.ref if route.target_entity and route.target_entity.type == "exercise" else None
        )

        if selection.chart_id == "s03_e1rm_trend" and exercise_name:
            if _render_and_send_exercise_chart(exercise_name, chat_id, deps, selection.caption):
                return LastChart(chart_id=selection.chart_id, params=params)

        trend_fn = getattr(deps.exercise_history, "get_volume_trend", None)
        if selection.chart_id == "s02_volume_trend" and callable(trend_fn):
            points = trend_fn(limit=16)
            if points:
                photo = strength_charts.s02_volume_trend(points)
                deps.telegram.send_photo(chat_id, photo, caption_html=selection.caption or "Volume trend")
                return LastChart(chart_id=selection.chart_id, params=params)
    except Exception:
        logger.exception("Failed to render in-conversation chart.")
    return None


def _handle_conversation_turn(text: str, chat_id: int, deps: WorkerDeps) -> None:
    profile = deps.profile_repo.get()
    state, is_new = deps.session_manager.get_or_create(chat_id)

    prefix = ""
    if is_new and state.focus and contains_pronoun(text):
        prefix = soft_confirmation_prefix(state.focus)

    session_context = state.prompt_context_block()
    route = deps.orchestrator.route(session_context=session_context, user_message=text)

    now_ts = datetime.now(timezone.utc).timestamp()
    for resolved in route.resolved_pronouns:
        state.push_entity(EntityRef(type="resolved", ref=resolved.resolved_to, label=resolved.resolved_to, ts=now_ts))

    fetched_data = _fetch_data_for_turn(route, deps)

    last_chart = _maybe_send_conversation_chart(
        route=route,
        fetched_data=fetched_data,
        session_context=session_context,
        user_message=text,
        chat_id=chat_id,
        deps=deps,
    )
    if last_chart is not None:
        state.last_chart = last_chart

    reply = deps.conversation.reply(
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
    deps.session_manager.save(state)
    deps.telegram.send_markdown(chat_id, f"{prefix}{reply.reply_markdown}" if prefix else reply.reply_markdown)
