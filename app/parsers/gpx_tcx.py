"""Pure-stdlib GPX and TCX activity parser producing Strava-compatible dicts."""
from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(1.0 - a, 0.0)))


def _parse_iso(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _child_text(elem: ET.Element, name: str) -> str | None:
    for child in elem:
        if _local_tag(child.tag) == name and child.text:
            return child.text.strip()
    return None


def _find_nested_text(elem: ET.Element, name: str) -> str | None:
    for node in elem.iter():
        if _local_tag(node.tag) == name and node.text:
            return node.text.strip()
    return None


def _build_output(
    *,
    activity_id: int,
    name: str,
    sport_type: str,
    start_dt: datetime,
    points: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    if not points:
        raise ValueError("No trackpoints found in activity file.")

    times: list[float] = []
    dists: list[float] = []
    hrs: list[float] = []
    alts: list[float] = []
    cads: list[float] = []
    vels: list[float] = []
    grades: list[float] = []
    movings: list[bool] = []

    has_hr = any(p.get("hr") is not None for p in points)
    has_alt = any(p.get("alt") is not None for p in points)
    has_cad = any(p.get("cad") is not None for p in points)

    cum_dist = 0.0
    elev_gain = 0.0
    prev_lat: float | None = None
    prev_lon: float | None = None
    prev_alt: float | None = None
    prev_t = 0.0
    prev_d = 0.0

    for idx, p in enumerate(points):
        t = (p["dt"] - start_dt).total_seconds() if p.get("dt") else float(idx)
        t = max(t, prev_t)

        if p.get("dist") is not None:
            cum_dist = max(cum_dist, float(p["dist"]))
        elif p.get("lat") is not None and p.get("lon") is not None:
            if prev_lat is not None and prev_lon is not None:
                cum_dist += _haversine_m(prev_lat, prev_lon, p["lat"], p["lon"])
            prev_lat, prev_lon = p["lat"], p["lon"]

        alt = p.get("alt")
        if alt is not None and prev_alt is not None and alt > prev_alt:
            elev_gain += alt - prev_alt

        dt = t - prev_t
        dd = cum_dist - prev_d
        vel = (dd / dt) if dt > 0 else 0.0
        grade = ((alt - prev_alt) / dd * 100.0) if (alt is not None and prev_alt is not None and dd > 1.0) else 0.0

        times.append(t)
        dists.append(cum_dist)
        vels.append(vel)
        grades.append(grade)
        movings.append(idx == 0 or dd > 0.2 or vel > 0.4)
        if has_hr:
            hrs.append(float(p["hr"]) if p.get("hr") is not None else (hrs[-1] if hrs else 0.0))
        if has_alt:
            alts.append(float(alt) if alt is not None else (alts[-1] if alts else 0.0))
        if has_cad:
            cads.append(float(p["cad"]) if p.get("cad") is not None else (cads[-1] if cads else 0.0))

        prev_t = t
        prev_d = cum_dist
        if alt is not None:
            prev_alt = alt

    elapsed_s = max(times[-1], 1.0)
    moving_s = sum(
        (times[i] - times[i - 1])
        for i in range(1, len(times))
        if movings[i]
    ) or elapsed_s
    hr_valid = [h for h in hrs if h > 0] if has_hr else []
    cad_valid = [c for c in cads if c > 0] if has_cad else []

    streams: dict[str, Any] = {
        "time": {"data": times},
        "distance": {"data": dists},
        "velocity_smooth": {"data": vels},
        "grade_smooth": {"data": grades},
        "moving": {"data": movings},
    }
    if hr_valid:
        streams["heartrate"] = {"data": [h if h > 0 else None for h in hrs]}
    if has_alt:
        streams["altitude"] = {"data": alts}
    if cad_valid:
        streams["cadence"] = {"data": [c if c > 0 else None for c in cads]}

    activity = {
        "id": activity_id,
        "name": name,
        "sport_type": sport_type,
        "type": sport_type,
        "start_date": start_dt.isoformat().replace("+00:00", "Z"),
        "distance": cum_dist,
        "moving_time": moving_s,
        "elapsed_time": elapsed_s,
        "total_elevation_gain": elev_gain if has_alt else None,
        "average_heartrate": (sum(hr_valid) / len(hr_valid)) if hr_valid else None,
        "max_heartrate": max(hr_valid) if hr_valid else None,
        "average_cadence": (sum(cad_valid) / len(cad_valid)) if cad_valid else None,
        "description": "",
        "source": "telegram_file",
    }
    return activity, streams, []


def parse_gpx(data: bytes, *, filename: str = "activity.gpx", activity_id: int | None = None) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    root = ET.fromstring(data)
    name = _find_nested_text(root, "name") or filename.rsplit(".", 1)[0]
    raw_sport = (_find_nested_text(root, "type") or "Run").strip().lower()
    sport = "Ride" if any(k in raw_sport for k in ("ride", "cycl", "bike")) else ("Walk" if "walk" in raw_sport else "Run")

    points: list[dict[str, Any]] = []
    for node in root.iter():
        if _local_tag(node.tag) != "trkpt":
            continue
        lat = float(node.attrib["lat"]) if "lat" in node.attrib else None
        lon = float(node.attrib["lon"]) if "lon" in node.attrib else None
        ele_txt = _child_text(node, "ele")
        hr_txt = _find_nested_text(node, "hr")
        cad_txt = _find_nested_text(node, "cad")
        dt = _parse_iso(_child_text(node, "time"))
        points.append(
            {
                "lat": lat,
                "lon": lon,
                "alt": float(ele_txt) if ele_txt else None,
                "hr": float(hr_txt) if hr_txt else None,
                "cad": float(cad_txt) if cad_txt else None,
                "dt": dt,
            }
        )

    start_dt = next((p["dt"] for p in points if p["dt"] is not None), None) or datetime.now(timezone.utc)
    aid = activity_id if activity_id is not None else int(start_dt.timestamp())
    return _build_output(activity_id=aid, name=name, sport_type=sport, start_dt=start_dt, points=points)


def parse_tcx(data: bytes, *, filename: str = "activity.tcx", activity_id: int | None = None) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    root = ET.fromstring(data)
    sport = "Run"
    for node in root.iter():
        if _local_tag(node.tag) == "Activity":
            raw_sport = node.attrib.get("Sport", "Run").lower()
            sport = "Ride" if "bik" in raw_sport or "cycl" in raw_sport else ("Walk" if "walk" in raw_sport else "Run")
            break

    points: list[dict[str, Any]] = []
    for node in root.iter():
        if _local_tag(node.tag) != "Trackpoint":
            continue
        lat_txt = _find_nested_text(node, "LatitudeDegrees")
        lon_txt = _find_nested_text(node, "LongitudeDegrees")
        alt_txt = _find_nested_text(node, "AltitudeMeters")
        dist_txt = _find_nested_text(node, "DistanceMeters")
        cad_txt = _find_nested_text(node, "RunCadence") or _find_nested_text(node, "Cadence")
        hr_elem = next((c for c in node if _local_tag(c.tag) == "HeartRateBpm"), None)
        hr_txt = _find_nested_text(hr_elem, "Value") if hr_elem is not None else None
        dt = _parse_iso(_child_text(node, "Time"))
        points.append(
            {
                "lat": float(lat_txt) if lat_txt else None,
                "lon": float(lon_txt) if lon_txt else None,
                "alt": float(alt_txt) if alt_txt else None,
                "dist": float(dist_txt) if dist_txt else None,
                "hr": float(hr_txt) if hr_txt else None,
                "cad": float(cad_txt) if cad_txt else None,
                "dt": dt,
            }
        )

    start_dt = next((p["dt"] for p in points if p["dt"] is not None), None) or datetime.now(timezone.utc)
    name = filename.rsplit(".", 1)[0].replace("_", " ").title()
    aid = activity_id if activity_id is not None else int(start_dt.timestamp())
    return _build_output(activity_id=aid, name=name, sport_type=sport, start_dt=start_dt, points=points)


def parse_activity_file(
    data: bytes,
    filename: str,
    *,
    activity_id: int | None = None,
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    lower = filename.lower()
    if lower.endswith(".gpx"):
        return parse_gpx(data, filename=filename, activity_id=activity_id)
    if lower.endswith(".tcx"):
        return parse_tcx(data, filename=filename, activity_id=activity_id)
    raise ValueError(f"Unsupported activity file format: {filename} (expected .gpx or .tcx)")
