"""Idempotency event log backed by a UNIQUE constraint on `event_hash`."""
from __future__ import annotations

import json
from typing import Any

from app.storage.db import Database


class EventLog:
    def __init__(self, db: Database) -> None:
        self._db = db

    def try_claim(self, *, provider: str, event_hash: str, payload: dict[str, Any]) -> bool:
        """Atomically claim an event. Returns False if it was already claimed."""
        with self._db.connection() as conn:
            row = conn.execute(
                """
                INSERT INTO event_log (provider, event_hash, payload, status)
                VALUES (%s, %s, %s, 'processing')
                ON CONFLICT (event_hash) DO NOTHING
                RETURNING id
                """,
                (provider, event_hash, json.dumps(payload)),
            ).fetchone()
        return row is not None

    def mark_done(self, event_hash: str) -> None:
        with self._db.connection() as conn:
            conn.execute(
                "UPDATE event_log SET status = 'done', processed_at = now() WHERE event_hash = %s",
                (event_hash,),
            )

    def mark_failed(self, event_hash: str) -> None:
        with self._db.connection() as conn:
            conn.execute(
                "UPDATE event_log SET status = 'failed', processed_at = now() WHERE event_hash = %s",
                (event_hash,),
            )

    def list_recent(self, limit: int = 10) -> list[dict[str, Any]]:
        """Return recent webhook events for `/debug` diagnostics."""
        with self._db.connection() as conn:
            rows = conn.execute(
                """
                SELECT provider, status, received_at, processed_at, event_hash
                FROM event_log
                ORDER BY received_at DESC
                LIMIT %s
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "provider": r[0],
                "status": r[1],
                "received_at": r[2].isoformat() if r[2] else None,
                "processed_at": r[3].isoformat() if r[3] else None,
                "event_hash": r[4][:12],
            }
            for r in rows
        ]
