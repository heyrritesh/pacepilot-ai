"""Intermediate parsed workout structures emitted by activity description parsers."""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.models.enums import SetType


class RawParsedSet(BaseModel):
    weight_kg: float
    reps: int
    set_type: SetType = SetType.NORMAL


class RawParsedExercise(BaseModel):
    exercise_name: str
    sets: list[RawParsedSet] = Field(default_factory=list)


class RawParsedWorkout(BaseModel):
    title: str
    exercises: list[RawParsedExercise] = Field(default_factory=list)
    parser_warnings: list[str] = Field(default_factory=list)
