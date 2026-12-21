"""Athlete physiological profile model (single-tenant row id=1)."""
from __future__ import annotations

from pydantic import BaseModel


class AthleteProfile(BaseModel):
    max_hr: int | None = None
    resting_hr: int | None = None
    lthr: int | None = None
    bodyweight_kg: float | None = None
    weight_unit: str = "kg"
    distance_unit: str = "km"
    training_goal: str = "Hybrid — lifting + running, general fitness"

    def zone_source(self) -> str:
        """Priority order for HR zone calculation."""
        if self.lthr:
            return "lthr"
        if self.max_hr:
            return "max_hr"
        return "estimate"
