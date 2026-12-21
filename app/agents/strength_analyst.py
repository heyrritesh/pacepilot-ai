"""Strength Analyst agent with deterministic fallback for LLM outages or cap limits."""
from __future__ import annotations

import logging

from app.clients.gemini import GeminiClient, GeminiDailyCapExceeded, GeminiStructuredOutputError
from app.models.agent_io import StrengthAnalysis
from app.models.workout import StrengthWorkoutContext
from app.prompts.loader import load_prompt

logger = logging.getLogger(__name__)


def deterministic_strength_analysis(context: StrengthWorkoutContext) -> StrengthAnalysis:
    """Zero-LLM fallback summary grounded strictly in pre-computed metrics."""
    went_well = [
        f"Logged {context.total_volume_kg:.0f} kg across {context.working_set_count} working sets ({context.total_reps} reps)."
    ]
    if context.personal_records:
        went_well.append(f"Hit {len(context.personal_records)} personal record(s) in this session.")
    if context.density_kg_per_min > 0:
        went_well.append(f"Session density: {context.density_kg_per_min:.1f} kg/min.")

    to_improve = ["AI coaching analysis is temporarily unavailable — review the set breakdown above."]
    if context.push_pull_ratio is not None and (context.push_pull_ratio > 1.5 or context.push_pull_ratio < 0.67):
        to_improve.append(
            f"Push/pull ratio was {context.push_pull_ratio:.2f}; consider balancing opposing movements next session."
        )

    watch_out = "; ".join(context.parser_warnings) if context.parser_warnings else None
    return StrengthAnalysis(
        headline=f"{context.title}: {context.total_volume_kg:.0f} kg total volume ({context.working_set_count} working sets).",
        what_went_well=went_well,
        what_to_improve=to_improve,
        next_session="Aim to repeat key working loads with +1 rep or +2.5 kg where form stayed solid.",
        watch_out=watch_out,
    )


class StrengthAnalystAgent:
    def __init__(self, gemini: GeminiClient, model: str) -> None:
        self._gemini = gemini
        self._model = model

    def analyze(
        self,
        *,
        context: StrengthWorkoutContext,
        recent_history_json: str,
        raw_activity_text: str,
        training_goal: str,
    ) -> StrengthAnalysis:
        prompt = load_prompt(
            "strength_analyst",
            training_goal=training_goal,
            workout_context_json=context.model_dump_json(indent=2),
            recent_history_json=recent_history_json,
            raw_activity_text=raw_activity_text[:2000],
        )
        try:
            return self._gemini.generate_structured(
                model=self._model,
                prompt=prompt,
                response_schema=StrengthAnalysis,
                max_retries=1,
            )
        except (GeminiDailyCapExceeded, GeminiStructuredOutputError):
            logger.warning("StrengthAnalyst falling back to deterministic summary.")
            return deterministic_strength_analysis(context)
