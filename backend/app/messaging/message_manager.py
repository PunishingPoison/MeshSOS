"""Core message creation, validation, deduplication, multi-hop forwarding, and ACK routing."""

from __future__ import annotations

import asyncio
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
from app.routing.routing_table import RoutingTable
from app.storage.database import DatabaseManager
from app.storage.message_repository import MessageRepository


class MessageManager:
    """Handles direct messaging and multi-hop forwarding for a single peer."""

    def __init__(
        self,
        peer_id: str,
        protocol_version: str,
        max_hops: int,
        valid_peer_ids: set[str],
        db: DatabaseManager,
        registry: PeerRegistry,
        routing_table: RoutingTable,
        connection_manager: ConnectionManager,
        logger: logging.Logger,
    ) -> None:
        self.peer_id = peer_id
        self.protocol_version = protocol_version
        self.max_hops = max_hops
        self.db = db
        self.registry = registry
        self.routing_table = routing_table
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
        self._background_tasks: set[asyncio.Task[None]] = set()

    def _spawn_task(self, coro: Any) -> None:
        task = asyncio.create_task(coro)
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)

    async def shutdown(self) -> None:
        for task in list(self._background_tasks):
            task.cancel()
        if self._background_tasks:
            await asyncio.gather(*self._background_tasks, return_exceptions=True)
            self._background_tasks.clear()

    async def send_message(
        self,
        destination_id: str,
        payload: str,
        priority: MessagePriority | str = MessagePriority.NORMAL,
        ttl_seconds: float | None = None,
    ) -> dict[str, Any]:
        """Create a MeshMessage and transmit it to the shortest-path next hop."""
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

        route = self.routing_table.get_route(destination_id)
        next_hop = route.next_hop if route is not None else None
        if next_hop is None:
            # Check if destination is known and link is enabled even before discovery settles
            link = self.routing_table.graph.get_link(self.peer_id, destination_id)
            peer_rec = self.registry.get(destination_id)
            if peer_rec is not None and peer_rec.status == "ONLINE" and (link is None or link.enabled):
                next_hop = destination_id

        if next_hop is None:
            self.repo.update_status(
                msg.message_id,
                MessageStatus.FAILED,
                last_error=f"No available route to {destination_id}",
            )
            self.db.record_event(
                peer_id=self.peer_id,
                event_type="MESSAGE_FAILED",
                message_id=msg.message_id,
                details={"error": f"No available route to {destination_id}"},
            )
            return self.repo.get_message(msg.message_id) or {}

        next_peer = self.registry.get(next_hop)
        if next_peer is None:
            self.repo.update_status(
                msg.message_id, MessageStatus.FAILED, last_error=f"Unknown next hop {next_hop}"
            )
            return self.repo.get_message(msg.message_id) or {}

        wire_msg = msg.model_copy(update={"hop_count": 1, "previous_hop": self.peer_id})
        try:
            self.repo.update_status(msg.message_id, MessageStatus.SENT)
            self.db.record_event(
                peer_id=self.peer_id,
                event_type="MESSAGE_SENT",
                message_id=msg.message_id,
                details={
                    "next_hop": next_hop,
                    "planned_path": route.path if route else [self.peer_id, next_hop],
                },
            )
            response = await self.connection_manager.send(
                host=next_peer.ip_address,
                port=next_peer.tcp_port,
                msg_type="DATA",
                payload=wire_msg.model_dump(mode="json"),
                expected_peer_id=next_hop,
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
                details={"next_hop": next_hop, "error": str(exc)},
            )

        return self.repo.get_message(msg.message_id) or {}

    async def handle_incoming_data(
        self, raw_payload: dict[str, Any], from_peer_id: str
    ) -> WireEnvelope:
        """Validate, deduplicate, and accept or forward an incoming DATA message."""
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
            return self._accept_at_destination(msg)

        return await self._forward_message(msg, from_peer_id)

    def _accept_at_destination(self, msg: MeshMessage) -> WireEnvelope:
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

    async def _forward_message(self, msg: MeshMessage, from_peer_id: str) -> WireEnvelope:
        """Forward a message asynchronously toward its destination without blocking the inbound connection."""
        if msg.hop_count >= msg.max_hops:
            self.rejected_message_count += 1
            ack = build_ack(
                msg,
                AckType.FAILED,
                origin_peer_id=self.peer_id,
                details={
                    "error_code": "MAX_HOPS_EXCEEDED",
                    "error_detail": f"Cannot forward: hop_count {msg.hop_count} reached max_hops {msg.max_hops}",
                },
            )
            return WireEnvelope(
                msg_type="ACK",
                sender_peer_id=self.peer_id,
                payload=ack.model_dump(mode="json"),
            )

        trace = list(msg.route_trace)
        if self.peer_id not in trace:
            trace.append(self.peer_id)

        next_hop = self.routing_table.get_next_hop(msg.destination_id)
        if next_hop is None:
            ack = build_ack(
                msg,
                AckType.FAILED,
                origin_peer_id=self.peer_id,
                hop_path=trace,
                details={"error": f"No route from {self.peer_id} to {msg.destination_id}"},
            )
            return WireEnvelope(
                msg_type="ACK",
                sender_peer_id=self.peer_id,
                payload=ack.model_dump(mode="json"),
            )

        forwarded_msg = msg.model_copy(
            update={
                "hop_count": msg.hop_count + 1,
                "previous_hop": self.peer_id,
                "route_trace": trace,
            }
        )
        self.repo.save_message(forwarded_msg, MessageStatus.FORWARDED)
        self.dedup.mark_processed(msg.message_id, MessageStatus.FORWARDED.value)
        self.db.record_event(
            peer_id=self.peer_id,
            event_type="MESSAGE_FORWARDED",
            message_id=msg.message_id,
            details={
                "from_peer": from_peer_id,
                "next_hop": next_hop,
                "hop_count": forwarded_msg.hop_count,
                "route_trace": trace,
            },
        )
        log_event(
            self.logger,
            event_type="MESSAGE_FORWARDED",
            message=f"Forwarding message {msg.message_id} to {next_hop} (hop {forwarded_msg.hop_count})",
            details={"next_hop": next_hop, "route_trace": trace},
        )

        self._spawn_task(self._deliver_to_next_hop(forwarded_msg, next_hop))
        return WireEnvelope(
            msg_type="HOP_ACCEPTED",
            sender_peer_id=self.peer_id,
            payload={"message_id": msg.message_id, "next_hop": next_hop},
        )

    async def _deliver_to_next_hop(self, forwarded_msg: MeshMessage, next_hop: str) -> None:
        peer = self.registry.get(next_hop)
        if peer is None:
            ack = build_ack(
                forwarded_msg,
                AckType.FAILED,
                origin_peer_id=self.peer_id,
                details={"error": f"Unknown next hop {next_hop}"},
            )
            await self.route_ack_back(ack)
            return

        try:
            response = await self.connection_manager.send(
                host=peer.ip_address,
                port=peer.tcp_port,
                msg_type="DATA",
                payload=forwarded_msg.model_dump(mode="json"),
                expected_peer_id=next_hop,
                expect_response=True,
            )
            if response is not None and response.msg_type == "ACK":
                ack = AcknowledgementMessage.model_validate(response.payload)
                await self.handle_incoming_ack(ack, response.sender_peer_id)
        except TCPTransportError as exc:
            self.repo.update_status(forwarded_msg.message_id, MessageStatus.FAILED, last_error=str(exc))
            ack = build_ack(
                forwarded_msg,
                AckType.FAILED,
                origin_peer_id=self.peer_id,
                details={"error": str(exc)},
            )
            await self.route_ack_back(ack)

    async def handle_incoming_ack(
        self, ack: AcknowledgementMessage, from_peer_id: str
    ) -> None:
        """Process an incoming ACK or forward it toward ack.target_peer_id."""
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
            return

        # Relay peer: update local record and route ACK back toward original sender
        if ack.ack_type == AckType.DELIVERED:
            self.repo.update_status(
                ack.message_id,
                MessageStatus.DELIVERED,
                hop_count=ack.details.get("hop_count"),
            )
            self.dedup.mark_processed(ack.message_id, AckType.DELIVERED.value)
            self.db.record_event(
                peer_id=self.peer_id,
                event_type="RELAY_DELIVERY_CONFIRMED",
                message_id=ack.message_id,
                details={"hop_path": ack.hop_path},
            )
        await self.route_ack_back(ack)

    async def route_ack_back(self, ack: AcknowledgementMessage) -> None:
        """Route an acknowledgement back to target_peer_id via reverse_route or Dijkstra fallback."""
        next_reverse_hop: str | None = None
        if self.peer_id in ack.reverse_route:
            idx = ack.reverse_route.index(self.peer_id)
            if idx + 1 < len(ack.reverse_route):
                candidate = ack.reverse_route[idx + 1]
                link = self.routing_table.graph.get_link(self.peer_id, candidate)
                if self.registry.get(candidate) is not None and (link is None or link.enabled):
                    peer_rec = self.registry.get(candidate)
                    if peer_rec is not None and peer_rec.status == "ONLINE":
                        next_reverse_hop = candidate

        if next_reverse_hop is None:
            next_reverse_hop = self.routing_table.get_next_hop(ack.target_peer_id)

        if next_reverse_hop is None:
            log_event(
                self.logger,
                event_type="ACK_RETURN_FAILED",
                message=f"No reverse route to return {ack.ack_type.value} ACK to {ack.target_peer_id}",
                level=logging.WARNING,
                details={"message_id": ack.message_id},
            )
            return

        peer = self.registry.get(next_reverse_hop)
        if peer is None:
            return
        try:
            await self.connection_manager.send(
                host=peer.ip_address,
                port=peer.tcp_port,
                msg_type="ACK",
                payload=ack.model_dump(mode="json"),
                expected_peer_id=next_reverse_hop,
                expect_response=True,
            )
        except TCPTransportError as exc:
            log_event(
                self.logger,
                event_type="ACK_RETURN_ERROR",
                message=f"Failed sending ACK for {ack.message_id} to {next_reverse_hop}: {exc}",
                level=logging.WARNING,
            )
