from __future__ import annotations

from datetime import date, datetime, timezone

from app.charts import cross, endurance, strength
from app.models.streams import StreamSample
from app.models.workout import MuscleGroupVolume, SetRecord, SplitRecord, ZoneTime


def _assert_png(buf) -> None:
    data = buf.getvalue()
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(data) > 1000


def test_all_24_chart_presets_render_valid_png():
    now = datetime(2026, 7, 1, 10, 0, tzinfo=timezone.utc)
    today = date(2026, 7, 1)
    samples = [
        StreamSample(time_s=i * 10, heartrate=135 + i, distance_m=i * 50, velocity_ms=3.0, altitude_m=10 + i * 0.5)
        for i in range(10)
    ]
    zones = [ZoneTime(zone="Z1 Recovery", seconds=300, pct_of_moving_time=50), ZoneTime(zone="Z2 Aerobic", seconds=300, pct_of_moving_time=50)]
    splits = [SplitRecord(split_index=1, distance_m=1000, time_s=300, pace_s_per_km=300), SplitRecord(split_index=2, distance_m=1000, time_s=290, pace_s_per_km=290)]
    boundaries = [("Z1 Recovery", 95, 114), ("Z2 Aerobic", 114, 133), ("Z3 Tempo", 133, 152)]

    outputs = [
        strength.s01_volume_by_muscle([MuscleGroupVolume(muscle_group="chest", volume_kg=1200, working_sets=8)]),
        strength.s02_volume_trend([(now, 3000.0)]),
        strength.s03_e1rm_trend("Bench Press", [(now, 100.0)]),
        strength.s04_set_breakdown("Bench Press", [SetRecord(set_index=0, weight_kg=80, reps=8)]),
        strength.s05_session_vs_last({"chest": 1000}, {"chest": 900}),
        strength.s06_weekly_sets_vs_target({"chest": 14}),
        strength.s07_rep_range_mix({"strength": 4, "hypertrophy": 8}),
        strength.s08_pr_timeline([(now, "Bench", 100.0)]),
        strength.s09_load_reps_scatter([(80.0, 8)], "Bench"),
        strength.s10_muscle_balance_radar({"chest": 1000, "back": 900, "quads": 1100}),
        strength.s11_intensity_distribution([70.0, 75.0, 82.0]),
        strength.s12_frequency_heatmap([today]),
        endurance.e01_hr_zone_distribution(zones),
        endurance.e02_hr_over_time_zoned(samples, boundaries),
        endurance.e03_pace_hr_dual(samples),
        endurance.e04_splits_bar(splits),
        endurance.e05_decoupling(1.4, 1.32),
        endurance.e06_run_overlay([(0.0, 5.0), (1.0, 4.9)], [(0.0, 5.2), (1.0, 5.0)], "A", "B", "Pace"),
        endurance.e07_weekly_volume_zones({"W1": {"Z2 Aerobic": 15.0}}),
        endurance.e08_zone_mix_28d(80.0, 20.0),
        endurance.e09_cadence_over_time([(0.0, 174.0), (5.0, 178.0)]),
        endurance.e10_elevation_hr(samples),
        cross.x01_training_load_acwr([(today, 25.0)], [(today, 22.0)]),
        cross.x02_consistency_calendar([(today, "Run")]),
    ]
    assert len(outputs) == 24
    for buf in outputs:
        _assert_png(buf)
