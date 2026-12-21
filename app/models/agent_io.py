"""Structured Pydantic schemas passed as Gemini `response_schema` contracts.

Array-of-objects fields (`list[PronounResolution]`, `list[ChartParam]`) are
used intentionally instead of `dict[str, str]` because Gemini's Developer API
structured-output mode rejects JSON Schemas requiring `additionalProperties`.
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.models.enums import Intent, RunClassification


class TargetEntity(BaseModel):
    type: str  # "workout" | "activity" | "exercise" | "period" | "null"
    ref: str


class PronounResolution(BaseModel):
    pronoun: str
    resolved_to: str


class OrchestratorOutput(BaseModel):
    intent: Intent
    target_entity: TargetEntity | None = None
    needs_data: list[str] = Field(default_factory=lambda: ["none"])
    needs_chart: bool = False
    resolved_pronouns: list[PronounResolution] = Field(default_factory=list)
    route_to: str = "conversation"


class ChartParam(BaseModel):
    key: str
    value: str


class ChartSelection(BaseModel):
    chart_id: str
    params: list[ChartParam] = Field(default_factory=list)
    caption: str = ""


class StrengthAnalysis(BaseModel):
    headline: str
    what_went_well: list[str]
    what_to_improve: list[str]
    next_session: str
    watch_out: str | None = None


class EnduranceAnalysis(BaseModel):
    classification: RunClassification
    classification_confidence: float
    headline: str
    execution: str
    what_went_well: list[str]
    what_to_improve: list[str]
    next_session: str
    load_context: str


class ConversationReply(BaseModel):
    reply_markdown: str
    updated_focus: TargetEntity | None = None


class ExerciseMuscleClassification(BaseModel):
    primary: list[str] = Field(default_factory=list)
    secondary: list[str] = Field(default_factory=list)
    confidence: float
