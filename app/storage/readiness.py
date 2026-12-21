"""PostgreSQL persistence for daily bodyweight, sleep, soreness, and energy logs."""
from __future__ import annotations

from datetime import date
from typing import Any

from app.storage.db import Database


class ReadinessRepo:
    def __init__(self, db: Database) -> None:
        self._db = db

    def upsert(
        self,
        *,
        log_date: date,
        bodyweight_kg: float | None = None,
        sleep_hours: float | None = None,
        soreness: int | None = None,
        energy: int | None = None,
        notes: str = "",
    ) -> dict[str, Any]:
        with self._db.connection() as conn:
            conn.execute(
                """
                INSERT INTO readiness_logs (log_date, bodyweight_kg, sleep_hours, soreness, energy, notes, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, now())
                ON CONFLICT (log_date) DO UPDATE SET
                    bodyweight_kg = COALESCE(EXCLUDED.bodyweight_kg, readiness_logs.bodyweight_kg),
                    sleep_hours = COALESCE(EXCLUDED.sleep_hours, readiness_logs.sleep_hours),
                    soreness = COALESCE(EXCLUDED.soreness, readiness_logs.soreness),
                    energy = COALESCE(EXCLUDED.energy, readiness_logs.energy),
                    notes = EXCLUDED.notes,
                    updated_at = now()
                """,
                (log_date, bodyweight_kg, sleep_hours, soreness, energy, notes),
            )
            row = conn.execute(
                """
                SELECT log_date, bodyweight_kg, sleep_hours, soreness, energy, notes
                FROM readiness_logs
                WHERE log_date = %s
                """,
                (log_date,),
            ).fetchone()
        return _row_to_dict(row)

    def list_recent(self, limit: int = 30) -> list[dict[str, Any]]:
        with self._db.connection() as conn:
            rows = conn.execute(
                """
                SELECT log_date, bodyweight_kg, sleep_hours, soreness, energy, notes
                FROM readiness_logs
                ORDER BY log_date DESC
                LIMIT %s
                """,
                (limit,),
            ).fetchall()
        return [_row_to_dict(r) for r in reversed(rows)]

    def latest(self) -> dict[str, Any] | None:
        with self._db.connection() as conn:
            row = conn.execute(
                """
                SELECT log_date, bodyweight_kg, sleep_hours, soreness, energy, notes
                FROM readiness_logs
                ORDER BY log_date DESC
                LIMIT 1
                """
            ).fetchone()
        return _row_to_dict(row) if row else None

    def delete(self, log_date: date) -> bool:
        with self._db.connection() as conn:
            cursor = conn.execute("DELETE FROM readiness_logs WHERE log_date = %s", (log_date,))
            return cursor.rowcount > 0


def _row_to_dict(row: Any) -> dict[str, Any]:
    return {
        "log_date": row[0].isoformat() if hasattr(row[0], "isoformat") else str(row[0]),
        "bodyweight_kg": float(row[1]) if row[1] is not None else None,
        "sleep_hours": float(row[2]) if row[2] is not None else None,
        "soreness": int(row[3]) if row[3] is not None else None,
        "energy": int(row[4]) if row[4] is not None else None,
        "notes": str(row[5] or ""),
    }
