"""Validation rules for incoming and forwarded MeshSOS messages."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from app.messaging.message_model import MeshMessage
from app.security.integrity import verify_message_checksum


@dataclass(frozen=True)
class ValidationResult:
    valid: bool
    error_code: str | None = None
    error_detail: str | None = None
    message: MeshMessage | None = None


class MessageValidator:
    """Validates schema, protocol version, peer identities, TTL, hop count, and SHA-256 checksum."""

    def __init__(self, expected_protocol_version: str, valid_peer_ids: set[str]) -> None:
        self.expected_protocol_version = expected_protocol_version
        self.valid_peer_ids = valid_peer_ids

    def validate(self, raw_payload: dict[str, Any]) -> ValidationResult:
        try:
            msg = MeshMessage.model_validate(raw_payload)
        except Exception as exc:
            return ValidationResult(False, "INVALID_SCHEMA", f"Malformed message structure: {exc}")

        if msg.protocol_version != self.expected_protocol_version:
            return ValidationResult(
                False,
                "UNKNOWN_PROTOCOL_VERSION",
                f"Unsupported protocol version: {msg.protocol_version}",
            )

        if msg.sender_id not in self.valid_peer_ids or msg.destination_id not in self.valid_peer_ids:
            return ValidationResult(
                False,
                "INVALID_PEER_IDENTITY",
                f"Unknown sender ({msg.sender_id}) or destination ({msg.destination_id})",
            )

        if not msg.payload.strip():
            return ValidationResult(False, "MALFORMED_PAYLOAD", "Message payload cannot be blank")

        if msg.hop_count > msg.max_hops:
            return ValidationResult(
                False,
                "MAX_HOPS_EXCEEDED",
                f"hop_count ({msg.hop_count}) exceeds max_hops ({msg.max_hops})",
            )

        if msg.expires_at is not None:
            try:
                expires_dt = datetime.fromisoformat(msg.expires_at)
                if expires_dt.tzinfo is None:
                    expires_dt = expires_dt.replace(tzinfo=timezone.utc)
                if datetime.now(timezone.utc) >= expires_dt:
                    return ValidationResult(False, "MESSAGE_EXPIRED", "Message TTL has expired")
            except ValueError as exc:
                return ValidationResult(
                    False,
                    "INVALID_EXPIRY",
                    f"Malformed expires_at timestamp: {exc}",
                )

        if not verify_message_checksum(msg.model_dump(mode="json")):
            return ValidationResult(
                False,
                "CHECKSUM_MISMATCH",
                "SHA-256 integrity validation failed",
            )

        return ValidationResult(True, message=msg)
