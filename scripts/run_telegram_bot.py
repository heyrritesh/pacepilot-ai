"""Run VayuFit live in Strava-free Telegram long-polling mode (no Vercel/HTTPS needed).

Usage:
    python scripts/run_telegram_bot.py

Connects directly to your real `.env` services:
- Telegram bot (`getUpdates` long polling)
- PostgreSQL (durable workouts, sets, PRs, metrics, briefings)
- Upstash Redis (30-min sliding-window session memory + Gemini daily cap)
- Google Gemini (orchestrator, strength/endurance analysts, chart agent, chat)

When you deploy to Vercel later, run `scripts/setup_telegram_webhook.py set`
to switch seamlessly from polling to webhook mode.
"""
from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.clients.telegram import TelegramClient  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.platform.bootstrap import build_worker_deps  # noqa: E402
from app.security.auth import event_hash, is_owner_chat  # noqa: E402
from app.security.redact import configure_logging  # noqa: E402
from app.web.telegram_webhook import _extract_chat_id  # noqa: E402
from app.web.worker import process_telegram_non_owner, process_telegram_update  # noqa: E402

logger = logging.getLogger(__name__)


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)

    tg = TelegramClient(settings.telegram_bot_token)
    me = tg.get_me()
    if not me.get("ok"):
        raise SystemExit(f"Telegram token check failed: {me}")
    username = me["result"].get("username")

    # Ensure polling works even if an old webhook was previously registered.
    tg.delete_webhook()

    deps = build_worker_deps(settings)
    logger.info("VayuFit live polling started for @%s (owner_chat_id=%s, strava_enabled=%s)", username, settings.telegram_owner_chat_id, settings.strava_enabled)
    print(f"VayuFit is LIVE on @{username}! Send a workout, .gpx/.tcx file, or /start in Telegram.", flush=True)

    offset: int | None = None
    while True:
        try:
            resp = tg.get_updates(offset=offset, timeout=25)
            if not resp.get("ok"):
                logger.warning("getUpdates returned error: %s", resp)
                time.sleep(3)
                continue

            for update in resp.get("result", []):
                update_id = update["update_id"]
                offset = update_id + 1

                chat_id = _extract_chat_id(update)
                if chat_id is None:
                    continue

                if not is_owner_chat(chat_id, settings.telegram_owner_chat_id):
                    process_telegram_non_owner({"chat_id": chat_id}, deps)
                    continue

                h = event_hash("telegram", str(update_id), "update", 0)
                if not deps.event_log.try_claim(provider="telegram", event_hash=h, payload={"update_id": update_id}):
                    continue

                try:
                    process_telegram_update(update, deps)
                    deps.event_log.mark_done(h)
                    logger.info("Processed Telegram update_id=%s", update_id)
                except Exception:
                    deps.event_log.mark_failed(h)
                    logger.exception("Failed handling Telegram update_id=%s", update_id)
        except KeyboardInterrupt:
            print("\nStopping VayuFit bot.")
            break
        except Exception:
            logger.exception("Polling loop error; retrying in 3s.")
            time.sleep(3)


if __name__ == "__main__":
    main()
