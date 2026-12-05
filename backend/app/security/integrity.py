"""Canonical JSON serialization and SHA-256 integrity verification for MeshSOS messages."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def canonicalize_message_fields(message_data: dict[str, Any]) -> bytes:
    """Serialize immutable origin message fields into canonical UTF-8 JSON bytes."""
    canonical_payload = {
        "message_id": message_data["message_id"],
        "protocol_version": message_data["protocol_version"],
        "sender_id": message_data["sender_id"],
        "destination_id": message_data["destination_id"],
        "created_at": message_data["created_at"],
        "expires_at": message_data.get("expires_at"),
        "priority": message_data["priority"],
        "payload": message_data["payload"],
    }
    return json.dumps(
        canonical_payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def compute_message_checksum(message_data: dict[str, Any]) -> str:
    """Compute SHA-256 hex digest over canonical origin message fields."""
    canonical_bytes = canonicalize_message_fields(message_data)
    return hashlib.sha256(canonical_bytes).hexdigest()


def verify_message_checksum(message_data: dict[str, Any]) -> bool:
    """Return True if the message's checksum matches its canonical SHA-256 digest."""
    expected = compute_message_checksum(message_data)
    actual = str(message_data.get("checksum", "")).lower()
    return actual == expected
