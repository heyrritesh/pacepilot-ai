from __future__ import annotations

from pathlib import Path

import pytest

from app.models.enums import SetType
from app.parsers.hevy_strava_description import parse_hevy_strava_description

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def test_parses_standard_and_tagged_sets_and_lbs():
    desc = """
    Logged with hevyapp.com

    Bench Press (Barbell)
    Set 1: 100 lbs x 10 (warm up)
    Set 2: 80 kg x 8
    Set 3: 80kg x 7 (failure)
    80 kg x 5 (drop set)

    Random Header Note Without Sets
    """
    parsed = parse_hevy_strava_description(desc, "Push Day")
    assert len(parsed.exercises) == 1
    bench = parsed.exercises[0]
    assert bench.exercise_name == "Bench Press (Barbell)"
    assert len(bench.sets) == 4
    assert bench.sets[0].set_type == SetType.WARMUP
    assert bench.sets[0].weight_kg == pytest.approx(45.359237, rel=1e-4)
    assert bench.sets[1].set_type == SetType.NORMAL
    assert bench.sets[2].set_type == SetType.FAILURE
    assert bench.sets[3].set_type == SetType.DROPSET
    assert any("no parseable set lines" in w for w in parsed.parser_warnings)


def test_warns_on_empty_or_unparseable_description():
    parsed = parse_hevy_strava_description("Just a quick note", "Lift")
    assert parsed.exercises == []
    assert len(parsed.parser_warnings) >= 2


@pytest.mark.parametrize(
    ("fixture", "expected_exercises"),
    [
        ("hevy_real_01.txt", 3),
        ("hevy_real_02.txt", 4),
        ("hevy_real_03.txt", 7),
        ("hevy_real_04.txt", 4),
    ],
)
def test_real_hevy_fixtures_parse_cleanly_without_footer(fixture: str, expected_exercises: int):
    text = (FIXTURES_DIR / fixture).read_text(encoding="utf-8")
    parsed = parse_hevy_strava_description(text, fixture)
    assert len(parsed.exercises) == expected_exercises
    assert not any("hevy" in ex.exercise_name.lower() for ex in parsed.exercises)
    assert parsed.parser_warnings == []
