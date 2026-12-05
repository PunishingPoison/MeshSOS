"""Core message creation, validation, deduplication, multi-hop forwarding, and store-and-forward."""

from __future__ import annotations

import asyncio
import logging
import time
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
from app.storage.pending_queue import PendingQueueRepository


class MessageManager:
    """Handles direct messaging, multi-hop forwarding, and durable store-and-forward delivery."""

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
        retry_interval_sec: float = 0.5,
    ) -> None:
        self.peer_id = peer_id
        self.protocol_version = protocol_version
        self.max_hops = max_hops
        self.db = db
        self.registry = registry
        self.routing_table = routing_table
        self.connection_manager = connection_manager
        self.logger = logger
        self.retry_interval_sec = retry_interval_sec

        self.repo = MessageRepository(db)
        self.pending_queue = PendingQueueRepository(db)
        self.dedup = DeduplicationManager(db)
        self.validator = MessageValidator(
            expected_protocol_version=protocol_version,
            valid_peer_ids=valid_peer_ids,
        )
        self.duplicate_suppressed_count: int = 0
        self.rejected_message_count: int = 0
        self._background_tasks: set[asyncio.Task[None]] = set()
        self._retry_task: asyncio.Task[None] | None = None
        self._running = False
        self._flush_lock = asyncio.Lock()
        self._peer_reconnected_at: dict[str, float] = {}
        self._pending_acks: dict[str, AcknowledgementMessage] = {}

    def start_retry_worker(self) -> None:
        if self._running:
            return
        self._running = True
        self._retry_task = asyncio.create_task(self._retry_loop())

    def _spawn_task(self, coro: Any) -> None:
        task = asyncio.create_task(coro)
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)

    async def shutdown(self) -> None:
        self._running = False
        if self._retry_task is not None:
            self._retry_task.cancel()
            try:
                await self._retry_task
            except asyncio.CancelledError:
                pass
            self._retry_task = None

        for task in list(self._background_tasks):
            task.cancel()
        if self._background_tasks:
            await asyncio.gather(*self._background_tasks, return_exceptions=True)
            self._background_tasks.clear()

    def notify_peer_online(self, peer_id: str) -> None:
        """Record reconnection timestamp and immediately trigger pending-queue flush."""
        self._peer_reconnected_at[peer_id] = time.monotonic()
        if self._running:
            self._spawn_task(self.flush_pending_messages(ignore_schedule=True))

    def notify_route_recovered(self) -> None:
        """Immediately flush pending messages when a logical link or alternate route becomes available."""
        if self._running:
            self._spawn_task(self.flush_pending_messages(ignore_schedule=True))

    async def _retry_loop(self) -> None:
        try:
            while self._running:
                await asyncio.sleep(self.retry_interval_sec)
                try:
                    await self.flush_pending_messages(ignore_schedule=False)
                except Exception as exc:
                    log_event(
                        self.logger,
                        event_type="RETRY_LOOP_ERROR",
                        message=f"Error flushing pending messages: {exc}",
                        level=logging.ERROR,
                    )
        except asyncio.CancelledError:
            pass

    def _resolve_next_hop_for_send(self, destination_id: str) -> tuple[str | None, list[str] | None]:
        route = self.routing_table.get_route(destination_id)
        if route is not None:
            return route.next_hop, route.path

        # Fallback if peer is online and direct link is enabled
        link = self.routing_table.graph.get_link(self.peer_id, destination_id)
        peer_rec = self.registry.get(destination_id)
        if peer_rec is not None and peer_rec.status == "ONLINE" and (link is None or link.enabled):
            return destination_id, [self.peer_id, destination_id]

        # Store-and-forward fallback: if destination itself is offline/unreachable,
        # see if an online enabled neighbor can act as a relay and store the message!
        if peer_rec is None or peer_rec.status != "ONLINE":
            for neighbor in sorted(self.registry.online_peer_ids()):
                n_link = self.routing_table.graph.get_link(self.peer_id, neighbor)
                if n_link is None or n_link.enabled:
                    # Only relay if neighbor is configured as reachable toward destination
                    dest_link_from_neighbor = self.routing_table.graph.get_link(neighbor, destination_id)
                    if dest_link_from_neighbor is None or dest_link_from_neighbor.enabled:
                        return neighbor, [self.peer_id, neighbor, destination_id]

        return None, None

    async def send_message(
        self,
        destination_id: str,
        payload: str,
        priority: MessagePriority | str = MessagePriority.NORMAL,
        ttl_seconds: float | None = None,
    ) -> dict[str, Any]:
        """Create a MeshMessage and transmit or store-and-forward it."""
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

        next_hop, planned_path = self._resolve_next_hop_for_send(destination_id)
        if next_hop is None:
            # No neighbor/route available right now: retain locally in pending queue
            self._commit_pending_message(msg, next_hop=None)
            return self.repo.get_message(msg.message_id) or {}

        next_peer = self.registry.get(next_hop)
        if next_peer is None:
            self._commit_pending_message(msg, next_hop=None)
            return self.repo.get_message(msg.message_id) or {}

        wire_msg = msg.model_copy(update={"hop_count": 1, "previous_hop": self.peer_id})
        try:
            self.repo.update_status(msg.message_id, MessageStatus.SENT)
            self.db.record_event(
                peer_id=self.peer_id,
                event_type="MESSAGE_SENT",
                message_id=msg.message_id,
                details={"next_hop": next_hop, "planned_path": planned_path},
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
            # Next hop failed mid-send: queue locally for store-and-forward retry
            self._commit_pending_message(msg, next_hop=None, error=str(exc))

        return self.repo.get_message(msg.message_id) or {}

    def _commit_pending_message(
        self,
        msg: MeshMessage,
        next_hop: str | None,
        error: str | None = None,
    ) -> None:
        """Persist message as STORED and enqueue in pending_messages before returning STORED ACK."""
        self.repo.save_message(msg, MessageStatus.STORED, last_error=error)
        self.pending_queue.enqueue(
            message_id=msg.message_id,
            destination_id=msg.destination_id,
            next_hop=next_hop,
            retry_delay_sec=self.retry_interval_sec,
        )
        self.dedup.mark_processed(msg.message_id, MessageStatus.STORED.value)
        self.db.record_event(
            peer_id=self.peer_id,
            event_type="MESSAGE_STORED",
            message_id=msg.message_id,
            details={
                "destination_id": msg.destination_id,
                "route_trace": msg.route_trace,
                "reason": error or "Destination/route currently unavailable",
            },
        )
        log_event(
            self.logger,
            event_type="MESSAGE_STORED",
            message=f"Stored pending message {msg.message_id} for {msg.destination_id}",
            details={"destination_id": msg.destination_id},
        )

    async def handle_incoming_data(
        self, raw_payload: dict[str, Any], from_peer_id: str
    ) -> WireEnvelope:
        """Validate, deduplicate, and accept, forward, or store-and-forward an incoming DATA message."""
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

        return await self._relay_or_store(msg, from_peer_id)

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

    async def _relay_or_store(self, msg: MeshMessage, from_peer_id: str) -> WireEnvelope:
        """Forward message immediately if next hop is available; otherwise persist in SQLite and return STORED."""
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
            # Destination unreachable: commit to SQLite BEFORE returning STORED ACK
            stored_msg = msg.model_copy(update={"route_trace": trace})
            self._commit_pending_message(stored_msg, next_hop=None)
            ack = build_ack(
                stored_msg,
                AckType.STORED,
                origin_peer_id=self.peer_id,
                hop_path=trace,
                details={"relay_peer": self.peer_id},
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

    async def _deliver_to_next_hop(
        self, forwarded_msg: MeshMessage, next_hop: str, from_pending: bool = False
    ) -> bool:
        peer = self.registry.get(next_hop)
        if peer is None:
            return False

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
                return ack.ack_type in (AckType.DELIVERED, AckType.STORED)
            return response is not None and response.msg_type == "HOP_ACCEPTED"
        except TCPTransportError as exc:
            if not from_pending:
                # Commit to pending queue for automatic retry and inform sender it is STORED
                base_msg = forwarded_msg.model_copy(
                    update={"hop_count": max(0, forwarded_msg.hop_count - 1)}
                )
                self._commit_pending_message(base_msg, next_hop=None, error=str(exc))
                if base_msg.sender_id != self.peer_id:
                    stored_ack = build_ack(
                        base_msg,
                        AckType.STORED,
                        origin_peer_id=self.peer_id,
                        hop_path=base_msg.route_trace,
                        details={"relay_peer": self.peer_id, "reason": str(exc)},
                    )
                    await self.route_ack_back(stored_ack)
            return False

    async def flush_pending_messages(self, ignore_schedule: bool = False) -> int:
        """Attempt delivery of due pending messages when routes become available."""
        delivered_count = 0
        async with self._flush_lock:
            due_items = self.pending_queue.list_due_pending(ignore_schedule=ignore_schedule)
            for item in due_items:
                msg_id = item["message_id"]
                expires_at = item.get("expires_at")
                if expires_at is not None:
                    exp_dt = datetime.fromisoformat(expires_at)
                    if exp_dt.tzinfo is None:
                        exp_dt = exp_dt.replace(tzinfo=timezone.utc)
                    if datetime.now(timezone.utc) >= exp_dt:
                        self.pending_queue.remove(msg_id)
                        self.repo.update_status(msg_id, MessageStatus.EXPIRED, last_error="TTL expired in queue")
                        self.db.record_event(
                            peer_id=self.peer_id,
                            event_type="MESSAGE_EXPIRED",
                            message_id=msg_id,
                        )
                        continue

                dest_id = item["destination_id"]
                next_hop = self.routing_table.get_next_hop(dest_id)
                if next_hop is None:
                    self.pending_queue.bump_retry(msg_id, None, retry_delay_sec=self.retry_interval_sec)
                    continue

                # Reconstruct route_trace cleanly (survives process restarts)
                existing_row = self.repo.get_message(msg_id)
                trace = list(existing_row.get("route_trace", [])) if existing_row else []
                if item["sender_id"] not in trace:
                    trace.insert(0, item["sender_id"])
                if self.peer_id not in trace:
                    trace.append(self.peer_id)

                base_hop = int(item["hop_count"])
                new_hop = base_hop + 1
                if new_hop > int(item["max_hops"]):
                    self.pending_queue.remove(msg_id)
                    self.repo.update_status(msg_id, MessageStatus.FAILED, last_error="Max hops exceeded")
                    continue

                forward_msg = MeshMessage(
                    message_id=msg_id,
                    protocol_version=self.protocol_version,
                    sender_id=item["sender_id"],
                    destination_id=dest_id,
                    created_at=item["created_at"],
                    expires_at=expires_at,
                    priority=MessagePriority(item["priority"]),
                    payload=item["payload"],
                    hop_count=new_hop,
                    max_hops=int(item["max_hops"]),
                    previous_hop=self.peer_id,
                    checksum=item["checksum"],
                    route_trace=trace,
                )

                ok = await self._deliver_to_next_hop(forward_msg, next_hop, from_pending=True)
                if ok:
                    self.pending_queue.remove(msg_id)
                    delivered_count += 1
                    offline_ms: float | None = None
                    reconn_at = self._peer_reconnected_at.get(dest_id)
                    if reconn_at is not None:
                        offline_ms = round((time.monotonic() - reconn_at) * 1000.0, 2)
                    self.db.record_event(
                        peer_id=self.peer_id,
                        event_type="PENDING_MESSAGE_FLUSHED",
                        message_id=msg_id,
                        details={
                            "destination_id": dest_id,
                            "next_hop": next_hop,
                            "offline_delivery_time_ms": offline_ms,
                        },
                    )
                    log_event(
                        self.logger,
                        event_type="PENDING_MESSAGE_FLUSHED",
                        message=f"Flushed pending message {msg_id} toward {dest_id} via {next_hop}",
                        details={"offline_delivery_time_ms": offline_ms},
                    )
                else:
                    self.pending_queue.bump_retry(msg_id, next_hop, retry_delay_sec=self.retry_interval_sec)

            # Retry any pending reverse-routed ACKs whose target peer wasn't reachable yet
            for ack_id, pending_ack in list(self._pending_acks.items()):
                sent = await self._try_send_ack(pending_ack)
                if sent:
                    self._pending_acks.pop(ack_id, None)

        return delivered_count

    async def handle_incoming_ack(
        self, ack: AcknowledgementMessage, from_peer_id: str
    ) -> None:
        """Process an incoming ACK or forward it toward ack.target_peer_id."""
        if ack.target_peer_id == self.peer_id:
            if ack.ack_type == AckType.DELIVERED:
                self.pending_queue.remove(ack.message_id)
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
                        "offline_delivery_time_ms": ack.details.get("offline_delivery_time_ms"),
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
                self.pending_queue.remove(ack.message_id)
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
            was_pending = self.pending_queue.remove(ack.message_id)
            if was_pending and "offline_delivery_time_ms" not in ack.details:
                reconn_at = self._peer_reconnected_at.get(ack.origin_peer_id)
                if reconn_at is not None:
                    ack.details["offline_delivery_time_ms"] = round(
                        max(0.0, (time.monotonic() - reconn_at) * 1000.0), 2
                    )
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

    async def _try_send_ack(self, ack: AcknowledgementMessage) -> bool:
        """Attempt to send an ACK one hop closer to target_peer_id. Returns True if transmitted."""
        next_reverse_hop: str | None = None
        if self.peer_id in ack.reverse_route:
            idx = ack.reverse_route.index(self.peer_id)
            if idx + 1 < len(ack.reverse_route):
                candidate = ack.reverse_route[idx + 1]
                link = self.routing_table.graph.get_link(self.peer_id, candidate)
                peer_rec = self.registry.get(candidate)
                if peer_rec is not None and peer_rec.status == "ONLINE" and (link is None or link.enabled):
                    next_reverse_hop = candidate

        if next_reverse_hop is None:
            next_reverse_hop = self.routing_table.get_next_hop(ack.target_peer_id)

        if next_reverse_hop is None:
            return False

        peer = self.registry.get(next_reverse_hop)
        if peer is None:
            return False
        try:
            await self.connection_manager.send(
                host=peer.ip_address,
                port=peer.tcp_port,
                msg_type="ACK",
                payload=ack.model_dump(mode="json"),
                expected_peer_id=next_reverse_hop,
                expect_response=True,
            )
            return True
        except TCPTransportError as exc:
            log_event(
                self.logger,
                event_type="ACK_RETURN_ERROR",
                message=f"Failed sending ACK for {ack.message_id} to {next_reverse_hop}: {exc}",
                level=logging.WARNING,
            )
            return False

    async def route_ack_back(self, ack: AcknowledgementMessage) -> None:
        """Route an acknowledgement back to target_peer_id via reverse_route or Dijkstra fallback."""
        sent = await self._try_send_ack(ack)
        if not sent:
            self._pending_acks[ack.ack_id] = ack
            log_event(
                self.logger,
                event_type="ACK_QUEUED_FOR_RETURN",
                message=f"Queued {ack.ack_type.value} ACK for {ack.target_peer_id} until reverse route is ready",
                level=logging.INFO,
                details={"message_id": ack.message_id},
            )
