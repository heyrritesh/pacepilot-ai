"""Pure-Python exercise name normalization and static muscle-group lookup."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

_MAPPING_PATH = Path(__file__).parent / "muscle_mapping.json"

PUSH_GROUPS = {"chest", "shoulders", "triceps"}
PULL_GROUPS = {"back", "biceps", "traps"}
UPPER_GROUPS = {"chest", "back", "shoulders", "biceps", "triceps", "traps", "forearms"}
LOWER_GROUPS = {"quads", "hamstrings", "glutes", "calves"}

_SYNONYMS = {
    "triceps": "tricep",
    "biceps": "bicep",
    "quadriceps": "quad",
    "abs": "core",
}

# Qualifiers that don't fundamentally alter primary/secondary muscle groups.
# Deliberately excludes angle/stance modifiers like incline, decline, close_grip, reverse, sumo.
_IGNORED_QUALIFIERS = {
    "single_arm",
    "one_arm",
    "alternating",
    "alternate",
    "iso_lateral",
    "isolateral",
    "seated",
    "standing",
    "lying",
    "bent_over",
    "rope",
    "bar",
    "v_bar",
    "straight_bar",
    "smith",
    "assisted",
    "banded",
    "kneeling",
}


@lru_cache
def _load_mapping() -> dict[str, dict[str, list[str]]]:
    data = json.loads(_MAPPING_PATH.read_text(encoding="utf-8"))
    data.pop("_comment", None)
    return data


def normalize_exercise_name(name: str) -> str:
    """`'Bench Press (Barbell)'` -> `'bench_press'`."""
    without_parens = re.sub(r"\([^)]*\)", "", name)
    lowered = without_parens.strip().lower()
    return re.sub(r"[^a-z0-9]+", "_", lowered).strip("_")


def _candidate_keys(key: str) -> list[str]:
    tokens = key.split("_")
    canonical = [_SYNONYMS.get(tok, tok) for tok in tokens]
    candidates = ["_".join(canonical)]

    stripped = [tok for tok in canonical if tok not in _IGNORED_QUALIFIERS]
    if stripped and stripped != canonical:
        candidates.append("_".join(stripped))

    # Also test stripping joined two-word qualifiers (e.g. "single_arm", "iso_lateral")
    joined = "_".join(canonical)
    for qualifier in _IGNORED_QUALIFIERS:
        if "_" in qualifier and qualifier in joined:
            reduced = re.sub(r"_+", "_", joined.replace(qualifier, "")).strip("_")
            if reduced and reduced not in candidates:
                candidates.append(reduced)

    return candidates


def muscle_groups_for(exercise_name: str) -> tuple[dict[str, float], bool]:
    """Return `({group: weight}, found)` with primary=1.0 and secondary=0.5."""
    mapping = _load_mapping()
    key = normalize_exercise_name(exercise_name)

    entry = mapping.get(key)
    if entry is None:
        for candidate in _candidate_keys(key):
            entry = mapping.get(candidate)
            if entry is not None:
                break

    if entry is None:
        return {}, False

    weights: dict[str, float] = {}
    for group in entry.get("primary", []):
        weights[group] = max(weights.get(group, 0.0), 1.0)
    for group in entry.get("secondary", []):
        weights[group] = max(weights.get(group, 0.0), 0.5)
    return weights, True


def known_exercise_keys() -> set[str]:
    return set(_load_mapping().keys())
