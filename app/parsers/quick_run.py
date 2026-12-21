"""Lightweight parser for 1-line endurance logs typed directly in Telegram.

Examples:
    Run 5.2 km in 29 min
    Morning run 5km 28:30 avg hr 152
    Walk 3.1 mi in 45m 10s
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

_SPORT_RE = re.compile(r"\b(?P<sport>run|ran|jog|jogged|walk|walked|ride|rode|cycle|cycled|bike)\b", re.IGNORECASE)
_DIST_RE = re.compile(r"(?P<dist>\d+(?:\.\d+)?)\s*(?P<unit>km|kilometers?|mi|miles?|m)\b", re.IGNORECASE)
_HMS_RE = re.compile(r"\b(?:(?P<h>\d+):)?(?P<m>\d{1,2}):(?P<s>\d{2})\b")
_WORDS_TIME_RE = re.compile(
    r"(?:(?P<h>\d+)\s*(?:h|hr|hrs|hour|hours)\s*)?"
    r"(?:(?P<m>\d+(?:\.\d+)?)\s*(?:m|min|mins|minute|minutes)\s*)?"
    r"(?:(?P<s>\d+)\s*(?:s|sec|secs|second|seconds))?",
    re.IGNORECASE,
)
_HR_RE = re.compile(r"(?:avg\s*)?(?:hr|heart\s*rate|bpm)[:\s=]*(?P<hr>\d{2,3})|\b(?P<hr2>\d{2,3})\s*bpm\b", re.IGNORECASE)

_SET_DETECT_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:kg|lbs?|kilograms?|pounds?)\s*x\s*\d+\b",
    re.IGNORECASE,
)


def looks_like_strength_workout(text: str) -> bool:
    """True if a pasted Telegram message contains Hevy-style strength set lines."""
    return bool(_SET_DETECT_RE.search(text or ""))


def _normalize_sport(raw: str) -> str:
    lower = raw.lower()
    if lower in {"ride", "rode", "cycle", "cycled", "bike"}:
        return "Ride"
    if lower in {"walk", "walked"}:
        return "Walk"
    return "Run"


def _distance_m(value: float, unit: str) -> float:
    u = unit.lower()
    if u.startswith("mi"):
        return value * 1609.344
    if u.startswith("k"):
        return value * 1000.0
    return value


def _extract_duration_s(text: str) -> float | None:
    hms = _HMS_RE.search(text)
    if hms:
        hours = int(hms.group("h") or 0)
        mins = int(hms.group("m"))
        secs = int(hms.group("s"))
        return float(hours * 3600 + mins * 60 + secs)

    for match in _WORDS_TIME_RE.finditer(text):
        h_s, m_s, s_s = match.group("h"), match.group("m"), match.group("s")
        # Require at least hours or minutes (so `5 m` distance isn't misread as time without context).
        if h_s or m_s:
            total = (float(h_s) * 3600 if h_s else 0.0) + (float(m_s) * 60 if m_s else 0.0) + (float(s_s) if s_s else 0.0)
            if total > 0:
                return total
    return None


def parse_quick_run(
    text: str,
    *,
    activity_id: int | None = None,
    now: datetime | None = None,
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]] | None:
    """Parse a 1-line run/walk/ride message, or return None if not a quick log."""
    cleaned = (text or "").strip()
    if not cleaned or len(cleaned) > 240 or "?" in cleaned or looks_like_strength_workout(cleaned):
        return None

    sport_m = _SPORT_RE.search(cleaned)
    dist_m = _DIST_RE.search(cleaned)
    if not sport_m or not dist_m:
        return None

    duration_s = _extract_duration_s(cleaned)
    if not duration_s or duration_s < 60:
        return None

    distance_m = _distance_m(float(dist_m.group("dist")), dist_m.group("unit"))
    if distance_m <= 0:
        return None

    hr_m = _HR_RE.search(cleaned)
    avg_hr = float(hr_m.group("hr") or hr_m.group("hr2")) if hr_m else None
    sport = _normalize_sport(sport_m.group("sport"))
    start_dt = now or datetime.now(timezone.utc)
    aid = activity_id if activity_id is not None else int(start_dt.timestamp())

    # Synthesize uniform samples so downstream stream metrics (splits, EF, zones) work uniformly.
    steps = max(2, min(int(duration_s // 60) + 1, 120))
    times = [duration_s * i / (steps - 1) for i in range(steps)]
    dists = [distance_m * i / (steps - 1) for i in range(steps)]
    streams: dict[str, Any] = {
        "time": {"data": times},
        "distance": {"data": dists},
        "moving": {"data": [True] * steps},
    }
    if avg_hr is not None:
        streams["heartrate"] = {"data": [avg_hr] * steps}

    activity: dict[str, Any] = {
        "id": aid,
        "name": f"{sport} ({distance_m / 1000:.2f} km)",
        "sport_type": sport,
        "type": sport,
        "start_date": start_dt.isoformat().replace("+00:00", "Z"),
        "distance": distance_m,
        "moving_time": duration_s,
        "elapsed_time": duration_s,
        "average_heartrate": avg_hr,
        "description": cleaned,
        "source": "telegram_quick_log",
    }
    return activity, streams, []
