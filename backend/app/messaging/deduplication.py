"""Application-level duplicate message detection backed by SQLite."""

from __future__ import annotations

from app.storage.database import DatabaseManager, utc_now_iso


class DeduplicationManager:
    """Tracks processed message IDs in SQLite to suppress duplicate processing."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def get_processed_result(self, message_id: str) -> str | None:
        """Return recorded processing_result if message_id was already processed, else None."""
        with self.db._lock:
            conn = self.db.connect()
            row = conn.execute(
                "SELECT processing_result FROM processed_messages WHERE message_id = ?",
                (message_id,),
            ).fetchone()
            return str(row["processing_result"]) if row is not None else None

    def mark_processed(self, message_id: str, processing_result: str) -> None:
        """Record message_id as processed with its outcome (idempotent)."""
        now = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO processed_messages (message_id, processed_at, processing_result)
                VALUES (?, ?, ?)
                ON CONFLICT(message_id) DO UPDATE SET
                    processed_at = excluded.processed_at,
                    processing_result = excluded.processing_result
                """,
                (message_id, now, processing_result),
            )
