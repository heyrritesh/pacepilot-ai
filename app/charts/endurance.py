"""Endurance chart presets (`e01`–`e10`)."""
from __future__ import annotations

from io import BytesIO

import numpy as np

from app.charts.theme import FG, MUTED, PALETTE, ZONE_COLORS, color_for_index, finalize, new_figure, style_legend
from app.models.streams import StreamSample
from app.models.workout import SplitRecord, ZoneTime


def e01_hr_zone_distribution(zone_times: list[ZoneTime]) -> BytesIO:
    fig, ax = new_figure()
    labels = [z.zone for z in zone_times]
    mins = [z.seconds / 60.0 for z in zone_times]
    colors = [ZONE_COLORS.get(z.zone, PALETTE[0]) for z in zone_times]
    bars = ax.barh(labels, mins, color=colors)
    for bar, z in zip(bars, zone_times, strict=False):
        ax.text(bar.get_width() + 0.3, bar.get_y() + bar.get_height() / 2, f"{z.pct_of_moving_time:.0f}%", va="center", color=FG, fontsize=9)
    ax.grid(axis="y", visible=False)
    return finalize(fig, "Time in Heart Rate Zone", xlabel="Minutes")


def e02_hr_over_time_zoned(samples: list[StreamSample], boundaries: list[tuple[str, float, float]]) -> BytesIO:
    fig, ax = new_figure()
    for name, lo, hi in boundaries:
        capped_hi = min(hi, 220.0)
        ax.axhspan(lo, capped_hi, color=ZONE_COLORS.get(name, MUTED), alpha=0.12)
    pts = [(s.time_s / 60.0, s.heartrate) for s in samples if s.heartrate is not None]
    if pts:
        ax.plot([x for x, _ in pts], [y for _, y in pts], color=FG, linewidth=1.6)
    return finalize(fig, "Heart Rate Over Time", xlabel="Time (min)", ylabel="HR (bpm)")


def e03_pace_hr_dual(samples: list[StreamSample]) -> BytesIO:
    fig, ax1 = new_figure()
    ax2 = ax1.twinx()
    pace_pts = [(s.time_s / 60.0, 1000.0 / s.velocity_ms / 60.0) for s in samples if s.velocity_ms and s.velocity_ms > 0.5]
    hr_pts = [(s.time_s / 60.0, s.heartrate) for s in samples if s.heartrate is not None]
    if pace_pts:
        ax1.plot([x for x, _ in pace_pts], [y for _, y in pace_pts], color=PALETTE[0], label="Pace (min/km)")
        ax1.invert_yaxis()
    if hr_pts:
        ax2.plot([x for x, _ in hr_pts], [y for _, y in hr_pts], color=PALETTE[1], label="HR (bpm)", alpha=0.85)
        ax2.tick_params(colors=FG)
        ax2.yaxis.label.set_color(FG)
        ax2.set_ylabel("HR (bpm)")
    return finalize(fig, "Pace vs Heart Rate", xlabel="Time (min)", ylabel="Pace (min/km)")


def e04_splits_bar(splits: list[SplitRecord]) -> BytesIO:
    fig, ax = new_figure()
    labels = [f"KM {s.split_index}" for s in splits]
    paces = [s.pace_s_per_km / 60.0 for s in splits]
    ax.bar(labels, paces, color=PALETTE[0])
    for i, s in enumerate(splits):
        mins, secs = divmod(int(round(s.pace_s_per_km)), 60)
        ax.text(i, paces[i], f"{mins}:{secs:02d}", ha="center", va="bottom", color=FG, fontsize=8)
    return finalize(fig, "Kilometer Splits", ylabel="Pace (min/km)")


def e05_decoupling(first_half_ef: float, second_half_ef: float) -> BytesIO:
    fig, ax = new_figure()
    ax.bar(["First Half", "Second Half"], [first_half_ef, second_half_ef], color=[PALETTE[2], PALETTE[1]])
    return finalize(fig, "Aerobic Decoupling (Efficiency Factor)", ylabel="EF (m/min per bpm)")


