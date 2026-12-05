"""Pydantic models for MeshSOS application messages, statuses, and acknowledgements."""

from __future__ import annotations

import uuid
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from app.security.integrity import compute_message_checksum
from app.storage.database import utc_now_iso


class MessagePriority(str, Enum):
    NORMAL = "NORMAL"
    HIGH = "HIGH"


class MessageStatus(str, Enum):
    CREATED = "CREATED"
    SENT = "SENT"
    STORED = "STORED"
    FORWARDED = "FORWARDED"
    DELIVERED = "DELIVERED"
    EXPIRED = "EXPIRED"
    FAILED = "FAILED"


class AckType(str, Enum):
    STORED = "STORED"
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"


class MeshMessage(BaseModel):
    """Application-layer message structure (Section 9)."""

    message_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    protocol_version: str = Field(default="1.0")
    sender_id: str = Field(..., min_length=1, max_length=64)
    destination_id: str = Field(..., min_length=1, max_length=64)
    created_at: str = Field(default_factory=utc_now_iso)
    expires_at: str | None = None
    priority: MessagePriority = MessagePriority.NORMAL
    payload: str = Field(..., min_length=1, max_length=65536)
    hop_count: int = Field(default=0, ge=0)
    max_hops: int = Field(default=5, ge=1, le=32)
    previous_hop: str | None = None
    checksum: str = Field(default="")
    # Optional hop trace used for reverse-route acknowledgement & dashboard visualization
    route_trace: list[str] = Field(default_factory=list)

    @classmethod
    def create(
        cls,
        sender_id: str,
        destination_id: str,
        payload: str,
        protocol_version: str = "1.0",
        priority: MessagePriority | str = MessagePriority.NORMAL,
        expires_at: str | None = None,
        max_hops: int = 5,
    ) -> "MeshMessage":
        msg = cls(
            sender_id=sender_id,
            destination_id=destination_id,
            payload=payload,
            protocol_version=protocol_version,
            priority=MessagePriority(priority),
            expires_at=expires_at,
            hop_count=0,
            max_hops=max_hops,
            previous_hop=sender_id,
            route_trace=[sender_id],
        )
        msg.checksum = compute_message_checksum(msg.model_dump(mode="json"))
        return msg


class AcknowledgementMessage(BaseModel):
    """Application-level delivery or storage acknowledgement."""

    ack_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    message_id: str = Field(..., min_length=1)
    ack_type: AckType
    origin_peer_id: str = Field(..., min_length=1)
    target_peer_id: str = Field(..., min_length=1)
    hop_path: list[str] = Field(default_factory=list)
    reverse_route: list[str] = Field(default_factory=list)
    timestamp: str = Field(default_factory=utc_now_iso)
    details: dict[str, Any] = Field(default_factory=dict)
