"""Secret-redacting logging filter and root logger configuration."""
from __future__ import annotations

import logging
import re

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?:bot)?\d{8,10}:AA[\w-]{25,40}"),  # Telegram bot token (including in bot<token> URLs)
    re.compile(r"\bAIza[\w-]{30,45}\b"),          # Google / Gemini API key
    re.compile(r"\b[0-9a-f]{40}\b"),              # Strava secret / 40-char hex token
    re.compile(r"\b[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\b"),  # JWT
    re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._~+/=-]{16,}"),  # Bearer tokens
)

_REDACTED = "[REDACTED]"


def redact(text: str) -> str:
    result = text
    for pattern in _SECRET_PATTERNS:
        if pattern.groups:
            result = pattern.sub(rf"\1{_REDACTED}", result)
        else:
            result = pattern.sub(_REDACTED, result)
    return result


class RedactingFilter(logging.Filter):
    """Sanitizes log messages and string formatting arguments."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(str(record.msg))
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: redact(str(v)) if not isinstance(v, (int, float)) else v
                    for k, v in record.args.items()
                }
            else:
                record.args = tuple(
                    redact(str(a)) if not isinstance(a, (int, float)) else a
                    for a in record.args
                )
        return True


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    root.setLevel(level.upper())
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    )
    handler.addFilter(RedactingFilter())
    root.handlers = [handler]
    # Prevent httpx from logging full Telegram bot URLs (which embed the bot token) at INFO.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
