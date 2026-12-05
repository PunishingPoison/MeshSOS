"""SQLite-backed pending message queue for store-and-forward delivery."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.storage.database import DatabaseManager, utc_now_iso


class PendingQueueRepository:
    """Manages durable pending messages waiting for destination or route availability."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def enqueue(
        self,
        message_id: str,
        destination_id: str,
        next_hop: str | None = None,
        retry_delay_sec: float = 1.0,
    ) -> None:
        now = datetime.now(timezone.utc)
        next_retry = (now + timedelta(seconds=retry_delay_sec)).isoformat()
        stored_at = now.isoformat()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO pending_messages (
                    message_id, destination_id, next_hop, retry_count, next_retry_at, stored_at
                )
                VALUES (?, ?, ?, 0, ?, ?)
                ON CONFLICT(message_id) DO UPDATE SET
                    destination_id = excluded.destination_id,
                    next_hop = excluded.next_hop,
                    next_retry_at = excluded.next_retry_at
                """,
                (message_id, destination_id, next_hop, next_retry, stored_at),
            )

    def remove(self, message_id: str) -> bool:
        with self.db.transaction() as conn:
            cur = conn.execute("DELETE FROM pending_messages WHERE message_id = ?", (message_id,))
            return cur.rowcount > 0

    def bump_retry(
        self, message_id: str, next_hop: str | None, retry_delay_sec: float = 2.0
    ) -> int:
        next_retry = (
            datetime.now(timezone.utc) + timedelta(seconds=retry_delay_sec)
        ).isoformat()
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE pending_messages
                SET retry_count = retry_count + 1,
                    next_hop = ?,
                    next_retry_at = ?
                WHERE message_id = ?
                """,
                (next_hop, next_retry, message_id),
            )
            row = conn.execute(
                "SELECT retry_count FROM pending_messages WHERE message_id = ?",
                (message_id,),
            ).fetchone()
            return int(row["retry_count"]) if row is not None else 0

    def list_due_pending(self, ignore_schedule: bool = False) -> list[dict[str, Any]]:
        """Return pending messages joined with message metadata, ordered HIGH priority first."""
        now_iso = utc_now_iso()
        with self.db._lock:
            conn = self.db.connect()
            if ignore_schedule:
                rows = conn.execute(
                    """
                    SELECT p.*, m.sender_id, m.payload, m.created_at,
                           m.expires_at, m.priority, m.checksum, m.hop_count, m.max_hops, m.status
                    FROM pending_messages p
                    JOIN messages m ON m.message_id = p.message_id
                    ORDER BY
                        CASE WHEN m.priority = 'HIGH' THEN 0 ELSE 1 END,
                        p.stored_at ASC
                    """
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT p.*, m.sender_id, m.payload, m.created_at,
                           m.expires_at, m.priority, m.checksum, m.hop_count, m.max_hops, m.status
                    FROM pending_messages p
                    JOIN messages m ON m.message_id = p.message_id
                    WHERE p.next_retry_at <= ?
                    ORDER BY
                        CASE WHEN m.priority = 'HIGH' THEN 0 ELSE 1 END,
                        p.stored_at ASC
                    """,
                    (now_iso,),
                ).fetchall()
            return [dict(r) for r in rows]

    def count(self) -> int:
        with self.db._lock:
            conn = self.db.connect()
            row = conn.execute("SELECT COUNT(*) AS cnt FROM pending_messages").fetchone()
            return int(row["cnt"]) if row is not None else 0
