"""Single-row athlete profile repository (table `athlete_profile`, id=1)."""
from __future__ import annotations

from typing import Any

from app.models.profile import AthleteProfile
from app.storage.db import Database

_COLUMNS = "max_hr, resting_hr, lthr, bodyweight_kg, weight_unit, distance_unit, training_goal"
_ALLOWED_FIELDS = {
    "max_hr",
    "resting_hr",
    "lthr",
    "bodyweight_kg",
    "weight_unit",
    "distance_unit",
    "training_goal",
}


class ProfileRepo:
    def __init__(self, db: Database) -> None:
        self._db = db

    def get(self) -> AthleteProfile:
        with self._db.connection() as conn:
            conn.execute("INSERT INTO athlete_profile (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
            row = conn.execute(f"SELECT {_COLUMNS} FROM athlete_profile WHERE id = 1").fetchone()
        if row is None:
            return AthleteProfile()
        max_hr, resting_hr, lthr, bodyweight_kg, weight_unit, distance_unit, training_goal = row
        return AthleteProfile(
            max_hr=max_hr,
            resting_hr=resting_hr,
            lthr=lthr,
            bodyweight_kg=bodyweight_kg,
            weight_unit=weight_unit,
            distance_unit=distance_unit,
            training_goal=training_goal,
        )

    def update(self, **fields: Any) -> AthleteProfile:
        if not fields:
            return self.get()
        unknown = set(fields) - _ALLOWED_FIELDS
        if unknown:
            raise ValueError(f"Unknown athlete profile field(s): {sorted(unknown)}")

        set_clause = ", ".join(f"{col} = %s" for col in fields)
        with self._db.connection() as conn:
            conn.execute("INSERT INTO athlete_profile (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
            conn.execute(
                f"UPDATE athlete_profile SET {set_clause}, updated_at = now() WHERE id = 1",
                tuple(fields.values()),
            )
        return self.get()
