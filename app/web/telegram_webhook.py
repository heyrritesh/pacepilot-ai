"""Telegram webhook handler with silent 200 drops and update_id dedupe metadata."""
from __future__ import annotations

import json
import logging
from typing import Protocol

from app.security.auth import event_hash, is_owner_chat, verify_telegram_secret
from app.web.types import WebResponse

logger = logging.getLogger(__name__)


class QueuePublisher(Protocol):
    def publish(self, destination_url: str, payload: dict, delay_seconds: int | None = None) -> dict: ...


def _extract_chat_id(update: dict) -> int | None:
    message = update.get("message") or update.get("edited_message")
    if isinstance(message, dict):
        return message.get("chat", {}).get("id")
    callback = update.get("callback_query")
    if isinstance(callback, dict):
        return callback.get("message", {}).get("chat", {}).get("id")
    return None


def handle_post(
    headers: dict[str, str],
    body: bytes,
    *,
    webhook_secret: str,
    owner_chat_id: int,
    queue: QueuePublisher,
    worker_url: str,
) -> WebResponse:
    secret_header = (
        headers.get("X-Telegram-Bot-Api-Secret-Token")
        or headers.get("x-telegram-bot-api-secret-token")
    )
    if not verify_telegram_secret(secret_header, webhook_secret):
        return WebResponse(status=200, body=b"")  # Never reveal endpoint existence with 401

    try:
        update = json.loads(body)
    except (json.JSONDecodeError, TypeError):
        return WebResponse(status=200, body=b"")

    chat_id = _extract_chat_id(update)
    if chat_id is None:
        return WebResponse(status=200, body=b"")

    if not is_owner_chat(chat_id, owner_chat_id):
        try:
            queue.publish(worker_url, {"kind": "telegram_non_owner", "chat_id": chat_id})
        except Exception:
            logger.exception("Failed to enqueue non-owner Telegram notice.")
        return WebResponse(status=200, body=b"")

    payload: dict = {"kind": "telegram_update", "update": update}
    update_id = update.get("update_id")
    if update_id is not None:
        payload["event_hash"] = event_hash("telegram", str(update_id), "update", 0)

    try:
        queue.publish(worker_url, payload)
    except Exception:
        logger.exception("Failed to enqueue Telegram update.")
    return WebResponse(status=200, body=b"")
