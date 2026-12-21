"""Gemini client with structured JSON output, retries, and Redis daily call-cap guardrails."""
from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from app.storage.redis import UpstashRedis

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class GeminiDailyCapExceeded(RuntimeError):
    """Raised when the configured daily Gemini API call limit is reached."""


class GeminiStructuredOutputError(RuntimeError):
    """Raised when structured JSON cannot be validated after retries."""


def _seconds_until_midnight_utc() -> int:
    now = datetime.now(timezone.utc)
    tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(int((tomorrow - now).total_seconds()), 1)


def _daily_key() -> str:
    return f"gemini:calls:{datetime.now(timezone.utc):%Y-%m-%d}"


class DailyCallCounter:
    """Enforces a hard UTC-day ceiling on Gemini API invocations via Redis."""

    def __init__(self, redis: UpstashRedis, cap: int) -> None:
        self._redis = redis
        self._cap = cap

    @property
    def cap(self) -> int:
        return self._cap

    def current_count(self) -> int:
        raw = self._redis.get(_daily_key())
        return int(raw) if raw else 0

    def check_and_increment(self) -> int:
        key = _daily_key()
        count = self._redis.incr(key)
        if count == 1:
            self._redis.expire(key, _seconds_until_midnight_utc())
        if count > self._cap:
            raise GeminiDailyCapExceeded(
                f"Daily Gemini call cap ({self._cap}) exceeded — using deterministic mode until UTC midnight."
            )
        return count


class ModelRunner(Protocol):
    models: Any


class GeminiClient:
    def __init__(
        self,
        runner: ModelRunner,
        call_counter: DailyCallCounter,
        *,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._runner = runner
        self._call_counter = call_counter
        self._sleep = sleep_fn

    def daily_usage(self) -> tuple[int, int]:
        return self._call_counter.current_count(), self._call_counter.cap

    def generate_structured(
        self,
        *,
        model: str,
        prompt: str,
        response_schema: type[T],
        max_retries: int = 1,
    ) -> T:
        last_error: Exception | None = None
        for attempt in range(max_retries + 1):
            self._call_counter.check_and_increment()
            try:
                response = self._invoke(model, prompt, response_schema)
                return self._parse(response, response_schema)
            except (ValidationError, ValueError) as exc:
                last_error = exc
                logger.warning("Gemini structured output invalid (attempt %d): %s", attempt + 1, exc)
                continue
            except GeminiDailyCapExceeded:
                raise
            except Exception as exc:
                last_error = exc
                logger.warning("Gemini transport/API error (attempt %d): %s", attempt + 1, exc)
                if attempt < max_retries:
                    self._sleep(0.5 * (attempt + 1))
                    continue
                raise GeminiStructuredOutputError(
                    f"Gemini call failed after {max_retries + 1} attempt(s)."
                ) from last_error

        raise GeminiStructuredOutputError(
            f"Gemini returned invalid structured output after {max_retries + 1} attempt(s)."
        ) from last_error

    def _invoke(self, model: str, prompt: str, response_schema: type[T]) -> Any:
        from google.genai import types  # Lazy import keeps unit tests lightweight

        return self._runner.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=response_schema,
            ),
        )

    @staticmethod
    def _parse(response: Any, response_schema: type[T]) -> T:
        parsed = getattr(response, "parsed", None)
        if isinstance(parsed, response_schema):
            return parsed
        text = getattr(response, "text", None)
        if not text:
            raise ValueError("Gemini response contained neither `.parsed` nor `.text`.")
        return response_schema.model_validate_json(text)
