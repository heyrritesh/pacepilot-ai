"""Manage the Telegram bot webhook (set | info | delete)."""
from __future__ import annotations

import json
import sys

from app.clients.telegram import TelegramClient
from app.config import get_settings


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in {"set", "info", "delete"}:
        raise SystemExit("Usage: python scripts/setup_telegram_webhook.py <set|info|delete>")

    action = sys.argv[1]
    settings = get_settings()
    client = TelegramClient(settings.telegram_bot_token)

    if action == "set":
        result = client.set_webhook(
            url=f"{settings.app_url}/api/webhook/telegram",
            secret_token=settings.telegram_webhook_secret,
            allowed_updates=["message", "callback_query"],
        )
    elif action == "info":
        result = client.get_webhook_info()
    else:
        result = client.delete_webhook()

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
