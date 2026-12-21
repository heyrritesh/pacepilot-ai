"""Apply all SQL schema migrations in order (safe to re-run)."""
from __future__ import annotations

from pathlib import Path

from app.config import get_settings
from app.storage.db import Database


def main() -> None:
    settings = get_settings()
    applied = Database(settings.database_url).apply_migrations(Path("migrations"))
    print(f"Applied migrations: {', '.join(applied)}")


if __name__ == "__main__":
    main()
