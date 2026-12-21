"""Endurance Analyst agent with deterministic fallback for LLM outages or cap limits."""
from __future__ import annotations

import logging

from app.clients.gemini import GeminiClient, GeminiDailyCapExceeded, GeminiStructuredOutputError
from app.models.agent_io import EnduranceAnalysis
from app.models.workout import EnduranceWorkoutContext
from app.prompts.loader import load_prompt

logger = logging.getLogger(__name__)


def deterministic_endurance_analysis(context: EnduranceWorkoutContext) -> EnduranceAnalysis:
    """Zero-LLM fallback summary grounded strictly in pre-computed metrics."""
    dist_km = context.distance_m / 1000.0
    mins = context.moving_time_s / 60.0
    went_well = [f"Completed {dist_km:.2f} km in {mins:.0f} min ({context.classification.value})."]
    if context.avg_hr is not None:
        went_well.append(f"Average HR: {context.avg_hr:.0f} bpm.")
    if context.decoupling_pct is not None:
        went_well.append(f"Aerobic decoupling: {context.decoupling_pct:.1f}%.")

    load_msg = "Rolling 28-day load history is still building."
    if context.load_context and context.load_context.chronic_28d_load > 0:
        load_msg = (
            f"7-day volume: {context.load_context.weekly_distance_km:.1f} km | "
            f"ACWR: {context.load_context.acwr:.2f}."
        )

    return EnduranceAnalysis(
        classification=context.classification,
        classification_confidence=context.classification_confidence,
        headline=f"{context.sport_type}: {dist_km:.2f} km ({context.classification.value}).",
        execution="; ".join(context.classification_evidence) or "Deterministic metrics captured above.",
        what_went_well=went_well,
        what_to_improve=["AI coaching narrative is temporarily unavailable — numeric metrics remain accurate."],
        next_session="Keep your next easy day truly aerobic (Z1–Z2) before adding intensity.",
        load_context=load_msg,
    )


class EnduranceAnalystAgent:
    def __init__(self, gemini: GeminiClient, model: str) -> None:
        self._gemini = gemini
        self._model = model

    def analyze(
        self,
        *,
        context: EnduranceWorkoutContext,
        recent_history_json: str,
        raw_activity_text: str,
        training_goal: str,
    ) -> EnduranceAnalysis:
        prompt = load_prompt(
            "endurance_analyst",
            training_goal=training_goal,
            workout_context_json=context.model_dump_json(indent=2),
            recent_history_json=recent_history_json,
            raw_activity_text=raw_activity_text[:2000],
        )
        try:
            return self._gemini.generate_structured(
                model=self._model,
                prompt=prompt,
                response_schema=EnduranceAnalysis,
                max_retries=1,
            )
        except (GeminiDailyCapExceeded, GeminiStructuredOutputError):
            logger.warning("EnduranceAnalyst falling back to deterministic summary.")
            return deterministic_endurance_analysis(context)
