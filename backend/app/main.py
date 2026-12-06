"""Independent MeshSOS peer runtime lifecycle (Phase 1 foundation)."""

from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path

from app.config.peer_config import PeerConfig
from app.config.settings import PIDS_DIR
from app.discovery.heartbeat import HeartbeatManager
from app.discovery.peer_registry import PeerRegistry
from app.messaging.message_manager import MessageManager
from app.messaging.message_model import AcknowledgementMessage
from app.monitoring.event_logger import configure_peer_logger, log_event
from app.networking.connection_manager import ConnectionManager
from app.networking.message_framing import WireEnvelope
from app.networking.peer_control_server import PeerControlServer
from app.networking.tcp_server import PeerConnectionContext
from app.networking.udp_discovery import UdpDiscoveryService
from app.routing.network_graph import NetworkGraph
from app.routing.routing_table import RoutingTable
from app.security.certificate_manager import get_certificate_sha256_fingerprint
from app.security.tls_context import create_client_ssl_context, create_server_ssl_context
from app.storage.database import DatabaseManager


class PeerNode:
    """Represents a single independent MeshSOS peer process."""

    def __init__(self, config: PeerConfig, pid_dir: Path | None = None) -> None:
        self.config = config
        self.pid_dir = pid_dir or PIDS_DIR
        self.pid_file = self.pid_dir / f"{config.peer_id.lower()}.pid"
        self.logger: logging.Logger = configure_peer_logger(
            peer_id=config.peer_id,
            log_path=config.resolved_log_path(),
        )
        self.db = DatabaseManager(config.resolved_db_path())
        self.security_failure_count: int = 0

        server_ssl = None
        client_ssl = None
        cert_fingerprint: str | None = None
        if config.security.tls_enabled:
            ca_path = config.security.resolved_ca_cert_path()
            cert_path = config.security.resolved_cert_path()
            key_path = config.security.resolved_key_path()
            server_ssl = create_server_ssl_context(ca_path, cert_path, key_path)
            client_ssl = create_client_ssl_context(ca_path, cert_path, key_path)
            cert_fingerprint = get_certificate_sha256_fingerprint(cert_path)

        self.registry = PeerRegistry(
            local_peer_id=config.peer_id,
            known_peers=config.known_peers,
            db=self.db,
            logger=self.logger,
        )
        self.network_graph = NetworkGraph(
            local_peer_id=config.peer_id,
            known_peers=config.known_peers,
        )
        self.routing_table = RoutingTable(
            local_peer_id=config.peer_id,
            graph=self.network_graph,
            db=self.db,
            logger=self.logger,
        )
        self.registry.register_status_callback(self._on_peer_status_changed)

        self.udp_discovery = UdpDiscoveryService(
            peer_id=config.peer_id,
            host=config.host,
            tcp_port=config.tcp_port,
            udp_port=config.udp_port,
            protocol_version=config.protocol_version,
            certificate_identity=config.security.cert_identity,
            certificate_fingerprint=cert_fingerprint,
            registry=self.registry,
            logger=self.logger,
            discovery_interval_sec=config.discovery_interval_sec,
        )
        self.heartbeat_manager = HeartbeatManager(
            peer_id=config.peer_id,
            udp_service=self.udp_discovery,
            registry=self.registry,
            heartbeat_interval_sec=config.heartbeat_interval_sec,
            peer_timeout_sec=config.peer_timeout_sec,
            logger=self.logger,
        )
        self.connection_manager = ConnectionManager(
            peer_id=config.peer_id,
            host=config.host,
            tcp_port=config.tcp_port,
            frame_handler=self._handle_tcp_frame,
            logger=self.logger,
            server_ssl_context=server_ssl,
            client_ssl_context=client_ssl,
            require_tls=config.security.tls_enabled,
            on_security_failure=self._record_security_failure,
        )
        valid_peer_ids = {config.peer_id} | {kp.peer_id for kp in config.known_peers}
        self.message_manager = MessageManager(
            peer_id=config.peer_id,
            protocol_version=config.protocol_version,
            max_hops=config.max_hops,
            valid_peer_ids=valid_peer_ids,
            db=self.db,
            registry=self.registry,
            routing_table=self.routing_table,
            connection_manager=self.connection_manager,
            logger=self.logger,
        )
        self._shutdown_event: asyncio.Event | None = None
        self._started = False
        self._started_at_iso: str | None = None
        self._cert_fingerprint: str | None = cert_fingerprint
        self.control_server = PeerControlServer(
            node=self,
            port=config.effective_control_port,
        )

    def get_status_snapshot(self) -> dict:
        """Return live state snapshot for the dashboard control plane."""
        return {
            "peer_id": self.config.peer_id,
            "host": self.config.host,
            "tcp_port": self.connection_manager.server.port,
            "udp_port": self.udp_discovery.udp_port,
            "control_port": self.control_server.port,
            "status": "ONLINE" if self._started else "OFFLINE",
            "protocol_version": self.config.protocol_version,
            "tls_enabled": self.config.security.tls_enabled,
            "certificate_identity": self.config.security.cert_identity,
            "certificate_fingerprint": self._cert_fingerprint,
            "started_at": self._started_at_iso,
            "heartbeats_sent": self.heartbeat_manager.heartbeats_sent,
            "pending_count": self.message_manager.pending_queue.count(),
            "duplicate_suppressed_count": self.message_manager.duplicate_suppressed_count,
            "rejected_message_count": self.message_manager.rejected_message_count,
            "security_failure_count": self.security_failure_count,
            "known_peers": [
                {
                    "peer_id": p.peer_id,
                    "ip_address": p.ip_address,
                    "tcp_port": p.tcp_port,
                    "udp_port": p.udp_port,
                    "status": p.status,
                    "last_seen": p.last_seen_iso,
                    "certificate_identity": p.certificate_identity,
                    "certificate_fingerprint": p.certificate_fingerprint,
                    "discovery_time_ms": p.discovery_time_ms,
                    "heartbeat_count": p.heartbeat_count,
                }
                for p in self.registry.list_peers()
            ],
            "links": self.network_graph.list_links(),
            "routes": self.routing_table.list_routes(),
            "route_history": self.routing_table.route_history[-25:],
            "recovery_events": self.routing_table.recovery_events[-25:],
        }

    def _record_security_failure(self, event_type: str, reason: str) -> None:
        self.security_failure_count += 1
        self.db.record_event(
            peer_id=self.config.peer_id,
            event_type="SECURITY_FAILURE",
            details={"security_event": event_type, "reason": reason},
        )

    def _on_peer_status_changed(self, peer_id: str, new_status: str) -> None:
        is_online = new_status == "ONLINE"
        if self.network_graph.set_node_status(peer_id, is_online):
            self.routing_table.recalculate(reason=f"PEER_{new_status}:{peer_id}")
        if is_online:
            self.message_manager.notify_peer_online(peer_id)

    def set_logical_link(
        self, peer_a: str, peer_b: str, enabled: bool, cost: float | None = None
    ) -> bool:
        """Enable or disable a logical link on this peer and recalculate routes."""
        changed = self.network_graph.set_link(peer_a, peer_b, enabled=enabled, cost=cost)
        if changed:
            action = "LINK_ENABLED" if enabled else "LINK_DISABLED"
            self.db.record_event(
                peer_id=self.config.peer_id,
                event_type=action,
                details={"peer_a": peer_a, "peer_b": peer_b, "enabled": enabled, "cost": cost},
            )
            self.routing_table.recalculate(reason=f"{action}:{peer_a}-{peer_b}")
            if enabled and self._started:
                self.message_manager.notify_route_recovered()
        return changed

    async def _handle_tcp_frame(
        self, envelope: WireEnvelope, ctx: PeerConnectionContext
    ) -> WireEnvelope | None:
        """Dispatch incoming framed TCP envelopes to the messaging/control layers."""
        if envelope.msg_type == "PING":
            return WireEnvelope(
                msg_type="PONG",
                sender_peer_id=self.config.peer_id,
                payload={"echo": envelope.payload, "remote_addr": ctx.remote_addr},
            )
        if envelope.msg_type == "DATA":
            return await self.message_manager.handle_incoming_data(
                envelope.payload,
                from_peer_id=envelope.sender_peer_id,
            )
        if envelope.msg_type == "ACK":
            ack = AcknowledgementMessage.model_validate(envelope.payload)
            await self.message_manager.handle_incoming_ack(ack, envelope.sender_peer_id)
            return WireEnvelope(
                msg_type="ACK_RECEIPT",
                sender_peer_id=self.config.peer_id,
                payload={"ack_id": ack.ack_id},
            )
        if envelope.msg_type == "LINK_CONTROL":
            self.set_logical_link(
                peer_a=envelope.payload["peer_a"],
                peer_b=envelope.payload["peer_b"],
                enabled=bool(envelope.payload["enabled"]),
                cost=envelope.payload.get("cost"),
            )
            return WireEnvelope(
                msg_type="LINK_CONTROL_OK",
                sender_peer_id=self.config.peer_id,
                payload={"links": self.network_graph.list_links()},
            )
        return WireEnvelope(
            msg_type="ACK",
            sender_peer_id=self.config.peer_id,
            payload={"received_type": envelope.msg_type},
        )

    def _write_pid_file(self) -> None:
        self.pid_dir.mkdir(parents=True, exist_ok=True)
        self.pid_file.write_text(str(os.getpid()), encoding="utf-8")

    def _remove_pid_file(self) -> None:
        if self.pid_file.exists():
            try:
                if self.pid_file.read_text(encoding="utf-8").strip() == str(os.getpid()):
                    self.pid_file.unlink()
            except OSError:
                pass

    async def start(self) -> None:
        """Initialize peer database, register local identity, and enter active state."""
        if self._started:
            return

        self._shutdown_event = asyncio.Event()
        self.db.connect()
        try:
            await self.connection_manager.start()
            self.udp_discovery.tcp_port = self.connection_manager.server.port
            await self.udp_discovery.start()
            await self.heartbeat_manager.start()
            self.message_manager.start_retry_worker()
            await self.control_server.start()
        except Exception:
            await self.message_manager.shutdown()
            await self.heartbeat_manager.stop()
            await self.udp_discovery.stop()
            await self.connection_manager.stop()
            await self.control_server.stop()
            self.db.close()
            raise
        from app.storage.database import utc_now_iso
        self._started_at_iso = utc_now_iso()
        self.db.upsert_peer(
            peer_id=self.config.peer_id,
            ip_address=self.config.host,
            tcp_port=self.config.tcp_port,
            udp_port=self.config.udp_port,
            status="ONLINE",
            certificate_identity=self.config.security.cert_identity,
        )
        self.db.record_event(
            peer_id=self.config.peer_id,
            event_type="PEER_STARTED",
            details={
                "pid": os.getpid(),
                "host": self.config.host,
                "tcp_port": self.config.tcp_port,
                "udp_port": self.config.udp_port,
                "db_path": str(self.config.resolved_db_path()),
            },
        )
        self._write_pid_file()
        self._started = True

        log_event(
            self.logger,
            event_type="PEER_STARTED",
            message=f"Peer {self.config.peer_id} started successfully",
            details={
                "host": self.config.host,
                "tcp_port": self.config.tcp_port,
                "udp_port": self.config.udp_port,
                "db_path": str(self.config.resolved_db_path()),
                "protocol_version": self.config.protocol_version,
            },
        )

    async def run_until_stopped(self) -> None:
        """Run the peer process until shutdown is requested."""
        await self.start()
        assert self._shutdown_event is not None
        try:
            await self._shutdown_event.wait()
        finally:
            await self.stop()

    def request_shutdown(self) -> None:
        """Signal the peer event loop to shut down cleanly."""
        if self._shutdown_event is not None:
            self._shutdown_event.set()

    async def stop(self) -> None:
        """Persist offline status, close resources, and remove PID file."""
        if not self._started:
            return

        self._started = False
        try:
            await self.control_server.stop()
            await self.message_manager.shutdown()
            await self.heartbeat_manager.stop()
            await self.udp_discovery.stop()
            await self.connection_manager.stop()
            self.db.upsert_peer(
                peer_id=self.config.peer_id,
                ip_address=self.config.host,
                tcp_port=self.config.tcp_port,
                udp_port=self.config.udp_port,
                status="OFFLINE",
                certificate_identity=self.config.security.cert_identity,
            )
            self.db.record_event(
                peer_id=self.config.peer_id,
                event_type="PEER_STOPPED",
                details={"pid": os.getpid()},
            )
            log_event(
                self.logger,
                event_type="PEER_STOPPED",
                message=f"Peer {self.config.peer_id} stopped cleanly",
            )
        finally:
            self._remove_pid_file()
            self.db.close()
