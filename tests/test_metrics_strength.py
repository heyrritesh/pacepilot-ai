from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.metrics.muscle_mapping import muscle_groups_for, normalize_exercise_name
from app.metrics.muscle_resolver import MuscleMapResolver
from app.metrics.strength import (
    build_set_record,
    build_strength_workout_context,
    compute_comparison,
    compute_fatigue_dropoff_pct,
    compute_push_pull_ratio,
    compute_volume_kg,
    epley_e1rm,
    is_bilateral_dumbbell,
)
from app.models.agent_io import ExerciseMuscleClassification
from app.models.enums import SetType
from app.models.history import ExerciseBests, PreviousOccurrence, SessionBests
from app.models.parsed import RawParsedExercise, RawParsedSet, RawParsedWorkout


def test_bilateral_dumbbell_volume_multiplier():
    assert is_bilateral_dumbbell("Shoulder Press (Dumbbell)") is True
    assert is_bilateral_dumbbell("Single Arm Tricep Extension (Dumbbell)") is False
    assert is_bilateral_dumbbell("Bench Press (Barbell)") is False

    sets = [build_set_record(RawParsedSet(weight_kg=20, reps=10), 0)]
    assert compute_volume_kg(sets, bilateral_dumbbell=False) == 200.0
    assert compute_volume_kg(sets, bilateral_dumbbell=True) == 400.0


def test_e1rm_and_fatigue_dropoff():
    assert epley_e1rm(100, 10) == pytest.approx(133.333, rel=1e-3)
    assert epley_e1rm(100, 15) is None  # capped at 12 reps

    sets = [
        build_set_record(RawParsedSet(weight_kg=60, reps=10, set_type=SetType.WARMUP), 0),
        build_set_record(RawParsedSet(weight_kg=80, reps=10), 1),
        build_set_record(RawParsedSet(weight_kg=80, reps=8), 2),
    ]
    assert compute_fatigue_dropoff_pct(sets) == pytest.approx(20.0)


def test_pr_timestamps_match_workout_start_time_and_matched_load_uses_best_reps():
    workout_time = datetime(2026, 6, 15, 9, 0, tzinfo=timezone.utc)
    prev = PreviousOccurrence(
        date=workout_time - timedelta(days=7),
        sets=[
            RawParsedSet(weight_kg=80, reps=9),
            RawParsedSet(weight_kg=80, reps=6),  # fatigue set; best was 9, NOT 6!
        ],
    )
    current = [
        build_set_record(RawParsedSet(weight_kg=80, reps=10), 0),
        build_set_record(RawParsedSet(weight_kg=80, reps=8), 1),
    ]
    comp = compute_comparison(current, prev, workout_time)
    assert comp is not None
    assert comp.matched_load_note == "last time: 80kg x 9, today: 80kg x 10"
    assert comp.progressive_overload is True

    raw = RawParsedWorkout(
        title="Push",
        exercises=[RawParsedExercise(exercise_name="Bench Press (Barbell)", sets=[RawParsedSet(weight_kg=80, reps=10)])],
    )
    ctx = build_strength_workout_context(
        raw,
        strava_activity_id=1,
        start_time=workout_time,
        duration_s=3600,
        previous_occurrences={"bench_press": prev},
        exercise_bests={"bench_press": ExerciseBests()},
        session_bests=SessionBests(),
    )
    assert ctx.personal_records
    assert all(pr.achieved_at == workout_time for pr in ctx.personal_records)
    assert compute_push_pull_ratio(ctx.volume_by_muscle_group) is None  # pull volume is 0


def test_muscle_mapping_normalizes_synonyms_and_qualifiers():
    assert normalize_exercise_name("Triceps Rope Pushdown") == "triceps_rope_pushdown"
    weights, found = muscle_groups_for("Triceps Rope Pushdown")
    assert found is True
    assert weights["triceps"] == 1.0


def test_muscle_resolver_caches_and_filters_invalid_groups():
    class FakeRepo:
        def __init__(self):
            self.rows = {}

        def get(self, key):
            return self.rows.get(key)

        def save(self, key, name, primary, secondary, *, source="llm"):
            self.rows[key] = (primary, secondary)

    class FakeGemini:
        def __init__(self):
            self.calls = 0

        def generate_structured(self, *, model, prompt, response_schema):
            self.calls += 1
            return ExerciseMuscleClassification(
                primary=["back", "made_up_muscle"],
                secondary=["biceps"],
                confidence=0.9,
            )

    repo = FakeRepo()
    gemini = FakeGemini()
    resolver = MuscleMapResolver(repo, gemini, "test-model")

    weights, found = resolver("Mystic Cable Pull")
    assert found is True
    assert weights == {"back": 1.0, "biceps": 0.5}
    assert "made_up_muscle" not in weights
    assert gemini.calls == 1

    # Second lookup hits cache without calling Gemini again.
    resolver("Mystic Cable Pull")
    assert gemini.calls == 1
