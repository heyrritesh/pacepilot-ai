"""Apply all SQL schema migrations in order (safe to re-run)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402
from app.storage.db import Database  # noqa: E402


def main() -> None:
    settings = get_settings()
    applied = Database(settings.database_url).apply_migrations(ROOT / "migrations")
    print(f"Applied migrations: {', '.join(applied)}")


if __name__ == "__main__":
    main()
