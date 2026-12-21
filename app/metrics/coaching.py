"""Pure-Python sports-science coaching insights (zero LLM calls).

Provides stalled-lift/deload detection, muscle-group frequency gaps,
next-session weight recommendations, relative strength ratios, push/pull
balance, and rep-range mix summaries.
"""
from __future__ import annotations

from typing import Any

from app.metrics.muscle_mapping import PULL_GROUPS, PUSH_GROUPS
from app.metrics.strength import classify_rep_range

_CORE_MUSCLE_GROUPS = (
    "chest",
    "back",
    "shoulders",
    "quads",
    "hamstrings",
    "glutes",
    "biceps",
    "triceps",
)


def _round_to_plate(weight_kg: float, step: float = 2.5) -> float:
    return round(weight_kg / step) * step


def detect_stalled_lifts(
    series_by_exercise: dict[str, dict[str, Any]],
    *,
    min_sessions: int = 3,
    min_gain_pct: float = 0.5,
) -> list[dict[str, Any]]:
    """Flag exercises whose latest e1RM has not exceeded prior sessions over `min_sessions`."""
    stalled: list[dict[str, Any]] = []
    for key, info in series_by_exercise.items():
        points = info.get("points") or []
        if len(points) < min_sessions:
            continue
        window = points[-min_sessions:]
        e1rms = [float(p["e1rm_kg"]) for p in window]
        baseline = e1rms[0]
        best_after = max(e1rms[1:])
        pct_change = ((best_after - baseline) / baseline * 100.0) if baseline > 0 else 0.0
        if pct_change < min_gain_pct:
            last_weight = float(window[-1].get("top_weight_kg") or 0.0)
            deload_kg = _round_to_plate(last_weight * 0.9) if last_weight > 0 else 0.0
            stalled.append(
                {
                    "exercise_key": key,
                    "exercise_name": info.get("name") or key.replace("_", " ").title(),
                    "sessions_checked": len(window),
                    "latest_e1rm_kg": round(e1rms[-1], 1),
                    "change_pct": round(pct_change, 1),
                    "recommendation": (
                        f"Plateau detected — consider a 1-week deload at {deload_kg:g} kg (-10%) "
                        "or add 1–2 reps before jumping weight."
                        if deload_kg > 0
                        else "Plateau detected — vary rep range or take a light deload session."
                    ),
                }
            )
    return stalled


def compute_muscle_frequency_gaps(
    days_trained_by_muscle: dict[str, int],
    *,
    target_per_week: int = 2,
) -> list[dict[str, Any]]:
    """Return core muscle groups trained fewer than `target_per_week` times in the past 7 days."""
    gaps: list[dict[str, Any]] = []
    for muscle in _CORE_MUSCLE_GROUPS:
        count = int(days_trained_by_muscle.get(muscle, 0))
        if count < target_per_week:
            gaps.append(
                {
                    "muscle": muscle.title(),
                    "sessions_7d": count,
                    "target_7d": target_per_week,
                    "deficit": target_per_week - count,
                }
            )
    return gaps


def recommend_next_weights(
    latest_by_exercise: list[dict[str, Any]],
    stalled_keys: set[str],
    *,
    low_readiness: bool = False,
) -> list[dict[str, Any]]:
    """Recommend concrete next-session load for each recently trained exercise."""
    recs: list[dict[str, Any]] = []
    for item in latest_by_exercise:
        key = str(item["exercise_key"])
        name = str(item["exercise_name"])
        weight = float(item["top_weight_kg"])
        reps = int(item.get("reps_at_top") or 0)
        is_db = "dumbbell" in name.lower()
        step = 1.0 if is_db else 2.5

        if low_readiness:
            target = _round_to_plate(weight * 0.92, step)
            reason = "Low readiness logged — reduce load ~8% and focus on crisp form."
        elif key in stalled_keys:
            target = _round_to_plate(weight * 0.9, step)
            reason = "Stalled over 3+ sessions — deload ~10% and rebuild momentum."
        elif reps >= 8:
            target = _round_to_plate(weight + step, step)
            reason = f"Hit {reps} reps at {weight:g} kg — ready to add +{step:g} kg."
        else:
            target = weight
            reason = f"Hold {weight:g} kg and aim for {reps + 1}–{reps + 2} reps."

        recs.append(
            {
                "exercise_key": key,
                "exercise_name": name,
                "last_weight_kg": weight,
                "last_reps": reps,
                "target_weight_kg": target,
                "status": "recover" if low_readiness else ("deload" if key in stalled_keys else "progress"),
                "reason": reason,
            }
        )
    return recs


def compute_relative_strength(
    best_e1rms: list[dict[str, Any]],
    bodyweight_kg: float | None,
) -> list[dict[str, Any]]:
    """Compute e1RM / bodyweight ratio per lift when bodyweight is available."""
    if not bodyweight_kg or bodyweight_kg <= 0:
        return []
    out: list[dict[str, Any]] = []
    for item in best_e1rms:
        e1rm = float(item["best_e1rm_kg"])
        ratio = e1rm / bodyweight_kg
        out.append(
            {
                "exercise_name": item["exercise_name"],
                "best_e1rm_kg": round(e1rm, 1),
                "bodyweight_kg": round(bodyweight_kg, 1),
                "ratio_bw": round(ratio, 2),
            }
        )
    out.sort(key=lambda x: -x["ratio_bw"])
    return out


def compute_push_pull_summary(muscle_volumes: dict[str, float]) -> dict[str, Any]:
    push_kg = sum(v for g, v in muscle_volumes.items() if g in PUSH_GROUPS)
    pull_kg = sum(v for g, v in muscle_volumes.items() if g in PULL_GROUPS)
    ratio = (push_kg / pull_kg) if pull_kg > 0 else None
    if ratio is None:
        status = "no_pull_data" if push_kg > 0 else "no_data"
    elif 0.8 <= ratio <= 1.25:
        status = "balanced"
    elif ratio > 1.25:
        status = "push_heavy"
    else:
        status = "pull_heavy"
    return {
        "push_kg": round(push_kg, 1),
        "pull_kg": round(pull_kg, 1),
        "ratio": round(ratio, 2) if ratio is not None else None,
        "status": status,
    }


def compute_rep_range_mix(working_reps: list[int]) -> dict[str, Any]:
    counts = {"strength": 0, "hypertrophy": 0, "endurance": 0}
    for reps in working_reps:
        if reps <= 0:
            continue
        counts[classify_rep_range(reps).value] += 1
    total = sum(counts.values())
    pcts = {k: round((v / total * 100.0), 1) if total > 0 else 0.0 for k, v in counts.items()}
    return {"counts": counts, "percentages": pcts, "total_sets": total}
