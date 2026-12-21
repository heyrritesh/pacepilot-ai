"""Strava stream sample and lap models used by the endurance metrics engine."""
from __future__ import annotations

from pydantic import BaseModel


class StreamSample(BaseModel):
    time_s: float
    heartrate: float | None = None
    distance_m: float | None = None  # cumulative distance in meters
    velocity_ms: float | None = None
    grade_pct: float | None = None
    cadence: float | None = None     # per-leg as reported by Strava
    altitude_m: float | None = None
    moving: bool = True


class LapRecord(BaseModel):
    lap_index: int
    distance_m: float
    moving_time_s: float
    average_heartrate: float | None = None
    average_speed_ms: float | None = None
