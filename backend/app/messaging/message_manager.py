"""Core message creation, validation, deduplication, and delivery orchestration."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from app.discovery.peer_registry import PeerRegistry
from app.messaging.acknowledgement import build_ack
from app.messaging.deduplication import DeduplicationManager
from app.messaging.message_model import (
    AcknowledgementMessage,
    AckType,
    MeshMessage,
    MessagePriority,
    MessageStatus,
)
from app.messaging.message_validator import MessageValidator
from app.monitoring.event_logger import log_event
from app.networking.connection_manager import ConnectionManager
from app.networking.message_framing import WireEnvelope
from app.networking.tcp_client import TCPTransportError
from app.storage.database import DatabaseManager
from app.storage.message_repository import MessageRepository


class MessageManager:
    """Handles message lifecycle for a single peer (Phase 4 direct messaging; extended in Phases 5-6)."""

    def __init__(
        self,
        peer_id: str,
        protocol_version: str,
        max_hops: int,
        valid_peer_ids: set[str],
        db: DatabaseManager,
        registry: PeerRegistry,
        connection_manager: ConnectionManager,
        logger: logging.Logger,
    ) -> None:
        self.peer_id = peer_id
        self.protocol_version = protocol_version
        self.max_hops = max_hops
        self.db = db
        self.registry = registry
        self.connection_manager = connection_manager
        self.logger = logger

        self.repo = MessageRepository(db)
        self.dedup = DeduplicationManager(db)
        self.validator = MessageValidator(
            expected_protocol_version=protocol_version,
            valid_peer_ids=valid_peer_ids,
        )
        self.duplicate_suppressed_count: int = 0
        self.rejected_message_count: int = 0

    async def send_message(
        self,
        destination_id: str,
        payload: str,
        priority: MessagePriority | str = MessagePriority.NORMAL,
        ttl_seconds: float | None = None,
    ) -> dict[str, Any]:
        """Create a MeshMessage and send it directly to destination_id (Phase 4)."""
        expires_at: str | None = None
        if ttl_seconds is not None:
            expires_at = (
                datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)
            ).isoformat()

        msg = MeshMessage.create(
            sender_id=self.peer_id,
            destination_id=destination_id,
            payload=payload,
            protocol_version=self.protocol_version,
            priority=priority,
            expires_at=expires_at,
            max_hops=self.max_hops,
        )
        self.repo.save_message(msg, MessageStatus.CREATED)
        self.db.record_event(
            peer_id=self.peer_id,
            event_type="MESSAGE_CREATED",
            message_id=msg.message_id,
            details={"destination_id": destination_id, "priority": msg.priority.value},
        )

        peer = self.registry.get(destination_id)
        if peer is None:
            self.repo.update_status(msg.message_id, MessageStatus.FAILED, last_error="Unknown destination")
            return self.repo.get_message(msg.message_id) or {}

        # Increment hop_count for transmission to next hop
        wire_msg = msg.model_copy(update={"hop_count": 1, "previous_hop": self.peer_id})
        try:
            self.repo.update_status(msg.message_id, MessageStatus.SENT)
            self.db.record_event(
                peer_id=self.peer_id,
                event_type="MESSAGE_SENT",
                message_id=msg.message_id,
                details={"next_hop": destination_id},
            )
            response = await self.connection_manager.send(
                host=peer.ip_address,
                port=peer.tcp_port,
                msg_type="DATA",
                payload=wire_msg.model_dump(mode="json"),
                expected_peer_id=destination_id,
                expect_response=True,
            )
            if response is not None and response.msg_type == "ACK":
                ack = AcknowledgementMessage.model_validate(response.payload)
                await self.handle_incoming_ack(ack, response.sender_peer_id)
        except TCPTransportError as exc:
            self.repo.update_status(msg.message_id, MessageStatus.FAILED, last_error=str(exc))
            self.db.record_event(
                peer_id=self.peer_id,
                event_type="MESSAGE_FAILED",
                message_id=msg.message_id,
                details={"error": str(exc)},
            )

        return self.repo.get_message(msg.message_id) or {}

    async def handle_incoming_data(
        self, raw_payload: dict[str, Any], from_peer_id: str
    ) -> WireEnvelope:
        """Validate, deduplicate, and accept an incoming DATA message."""
        validation = self.validator.validate(raw_payload)
        if not validation.valid or validation.message is None:
            self.rejected_message_count += 1
            msg_id = str(raw_payload.get("message_id", "unknown"))
            self.db.record_event(
                peer_id=self.peer_id,
                event_type="MESSAGE_REJECTED",
                message_id=msg_id if msg_id != "unknown" else None,
                details={
                    "from_peer": from_peer_id,
                    "error_code": validation.error_code,
                    "error_detail": validation.error_detail,
                },
            )
            log_event(
                self.logger,
                event_type="MESSAGE_REJECTED",
                message=f"Rejected message from {from_peer_id}: {validation.error_code}",
                level=logging.WARNING,
                details={"error_code": validation.error_code, "error_detail": validation.error_detail},
            )
            ack = AcknowledgementMessage(
                message_id=msg_id,
                ack_type=AckType.FAILED,
                origin_peer_id=self.peer_id,
                target_peer_id=str(raw_payload.get("sender_id", from_peer_id)),
                details={
                    "error_code": validation.error_code,
                    "error_detail": validation.error_detail,
                },
            )
            return WireEnvelope(
                msg_type="ACK",
                sender_peer_id=self.peer_id,
                payload=ack.model_dump(mode="json"),
            )

        msg = validation.message
        existing_result = self.dedup.get_processed_result(msg.message_id)
        if existing_result is not None:
            self.duplicate_suppressed_count += 1
            self.db.record_event(
                peer_id=self.peer_id,
                event_type="DUPLICATE_SUPPRESSED",
                message_id=msg.message_id,
                details={"from_peer": from_peer_id, "recorded_result": existing_result},
            )
            ack_type = AckType(existing_result) if existing_result in ("STORED", "DELIVERED") else AckType.DELIVERED
            ack = build_ack(msg, ack_type, origin_peer_id=self.peer_id, details={"duplicate": True})
            return WireEnvelope(
                msg_type="ACK",
                sender_peer_id=self.peer_id,
                payload=ack.model_dump(mode="json"),
            )

        if msg.destination_id == self.peer_id:
            trace = list(msg.route_trace)
            if self.peer_id not in trace:
                trace.append(self.peer_id)
            delivered_msg = msg.model_copy(update={"route_trace": trace})

            created_dt = datetime.fromisoformat(msg.created_at)
            if created_dt.tzinfo is None:
                created_dt = created_dt.replace(tzinfo=timezone.utc)
            latency_ms = round(max(0.0, (datetime.now(timezone.utc) - created_dt).total_seconds() * 1000.0), 2)

            self.repo.save_message(delivered_msg, MessageStatus.DELIVERED)
            self.dedup.mark_processed(msg.message_id, AckType.DELIVERED.value)
            self.db.record_event(
                peer_id=self.peer_id,
                event_type="MESSAGE_DELIVERED",
                message_id=msg.message_id,
                details={"route_trace": trace, "hop_count": msg.hop_count, "latency_ms": latency_ms},
            )
            log_event(
                self.logger,
                event_type="MESSAGE_DELIVERED",
                message=f"Delivered message {msg.message_id} from {msg.sender_id}",
                details={"hop_count": msg.hop_count, "route_trace": trace, "latency_ms": latency_ms},
            )
            ack = build_ack(
                delivered_msg,
                AckType.DELIVERED,
                origin_peer_id=self.peer_id,
                hop_path=trace,
                details={"hop_count": msg.hop_count, "latency_ms": latency_ms},
            )
            return WireEnvelope(
                msg_type="ACK",
                sender_peer_id=self.peer_id,
                payload=ack.model_dump(mode="json"),
            )

        # Direct-only fallback for Phase 4 (replaced by routing/store-and-forward in Phases 5-6)
        ack = build_ack(
            msg,
            AckType.FAILED,
            origin_peer_id=self.peer_id,
            details={"error": f"Peer {self.peer_id} is not configured for forwarding yet"},
        )
        return WireEnvelope(
            msg_type="ACK",
            sender_peer_id=self.peer_id,
            payload=ack.model_dump(mode="json"),
        )

    async def handle_incoming_ack(
        self, ack: AcknowledgementMessage, from_peer_id: str
    ) -> None:
        """Process an incoming STORED/DELIVERED/FAILED acknowledgement."""
        if ack.target_peer_id == self.peer_id:
            if ack.ack_type == AckType.DELIVERED:
                self.repo.update_status(
                    ack.message_id,
                    MessageStatus.DELIVERED,
                    hop_count=ack.details.get("hop_count"),
                )
                self.db.record_event(
                    peer_id=self.peer_id,
                    event_type="ACK_DELIVERED_RECEIVED",
                    message_id=ack.message_id,
                    details={
                        "from_peer": from_peer_id,
                        "origin_peer_id": ack.origin_peer_id,
                        "hop_path": ack.hop_path,
                        "latency_ms": ack.details.get("latency_ms"),
                    },
                )
            elif ack.ack_type == AckType.STORED:
                self.repo.update_status(ack.message_id, MessageStatus.STORED)
                self.db.record_event(
                    peer_id=self.peer_id,
                    event_type="ACK_STORED_RECEIVED",
                    message_id=ack.message_id,
                    details={"relay_peer": ack.origin_peer_id, "hop_path": ack.hop_path},
                )
            elif ack.ack_type == AckType.FAILED:
                self.repo.update_status(
                    ack.message_id,
                    MessageStatus.FAILED,
                    last_error=str(ack.details.get("error_detail") or ack.details.get("error") or "Delivery failed"),
                )
                self.db.record_event(
                    peer_id=self.peer_id,
                    event_type="ACK_FAILED_RECEIVED",
                    message_id=ack.message_id,
                    details=ack.details,
                )
