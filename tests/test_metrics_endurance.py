from __future__ import annotations

import pytest

from app.metrics.endurance import (
    acwr_flag,
    cadence_spm,
    classify_run,
    compute_acwr,
    compute_decoupling_pct,
    compute_time_in_zone,
    compute_trimp,
    grade_adjusted_pace_s_per_km,
    resolve_zone_boundaries,
    splits_from_stream,
    zone1_fade_pct,
)
from app.models.enums import RunClassification
from app.models.streams import LapRecord, StreamSample


def test_time_in_zone_is_dt_weighted_not_sample_counted():
    boundaries, source, warnings = resolve_zone_boundaries(max_hr=190, lthr=None)
    assert source == "max_hr"
    assert warnings == []

    # 1 sample at Z2 spanning 120s, and 2 samples at Z5 spanning only 2s total.
    samples = [
        StreamSample(time_s=0, heartrate=125, moving=True),    # Z2 for 120s
        StreamSample(time_s=120, heartrate=180, moving=True),  # Z5 for 1s
        StreamSample(time_s=121, heartrate=182, moving=True),  # Z5 for 1s
        StreamSample(time_s=122, heartrate=182, moving=True),
    ]
    zones = {z.zone: z for z in compute_time_in_zone(samples, boundaries)}
    assert zones["Z2 Aerobic"].seconds == pytest.approx(120.0)
    assert zones["Z5 VO2max"].seconds == pytest.approx(2.0)
    assert zones["Z2 Aerobic"].pct_of_moving_time > 98.0


def test_decoupling_uses_weighted_hr_and_moving_intervals():
    samples = [
        StreamSample(time_s=0, heartrate=140, distance_m=0, moving=True),
        StreamSample(time_s=60, heartrate=140, distance_m=200, moving=True),
        StreamSample(time_s=120, heartrate=154, distance_m=400, moving=True),
        StreamSample(time_s=180, heartrate=154, distance_m=600, moving=True),
        StreamSample(time_s=240, heartrate=154, distance_m=800, moving=True),
    ]
    decoupling = compute_decoupling_pct(samples)
    assert decoupling is not None
    # Pace constant; HR rose 10% (140 -> 154) -> EF dropped ~9.09%.
    assert decoupling == pytest.approx((1 - 140 / 154) * 100, rel=1e-2)


def test_zone1_fade_resists_single_sample_spike():
    samples = [
        StreamSample(time_s=0, heartrate=120, moving=True),
        StreamSample(time_s=60, heartrate=122, moving=True),
        StreamSample(time_s=120, heartrate=124, moving=True),
        StreamSample(time_s=180, heartrate=125, moving=True),
        StreamSample(time_s=240, heartrate=130, moving=True),
        StreamSample(time_s=300, heartrate=132, moving=True),
        StreamSample(time_s=360, heartrate=134, moving=True),
        StreamSample(time_s=420, heartrate=165, moving=True),  # single spike
    ]
    fade = zone1_fade_pct(samples)
    assert fade is not None
    assert fade < 30.0  # smoothed over quartile edges


def test_trimp_acwr_cadence_gap_and_splits():
    assert cadence_spm(88) == 176.0
    assert compute_trimp(30, 150, 50, 190) is not None
    assert acwr_flag(compute_acwr(20.0, 80.0)) == "sweet_spot"
    assert acwr_flag(compute_acwr(40.0, 80.0)) == "elevated_risk"

    samples = [
        StreamSample(time_s=i * 10, distance_m=i * 50, heartrate=145, grade_pct=2.0)
        for i in range(45)
    ]
    splits = splits_from_stream(samples)
    assert len(splits) == 2
    assert grade_adjusted_pace_s_per_km(samples) is not None


def test_classify_run_rules():
    c, conf, _ = classify_run(
        moving_time_s=1800,
        distance_m=5000,
        zone_pcts={"Z1 Recovery": 50.0, "Z2 Aerobic": 40.0},
        longest_z4plus_block_s=0,
        longest_z3_block_s=0,
        laps=[],
        split_paces_s_per_km=[360, 360, 360],
        median_28d_distance_m=6000,
        workout_type=None,
        is_best_effort_pr=False,
    )
    assert c == RunClassification.EASY_RECOVERY
    assert conf == 0.8

    laps = [LapRecord(lap_index=i, distance_m=400, moving_time_s=90 if i % 2 == 0 else 180) for i in range(6)]
    c2, _, _ = classify_run(
        moving_time_s=1200,
        distance_m=4000,
        zone_pcts={},
        longest_z4plus_block_s=0,
        longest_z3_block_s=0,
        laps=laps,
        split_paces_s_per_km=[],
        median_28d_distance_m=None,
        workout_type=None,
        is_best_effort_pr=False,
    )
    assert c2 == RunClassification.INTERVALS
