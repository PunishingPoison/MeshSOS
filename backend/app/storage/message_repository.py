"""SQLite repository for MeshSOS messages and delivery events."""

from __future__ import annotations

import json
from typing import Any

from app.messaging.message_model import MeshMessage, MessageStatus
from app.storage.database import DatabaseManager


class MessageRepository:
    """Persists and queries application messages in a peer's SQLite database."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def save_message(
        self,
        msg: MeshMessage,
        status: MessageStatus | str,
        last_error: str | None = None,
    ) -> None:
        status_val = status.value if isinstance(status, MessageStatus) else status
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO messages (
                    message_id, sender_id, destination_id, payload,
                    created_at, expires_at, priority, checksum,
                    hop_count, max_hops, status, last_error
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(message_id) DO UPDATE SET
                    hop_count = MAX(messages.hop_count, excluded.hop_count),
                    status = excluded.status,
                    last_error = excluded.last_error
                """,
                (
                    msg.message_id,
                    msg.sender_id,
                    msg.destination_id,
                    msg.payload,
                    msg.created_at,
                    msg.expires_at,
                    msg.priority.value,
                    msg.checksum,
                    msg.hop_count,
                    msg.max_hops,
                    status_val,
                    last_error,
                ),
            )

    def update_status(
        self,
        message_id: str,
        status: MessageStatus | str,
        hop_count: int | None = None,
        last_error: str | None = None,
    ) -> None:
        status_val = status.value if isinstance(status, MessageStatus) else status
        with self.db.transaction() as conn:
            if hop_count is not None:
                conn.execute(
                    """
                    UPDATE messages
                    SET status = ?, hop_count = MAX(hop_count, ?), last_error = ?
                    WHERE message_id = ?
                    """,
                    (status_val, hop_count, last_error, message_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE messages
                    SET status = ?, last_error = ?
                    WHERE message_id = ?
                    """,
                    (status_val, last_error, message_id),
                )

    def get_message(self, message_id: str) -> dict[str, Any] | None:
        with self.db._lock:
            conn = self.db.connect()
            row = conn.execute(
                "SELECT * FROM messages WHERE message_id = ?",
                (message_id,),
            ).fetchone()
            if row is None:
                return None
            return self._enrich_message_row(conn, dict(row))

    def list_messages(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.db._lock:
            conn = self.db.connect()
            rows = conn.execute(
                """
                SELECT * FROM messages
                ORDER BY
                    CASE WHEN priority = 'HIGH' THEN 0 ELSE 1 END,
                    created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            if not rows:
                return []

            msg_dicts = [dict(r) for r in rows]
            msg_ids = [m["message_id"] for m in msg_dicts]
            placeholders = ",".join("?" for _ in msg_ids)
            ev_rows = conn.execute(
                f"""
                SELECT event_id, message_id, peer_id, event_type, event_timestamp, details
                FROM delivery_events
                WHERE message_id IN ({placeholders})
                ORDER BY event_timestamp ASC
                """,
                msg_ids,
            ).fetchall()

            events_by_msg: dict[str, list[Any]] = {mid: [] for mid in msg_ids}
            for ev in ev_rows:
                events_by_msg[ev["message_id"]].append(ev)

            return [
                self._attach_events(m, events_by_msg.get(m["message_id"], []))
                for m in msg_dicts
            ]

    def _enrich_message_row(self, conn: Any, msg_dict: dict[str, Any]) -> dict[str, Any]:
        events = conn.execute(
            """
            SELECT event_id, peer_id, event_type, event_timestamp, details
            FROM delivery_events
            WHERE message_id = ?
            ORDER BY event_timestamp ASC
            """,
            (msg_dict["message_id"],),
        ).fetchall()
        return self._attach_events(msg_dict, events)

    def _attach_events(self, msg_dict: dict[str, Any], events: list[Any]) -> dict[str, Any]:
        parsed_events = []
        route_trace: list[str] = []
        latency_ms: float | None = None
        for ev in events:
            details_obj = json.loads(ev["details"]) if ev["details"] else {}
            parsed_events.append(
                {
                    "event_id": ev["event_id"],
                    "peer_id": ev["peer_id"],
                    "event_type": ev["event_type"],
                    "event_timestamp": ev["event_timestamp"],
                    "details": details_obj,
                }
            )
            if isinstance(details_obj, dict):
                if "route_trace" in details_obj and isinstance(details_obj["route_trace"], list):
                    route_trace = details_obj["route_trace"]
                elif "hop_path" in details_obj and isinstance(details_obj["hop_path"], list):
                    route_trace = details_obj["hop_path"]
                if "latency_ms" in details_obj and details_obj["latency_ms"] is not None:
                    latency_ms = float(details_obj["latency_ms"])

        msg_dict["events"] = parsed_events
        msg_dict["route_trace"] = route_trace
        msg_dict["latency_ms"] = latency_ms
        return msg_dict