def e06_run_overlay(
    series_a: list[tuple[float, float]],
    series_b: list[tuple[float, float]],
    label_a: str,
    label_b: str,
    ylabel: str,
) -> BytesIO:
    fig, ax = new_figure()
    if series_a:
        ax.plot([x for x, _ in series_a], [y for _, y in series_a], color=PALETTE[0], label=label_a, linewidth=2)
    if series_b:
        ax.plot([x for x, _ in series_b], [y for _, y in series_b], color=PALETTE[1], label=label_b, linewidth=2)
    style_legend(ax)
    return finalize(fig, f"{label_a} vs {label_b}", xlabel="Distance (km)", ylabel=ylabel)


def e07_weekly_volume_zones(weekly: dict[str, dict[str, float]]) -> BytesIO:
    fig, ax = new_figure()
    weeks = list(weekly.keys())
    zones = sorted({z for row in weekly.values() for z in row})
    bottom = np.zeros(len(weeks))
    for i, z in enumerate(zones):
        vals = np.array([weekly[w].get(z, 0.0) for w in weeks])
        ax.bar(weeks, vals, bottom=bottom, label=z, color=ZONE_COLORS.get(z, color_for_index(i)))
        bottom += vals
    if zones:
        style_legend(ax)
    return finalize(fig, "Weekly Distance by Zone", ylabel="km")


def e08_zone_mix_28d(zone1_2_pct: float, zone3_plus_pct: float) -> BytesIO:
    fig, ax = new_figure()
    ax.pie(
        [max(zone1_2_pct, 0.0), max(zone3_plus_pct, 0.0)],
        labels=["Easy (Z1–Z2)", "Moderate/Hard (Z3+)"],
        colors=[PALETTE[2], PALETTE[1]],
        autopct="%1.0f%%",
        textprops={"color": FG},
    )
    ax.grid(False)
    return finalize(fig, "28-Day Intensity Distribution (80/20 Check)")


def e09_cadence_over_time(
    samples: list[tuple[float, float]],
    target_lo: float = 170.0,
    target_hi: float = 185.0,
) -> BytesIO:
    fig, ax = new_figure()
    ax.axhspan(target_lo, target_hi, color=PALETTE[2], alpha=0.14, label=f"Target {target_lo:g}–{target_hi:g} spm")
    if samples:
        ax.plot([x for x, _ in samples], [y for _, y in samples], color=PALETTE[5], linewidth=1.8)
    style_legend(ax)
    return finalize(fig, "Cadence Over Time", xlabel="Time (min)", ylabel="Steps/min")


def e10_elevation_hr(samples: list[StreamSample]) -> BytesIO:
    fig, ax1 = new_figure()
    ax2 = ax1.twinx()
    alt_pts = [(s.distance_m / 1000.0, s.altitude_m) for s in samples if s.distance_m is not None and s.altitude_m is not None]
    hr_pts = [(s.distance_m / 1000.0, s.heartrate) for s in samples if s.distance_m is not None and s.heartrate is not None]
    if alt_pts:
        xs = [x for x, _ in alt_pts]
        ys = [y for _, y in alt_pts]
        ax1.fill_between(xs, ys, color=MUTED, alpha=0.35)
        ax1.plot(xs, ys, color=MUTED, linewidth=1.2)
    if hr_pts:
        ax2.plot([x for x, _ in hr_pts], [y for _, y in hr_pts], color=PALETTE[1], linewidth=1.6)
        ax2.tick_params(colors=FG)
        ax2.yaxis.label.set_color(FG)
        ax2.set_ylabel("HR (bpm)")
    return finalize(fig, "Elevation & Heart Rate Profile", xlabel="Distance (km)", ylabel="Elevation (m)")
