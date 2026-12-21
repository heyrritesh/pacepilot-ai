"""Pure-Python strength training metrics engine (zero LLM calls)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Protocol

from app.metrics.muscle_mapping import (
    LOWER_GROUPS,
    PULL_GROUPS,
    PUSH_GROUPS,
    UPPER_GROUPS,
    muscle_groups_for,
    normalize_exercise_name,
)
from app.models.enums import RecordType, RepRange, SetType
from app.models.history import ExerciseBests, PreviousOccurrence, SessionBests
from app.models.parsed import RawParsedExercise, RawParsedSet, RawParsedWorkout
from app.models.workout import (
    ExerciseComparison,
    ExercisePerformance,
    MuscleGroupVolume,
    PersonalRecord,
    SetRecord,
    StrengthWorkoutContext,
)

_E1RM_MAX_REPS = 12
_DISAGREEMENT_THRESHOLD_PCT = 5.0
_FATIGUE_EXCESSIVE_PCT = 30.0
_FATIGUE_TOO_LIGHT_PCT = 10.0
_WEIGHT_TOLERANCE_KG = 0.01

_UNILATERAL_MARKERS = (
    "single arm",
    "single-arm",
    "single leg",
    "single-leg",
    "one arm",
    "one-arm",
    "unilateral",
)


class MuscleResolver(Protocol):
    def __call__(self, exercise_name: str) -> tuple[dict[str, float], bool]: ...


def is_bilateral_dumbbell(exercise_name: str) -> bool:
    """True for two-handed dumbbell lifts where trackers log single-dumbbell weight."""
    lowered = exercise_name.lower()
    if "dumbbell" not in lowered:
        return False
    return not any(marker in lowered for marker in _UNILATERAL_MARKERS)


def epley_e1rm(weight_kg: float, reps: int) -> float | None:
    if reps <= 0 or reps > _E1RM_MAX_REPS:
        return None
    return weight_kg * (1.0 + reps / 30.0)


def brzycki_e1rm(weight_kg: float, reps: int) -> float | None:
    if reps <= 0 or reps > _E1RM_MAX_REPS or reps == 37:
        return None
    return weight_kg * 36.0 / (37.0 - reps)


def classify_rep_range(reps: int) -> RepRange:
    if reps <= 5:
        return RepRange.STRENGTH
    if reps <= 12:
        return RepRange.HYPERTROPHY
    return RepRange.ENDURANCE


def build_set_record(raw: RawParsedSet, set_index: int) -> SetRecord:
    epley = epley_e1rm(raw.weight_kg, raw.reps)
    brzycki = brzycki_e1rm(raw.weight_kg, raw.reps)
    disagreement = False
    if epley is not None and brzycki is not None and epley > 0:
        disagreement = abs(epley - brzycki) / epley * 100.0 > _DISAGREEMENT_THRESHOLD_PCT
    return SetRecord(
        set_index=set_index,
        weight_kg=raw.weight_kg,
        reps=raw.reps,
        set_type=raw.set_type,
        e1rm_epley_kg=epley,
        e1rm_brzycki_kg=brzycki,
        e1rm_disagreement=disagreement,
        rep_range=classify_rep_range(raw.reps),
    )


def working_sets(sets: list[SetRecord]) -> list[SetRecord]:
    return [s for s in sets if s.set_type != SetType.WARMUP]


def compute_volume_kg(sets: list[SetRecord], *, bilateral_dumbbell: bool = False) -> float:
    multiplier = 2.0 if bilateral_dumbbell else 1.0
    return sum(s.weight_kg * s.reps * multiplier for s in working_sets(sets))


def compute_fatigue_dropoff_pct(sets: list[SetRecord]) -> float | None:
    """Rep drop-off % from first to last working set when load stays constant."""
    ws = working_sets(sets)
    if len(ws) < 2:
        return None
    first, last = ws[0], ws[-1]
    if abs(first.weight_kg - last.weight_kg) > _WEIGHT_TOLERANCE_KG or first.reps == 0:
        return None
    return (first.reps - last.reps) / first.reps * 100.0


def fatigue_flag(dropoff_pct: float | None) -> str | None:
    if dropoff_pct is None:
        return None
    if dropoff_pct > _FATIGUE_EXCESSIVE_PCT:
        return "excessive"
    if dropoff_pct < _FATIGUE_TOO_LIGHT_PCT:
        return "load_likely_too_light"
    return "normal"


def best_e1rm(sets: list[SetRecord]) -> float | None:
    values = [s.e1rm_epley_kg for s in working_sets(sets) if s.e1rm_epley_kg is not None]
    return max(values) if values else None


def top_set_weight(sets: list[SetRecord]) -> float:
    ws = working_sets(sets)
    return max((s.weight_kg for s in ws), default=0.0)


def _best_reps_at_weight(sets: list[SetRecord], weight_kg: float) -> int:
    matches = [s.reps for s in working_sets(sets) if abs(s.weight_kg - weight_kg) <= _WEIGHT_TOLERANCE_KG]
    return max(matches, default=0)


def _matched_load_note(current: list[SetRecord], previous: list[SetRecord]) -> str | None:
    """Compare best reps achieved at the heaviest shared working weight."""
    prev_best: dict[float, int] = {}
    for s in working_sets(previous):
        w = round(s.weight_kg, 2)
        prev_best[w] = max(prev_best.get(w, 0), s.reps)

    cur_best: dict[float, int] = {}
    for s in working_sets(current):
        w = round(s.weight_kg, 2)
        cur_best[w] = max(cur_best.get(w, 0), s.reps)

    shared = sorted(set(prev_best) & set(cur_best), reverse=True)
    if not shared:
        return None
    w = shared[0]
    return f"last time: {w:g}kg x {prev_best[w]}, today: {w:g}kg x {cur_best[w]}"


def compute_comparison(
    current_sets: list[SetRecord],
    previous: PreviousOccurrence | None,
    now: datetime,
    *,
    bilateral_dumbbell: bool = False,
) -> ExerciseComparison | None:
    if previous is None:
        return None

    prev_records = [build_set_record(s, i) for i, s in enumerate(previous.sets)]
    prev_top = top_set_weight(prev_records)
    prev_e1rm = best_e1rm(prev_records)
    prev_vol = compute_volume_kg(prev_records, bilateral_dumbbell=bilateral_dumbbell)

    cur_top = top_set_weight(current_sets)
    cur_e1rm = best_e1rm(current_sets)
    cur_vol = compute_volume_kg(current_sets, bilateral_dumbbell=bilateral_dumbbell)

    delta_top = cur_top - prev_top
    delta_top_pct = (delta_top / prev_top * 100.0) if prev_top else 0.0
    delta_e1rm = (cur_e1rm or 0.0) - (prev_e1rm or 0.0)
    delta_e1rm_pct = (delta_e1rm / prev_e1rm * 100.0) if prev_e1rm else 0.0
    delta_vol = cur_vol - prev_vol
    delta_vol_pct = (delta_vol / prev_vol * 100.0) if prev_vol else 0.0

    progressive_overload = (
        (
            delta_top > 0
            or (
                abs(delta_top) <= _WEIGHT_TOLERANCE_KG
                and _best_reps_at_weight(current_sets, cur_top) > _best_reps_at_weight(prev_records, prev_top)
            )
        )
        or delta_vol > 0
    )

    return ExerciseComparison(
        previous_date=previous.date,
        days_since_last=(now - previous.date).days,
        delta_top_set_weight_kg=delta_top,
        delta_top_set_weight_pct=delta_top_pct,
        delta_best_e1rm_kg=delta_e1rm,
        delta_best_e1rm_pct=delta_e1rm_pct,
        delta_volume_kg=delta_vol,
        delta_volume_pct=delta_vol_pct,
        matched_load_note=_matched_load_note(current_sets, prev_records),
        progressive_overload=progressive_overload,
    )


def detect_prs(
    exercise_name: str,
    sets: list[SetRecord],
    volume_kg: float,
    bests: ExerciseBests,
    *,
    achieved_at: datetime | None = None,
) -> list[PersonalRecord]:
    stamp = achieved_at or datetime.now(timezone.utc)
    ws = working_sets(sets)
    if not ws:
        return []

    prs: list[PersonalRecord] = []
    top = top_set_weight(sets)
    if bests.heaviest_weight_kg is None or top > bests.heaviest_weight_kg:
        prs.append(
            PersonalRecord(
                exercise_name=exercise_name,
                record_type=RecordType.HEAVIEST_WEIGHT,
                value=top,
                achieved_at=stamp,
            )
        )

    e1rm = best_e1rm(sets)
    if e1rm is not None and (bests.best_e1rm_kg is None or e1rm > bests.best_e1rm_kg):
        prs.append(
            PersonalRecord(
                exercise_name=exercise_name,
                record_type=RecordType.BEST_E1RM,
                value=e1rm,
                achieved_at=stamp,
            )
        )

    for s in ws:
        prior_best_reps = bests.max_reps_at_weight.get(round(s.weight_kg, 2), 0)
        if s.reps > prior_best_reps:
            prs.append(
                PersonalRecord(
                    exercise_name=exercise_name,
                    record_type=RecordType.MOST_REPS_AT_WEIGHT,
                    value=float(s.reps),
                    achieved_at=stamp,
                )
            )
            break

    if bests.highest_exercise_volume_kg is None or volume_kg > bests.highest_exercise_volume_kg:
        prs.append(
            PersonalRecord(
                exercise_name=exercise_name,
                record_type=RecordType.HIGHEST_EXERCISE_VOLUME,
                value=volume_kg,
                achieved_at=stamp,
            )
        )

    return prs


def detect_session_pr(
    total_volume_kg: float,
    bests: SessionBests,
    *,
    achieved_at: datetime | None = None,
) -> PersonalRecord | None:
    if total_volume_kg <= 0:
        return None
    if bests.highest_session_volume_kg is None or total_volume_kg > bests.highest_session_volume_kg:
        return PersonalRecord(
            exercise_name="__session__",
            record_type=RecordType.HIGHEST_SESSION_VOLUME,
            value=total_volume_kg,
            achieved_at=achieved_at or datetime.now(timezone.utc),
        )
    return None


def build_exercise_performance(
    raw: RawParsedExercise,
    previous: PreviousOccurrence | None,
    bests: ExerciseBests,
    now: datetime,
) -> tuple[ExercisePerformance, list[PersonalRecord]]:
    sets = [build_set_record(s, i) for i, s in enumerate(raw.sets)]
    ws = working_sets(sets)
    bilateral = is_bilateral_dumbbell(raw.exercise_name)
    volume = compute_volume_kg(sets, bilateral_dumbbell=bilateral)

    perf = ExercisePerformance(
        exercise_name=raw.exercise_name,
        exercise_template_key=normalize_exercise_name(raw.exercise_name),
        sets=sets,
        working_set_count=len(ws),
        total_reps=sum(s.reps for s in ws),
        volume_kg=volume,
        top_set_weight_kg=top_set_weight(sets),
        best_e1rm_kg=best_e1rm(sets),
        fatigue_dropoff_pct=compute_fatigue_dropoff_pct(sets),
        comparison=compute_comparison(sets, previous, now, bilateral_dumbbell=bilateral),
    )
    prs = detect_prs(raw.exercise_name, sets, volume, bests, achieved_at=now)
    return perf, prs


def compute_muscle_group_volumes(
    exercises: list[ExercisePerformance],
    resolver: MuscleResolver | None = None,
) -> tuple[list[MuscleGroupVolume], list[str]]:
    lookup = resolver or muscle_groups_for
    totals: dict[str, float] = {}
    sets_totals: dict[str, float] = {}
    warnings: list[str] = []

    for ex in exercises:
        weights, found = lookup(ex.exercise_name)
        if not found:
            warnings.append(
                f"No muscle-group mapping for '{ex.exercise_name}' — excluded from muscle-group volume."
            )
            continue
        for group, weight in weights.items():
            totals[group] = totals.get(group, 0.0) + ex.volume_kg * weight
            sets_totals[group] = sets_totals.get(group, 0.0) + ex.working_set_count * weight

    result = [
        MuscleGroupVolume(muscle_group=group, volume_kg=vol, working_sets=sets_totals.get(group, 0.0))
        for group, vol in sorted(totals.items(), key=lambda kv: -kv[1])
    ]
    return result, warnings


def compute_push_pull_ratio(muscle_volumes: list[MuscleGroupVolume]) -> float | None:
    push = sum(m.volume_kg for m in muscle_volumes if m.muscle_group in PUSH_GROUPS)
    pull = sum(m.volume_kg for m in muscle_volumes if m.muscle_group in PULL_GROUPS)
    return (push / pull) if pull > 0 else None


def compute_upper_lower_ratio(muscle_volumes: list[MuscleGroupVolume]) -> float | None:
    upper = sum(m.volume_kg for m in muscle_volumes if m.muscle_group in UPPER_GROUPS)
    lower = sum(m.volume_kg for m in muscle_volumes if m.muscle_group in LOWER_GROUPS)
    return (upper / lower) if lower > 0 else None


def build_strength_workout_context(
    raw: RawParsedWorkout,
    strava_activity_id: int,
    start_time: datetime,
    duration_s: int,
    previous_occurrences: dict[str, PreviousOccurrence],
    exercise_bests: dict[str, ExerciseBests],
    session_bests: SessionBests,
    resolver: MuscleResolver | None = None,
) -> StrengthWorkoutContext:
    exercises: list[ExercisePerformance] = []
    all_prs: list[PersonalRecord] = []

    for raw_ex in raw.exercises:
        key = normalize_exercise_name(raw_ex.exercise_name)
        perf, prs = build_exercise_performance(
            raw_ex,
            previous_occurrences.get(key),
            exercise_bests.get(key, ExerciseBests()),
            start_time,
        )
        exercises.append(perf)
        all_prs.extend(prs)

    total_volume = sum(e.volume_kg for e in exercises)
    working_set_count = sum(e.working_set_count for e in exercises)
    total_reps = sum(e.total_reps for e in exercises)
    working_minutes = duration_s / 60.0 if duration_s else 0.0
    density = (total_volume / working_minutes) if working_minutes > 0 else 0.0

    muscle_volumes, mv_warnings = compute_muscle_group_volumes(exercises, resolver)

    session_pr = detect_session_pr(total_volume, session_bests, achieved_at=start_time)
    if session_pr is not None:
        all_prs.append(session_pr)

    all_sets = [s for e in exercises for s in e.sets]
    rpe_vals = [s.rpe for s in all_sets if s.rpe is not None]
    rest_vals = [s.rest_seconds for s in all_sets if s.rest_seconds is not None]

    return StrengthWorkoutContext(
        strava_activity_id=strava_activity_id,
        title=raw.title,
        start_time=start_time,
        duration_s=duration_s,
        exercises=exercises,
        total_volume_kg=total_volume,
        working_set_count=working_set_count,
        total_reps=total_reps,
        density_kg_per_min=density,
        push_pull_ratio=compute_push_pull_ratio(muscle_volumes),
        upper_lower_ratio=compute_upper_lower_ratio(muscle_volumes),
        avg_rpe=(sum(rpe_vals) / len(rpe_vals)) if rpe_vals else None,
        avg_rest_seconds=(sum(rest_vals) / len(rest_vals)) if rest_vals else None,
        volume_by_muscle_group=muscle_volumes,
        personal_records=all_prs,
        parser_warnings=raw.parser_warnings + mv_warnings,
    )
