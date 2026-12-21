"""Thin PostgreSQL connection wrapper suitable for serverless cold starts."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import psycopg


class Database:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def connection(self) -> Iterator[psycopg.Connection]:
        conn = psycopg.connect(self._dsn)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def apply_migrations(self, migrations_dir: Path | str) -> list[str]:
        """Apply all idempotent `*.sql` files in filename order."""
        applied: list[str] = []
        directory = Path(migrations_dir)
        for path in sorted(directory.glob("*.sql")):
            sql = path.read_text(encoding="utf-8")
            with self.connection() as conn:
                conn.execute(sql)
            applied.append(path.name)
        return applied
