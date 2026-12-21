"""Irreversibly wipe all VayuFit data from PostgreSQL and Redis session keys."""
from __future__ import annotations

from app.config import get_settings
from app.platform.bootstrap import build_database, build_redis

_TABLES = (
    "briefings",
    "personal_records",
    "exercise_sets",
    "metrics",
    "activities",
    "event_log",
    "learned_exercise_muscles",
    "oauth_tokens",
)


def main() -> None:
    confirm = input(
        "This permanently deletes ALL VayuFit data (Postgres + active session cache). "
        "Type DELETE to continue: "
    )
    if confirm.strip() != "DELETE":
        print("Aborted.")
        return

    settings = get_settings()
    db = build_database(settings)
    with db.connection() as conn:
        for table in _TABLES:
            conn.execute(f"TRUNCATE TABLE {table} CASCADE")

    redis = build_redis(settings)
    redis.delete(f"session:{settings.telegram_owner_chat_id}")
    print("All VayuFit data deleted.")


if __name__ == "__main__":
    main()
