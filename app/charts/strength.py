"""Strength training chart presets (`s01`–`s12`)."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from io import BytesIO

import matplotlib.dates as mdates
import numpy as np

from app.charts.theme import BG, FG, GRID, MUTED, PALETTE, PANEL_BG, color_for_index, finalize, new_figure, style_legend
from app.models.workout import MuscleGroupVolume, SetRecord


def s01_volume_by_muscle(muscle_volumes: list[MuscleGroupVolume]) -> BytesIO:
    fig, ax = new_figure()
    ordered = sorted(muscle_volumes, key=lambda m: m.volume_kg)
    labels = [m.muscle_group.title() for m in ordered]
    values = [m.volume_kg for m in ordered]
    colors = [color_for_index(i) for i in range(len(labels))]
    ax.barh(labels, values, color=colors)
    ax.grid(axis="y", visible=False)
    return finalize(fig, "Volume by Muscle Group", xlabel="Volume (kg)")


def s02_volume_trend(sessions: list[tuple[datetime, float]]) -> BytesIO:
    fig, ax = new_figure()
    if sessions:
        dates = [d for d, _ in sessions]
        vols = [v for _, v in sessions]
        ax.plot(dates, vols, color=PALETTE[0], marker="o", linewidth=2.2)
        ax.fill_between(dates, vols, color=PALETTE[0], alpha=0.15)
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    return finalize(fig, "Session Volume Trend", ylabel="Total Volume (kg)")


def s03_e1rm_trend(exercise_name: str, points: list[tuple[datetime, float]]) -> BytesIO:
    fig, ax = new_figure()
    if points:
        dates = [d for d, _ in points]
        vals = [v for _, v in points]
        ax.plot(dates, vals, color=PALETTE[2], marker="o", linewidth=2.2, label="Epley e1RM")
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
        style_legend(ax)
    return finalize(fig, f"Estimated 1RM Trend — {exercise_name}", ylabel="e1RM (kg)")


def s04_set_breakdown(exercise_name: str, sets: list[SetRecord]) -> BytesIO:
    fig, ax = new_figure()
    labels = [f"Set {s.set_index + 1}" for s in sets]
    vols = [s.weight_kg * s.reps for s in sets]
    colors = [MUTED if s.set_type.value == "warmup" else PALETTE[0] for s in sets]
    ax.bar(labels, vols, color=colors)
    for idx, s in enumerate(sets):
        ax.text(idx, vols[idx], f"{s.weight_kg:g}x{s.reps}", ha="center", va="bottom", color=FG, fontsize=8)
    return finalize(fig, f"Set Breakdown — {exercise_name}", ylabel="Load x Reps (kg)")


def s05_session_vs_last(current: dict[str, float], previous: dict[str, float]) -> BytesIO:
    fig, ax = new_figure()
    keys = sorted(set(current) | set(previous))
    x = np.arange(len(keys))
    width = 0.36
    ax.bar(x - width / 2, [previous.get(k, 0.0) for k in keys], width, label="Previous", color=MUTED)
    ax.bar(x + width / 2, [current.get(k, 0.0) for k in keys], width, label="Today", color=PALETTE[0])
    ax.set_xticks(x)
    ax.set_xticklabels([k.title() for k in keys], rotation=20, ha="right")
    style_legend(ax)
    return finalize(fig, "Today vs Previous Session", ylabel="Volume (kg)")


def s06_weekly_sets_vs_target(
    weekly_sets: dict[str, float],
    target_lo: float = 10.0,
    target_hi: float = 20.0,
) -> BytesIO:
    fig, ax = new_figure()
    keys = sorted(weekly_sets)
    vals = [weekly_sets[k] for k in keys]
    ax.axhspan(target_lo, target_hi, color=PALETTE[2], alpha=0.14, label=f"Target {target_lo:g}–{target_hi:g} sets")
    ax.bar([k.title() for k in keys], vals, color=PALETTE[0])
    ax.tick_params(axis="x", rotation=20)
    style_legend(ax)
    return finalize(fig, "Weekly Sets vs Hypertrophy Band", ylabel="Working Sets")


def s07_rep_range_mix(counts: dict[str, int]) -> BytesIO:
    fig, ax = new_figure()
    labels = list(counts.keys())
    values = list(counts.values())
    colors = [color_for_index(i) for i in range(len(labels))]
    if sum(values) > 0:
        ax.pie(values, labels=labels, colors=colors, autopct="%1.0f%%", textprops={"color": FG})
    ax.grid(False)
    return finalize(fig, "Rep Range Mix")


def s08_pr_timeline(prs: list[tuple[datetime, str, float]]) -> BytesIO:
    fig, ax = new_figure()
    if prs:
        dates = [d for d, _, _ in prs]
        vals = [v for _, _, v in prs]
        ax.scatter(dates, vals, color=PALETTE[3], s=80, zorder=3)
        for d, label, v in prs:
            ax.annotate(label, (d, v), xytext=(4, 4), textcoords="offset points", color=FG, fontsize=8)
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    return finalize(fig, "Personal Record Timeline", ylabel="Record Value")


def s09_load_reps_scatter(sets: list[tuple[float, int]], exercise_name: str) -> BytesIO:
    fig, ax = new_figure()
    if sets:
        weights = [w for w, _ in sets]
        reps = [r for _, r in sets]
        ax.scatter(reps, weights, color=PALETTE[1], s=70, alpha=0.85)
    return finalize(fig, f"Load vs Reps — {exercise_name}", xlabel="Reps", ylabel="Weight (kg)")


def s10_muscle_balance_radar(balance: dict[str, float]) -> BytesIO:
    import matplotlib.pyplot as plt

    fig = plt.figure(figsize=(12.0, 6.75), dpi=100, facecolor=BG)
    ax = fig.add_subplot(111, polar=True, facecolor=PANEL_BG)
    labels = [k.title() for k in balance]
    values = list(balance.values())
    if labels:
        angles = np.linspace(0, 2 * np.pi, len(labels), endpoint=False).tolist()
        values_closed = values + values[:1]
        angles_closed = angles + angles[:1]
        ax.plot(angles_closed, values_closed, color=PALETTE[0], linewidth=2)
        ax.fill(angles_closed, values_closed, color=PALETTE[0], alpha=0.25)
        ax.set_xticks(angles)
        ax.set_xticklabels(labels, color=FG, fontsize=9)
    ax.tick_params(colors=FG)
    ax.grid(color=GRID)
    return finalize(fig, "Muscle Group Balance")


def s11_intensity_distribution(pct_of_e1rm: list[float]) -> BytesIO:
    fig, ax = new_figure()
    if pct_of_e1rm:
        ax.hist(pct_of_e1rm, bins=10, color=PALETTE[4], edgecolor=BG, alpha=0.88)
    return finalize(fig, "Intensity Distribution (% of e1RM)", xlabel="% of e1RM", ylabel="Set Count")


def s12_frequency_heatmap(session_dates: list[date], weeks: int = 12) -> BytesIO:
    fig, ax = new_figure()
    today = date.today()
    counts: dict[date, int] = {}
    for d in session_dates:
        counts[d] = counts.get(d, 0) + 1
    grid = np.zeros((7, weeks), dtype=float)
    start = today - timedelta(days=weeks * 7 - 1)
    for idx in range(weeks * 7):
        day = start + timedelta(days=idx)
        grid[day.weekday(), idx // 7] = counts.get(day, 0)
    ax.imshow(grid, aspect="auto", cmap="Blues")
    ax.set_yticks(range(7))
    ax.set_yticklabels(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
    ax.grid(False)
    return finalize(fig, f"Lifting Frequency ({weeks} Weeks)", xlabel="Week")
