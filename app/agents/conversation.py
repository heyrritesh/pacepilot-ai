"""Conversation Agent — handles concise Mode B follow-up replies."""
from __future__ import annotations

import logging

from app.clients.gemini import GeminiClient, GeminiDailyCapExceeded, GeminiStructuredOutputError
from app.models.agent_io import ConversationReply
from app.prompts.loader import load_prompt

logger = logging.getLogger(__name__)


class ConversationAgent:
    def __init__(self, gemini: GeminiClient, model: str) -> None:
        self._gemini = gemini
        self._model = model

    def reply(
        self,
        *,
        training_goal: str,
        session_context: str,
        recent_turns: str,
        fetched_data_json: str,
        raw_activity_text: str,
        user_message: str,
    ) -> ConversationReply:
        prompt = load_prompt(
            "conversation",
            training_goal=training_goal,
            session_context=session_context,
            recent_turns=recent_turns,
            fetched_data_json=fetched_data_json,
            raw_activity_text=raw_activity_text[:2000],
            user_message=user_message,
        )
        try:
            return self._gemini.generate_structured(
                model=self._model,
                prompt=prompt,
                response_schema=ConversationReply,
                max_retries=1,
            )
        except GeminiDailyCapExceeded:
            logger.warning("ConversationAgent hit daily Gemini cap.")
            return ConversationReply(
                reply_markdown=(
                    "Daily AI call limit reached for today (resets at midnight UTC). "
                    "Commands like `/week`, `/pr`, and `/last` still work directly from your stored metrics."
                )
            )
        except GeminiStructuredOutputError:
            logger.warning("ConversationAgent could not produce a valid reply.")
            return ConversationReply(
                reply_markdown=(
                    "I hit a temporary issue generating that reply. Please try again in a moment, "
                    "or use `/week`, `/pr`, or `/last`."
                )
            )
