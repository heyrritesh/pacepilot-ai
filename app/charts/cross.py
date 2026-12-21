"""Cross-domain chart presets (`x01`–`x02`)."""
from __future__ import annotations

from datetime import date, timedelta
from io import BytesIO

import matplotlib.dates as mdates
import numpy as np

from app.charts.theme import PALETTE, finalize, new_figure, style_legend


def x01_training_load_acwr(
    acute_series: list[tuple[date, float]],
    chronic_series: list[tuple[date, float]],
) -> BytesIO:
    fig, ax = new_figure()
    if acute_series:
        ax.plot([d for d, _ in acute_series], [v for _, v in acute_series], color=PALETTE[1], label="7d Acute", linewidth=2)
    if chronic_series:
        ax.plot([d for d, _ in chronic_series], [v for _, v in chronic_series], color=PALETTE[0], label="28d Chronic", linewidth=2)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    style_legend(ax)
    return finalize(fig, "Training Load — Acute vs Chronic", ylabel="Load")


def x02_consistency_calendar(activities: list[tuple[date, str]], weeks: int = 12) -> BytesIO:
    fig, ax = new_figure()
    today = date.today()
    start = today - timedelta(days=weeks * 7 - 1)
    by_day: dict[date, int] = {}
    for d, _sport in activities:
        by_day[d] = by_day.get(d, 0) + 1
    grid = np.zeros((7, weeks), dtype=float)
    for idx in range(weeks * 7):
        day = start + timedelta(days=idx)
        grid[day.weekday(), idx // 7] = by_day.get(day, 0)
    ax.imshow(grid, aspect="auto", cmap="Greens")
    ax.set_yticks(range(7))
    ax.set_yticklabels(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
    ax.grid(False)
    return finalize(fig, f"Training Consistency ({weeks} Weeks)", xlabel="Week")
