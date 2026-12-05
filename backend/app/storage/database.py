"""SQLite database connection and schema lifecycle management for a single peer."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


class DatabaseManager:
    """Manages an isolated SQLite database for a single MeshSOS peer process."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None

    def connect(self) -> sqlite3.Connection:
        """Open the SQLite connection (creating parent directories if needed) and initialize schema."""
        with self._lock:
            if self._conn is not None:
                return self._conn

            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(
                self.db_path,
                check_same_thread=False,
                isolation_level=None,
            )
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = NORMAL;")
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("PRAGMA busy_timeout = 5000;")

            schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
            conn.executescript(schema_sql)
            self._conn = conn
            return conn

    def close(self) -> None:
        """Close the SQLite connection cleanly."""
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Provide a serialized, atomic SQLite transaction context."""
        with self._lock:
            conn = self.connect()
            conn.execute("BEGIN IMMEDIATE;")
            try:
                yield conn
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise

    def upsert_peer(
        self,
        peer_id: str,
        ip_address: str,
        tcp_port: int,
        udp_port: int,
        status: str,
        certificate_identity: str | None = None,
        last_seen: str | None = None,
    ) -> None:
        """Insert or update a peer record in the peers table."""
        now = utc_now_iso()
        seen = last_seen or now
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO peers (
                    peer_id, ip_address, tcp_port, udp_port,
                    last_seen, status, certificate_identity, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(peer_id) DO UPDATE SET
                    ip_address = excluded.ip_address,
                    tcp_port = excluded.tcp_port,
                    udp_port = excluded.udp_port,
                    last_seen = excluded.last_seen,
                    status = excluded.status,
                    certificate_identity = COALESCE(excluded.certificate_identity, peers.certificate_identity)
                """,
                (peer_id, ip_address, tcp_port, udp_port, seen, status, certificate_identity, now),
            )

    def record_event(
        self,
        peer_id: str,
        event_type: str,
        message_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> str:
        """Insert a structured event row into delivery_events."""
        event_id = str(uuid.uuid4())
        now = utc_now_iso()
        serialized_details = json.dumps(details, ensure_ascii=False) if details is not None else None
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO delivery_events (
                    event_id, message_id, peer_id, event_type, event_timestamp, details
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (event_id, message_id, peer_id, event_type, now, serialized_details),
            )
        return event_id

    def get_peer(self, peer_id: str) -> dict[str, Any] | None:
        """Fetch a single peer row by peer_id."""
        with self._lock:
            conn = self.connect()
            row = conn.execute("SELECT * FROM peers WHERE peer_id = ?", (peer_id,)).fetchone()
            return dict(row) if row is not None else None

    def list_events(self, limit: int = 100) -> list[dict[str, Any]]:
        """Return recent events from delivery_events ordered newest-first."""
        with self._lock:
            conn = self.connect()
            rows = conn.execute(
                "SELECT * FROM delivery_events ORDER BY event_timestamp DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def list_tables(self) -> list[str]:
        """Return all user table names present in this SQLite database."""
        with self._lock:
            conn = self.connect()
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
            return [r["name"] for r in rows]
