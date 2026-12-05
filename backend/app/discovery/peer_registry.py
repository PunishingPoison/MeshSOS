"""Peer registry maintaining live status, discovery timing, and SQLite persistence."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Callable

from app.config.peer_config import KnownPeerConfig
from app.monitoring.event_logger import log_event
from app.storage.database import DatabaseManager, utc_now_iso

StatusChangeCallback = Callable[[str, str], None]


@dataclass
class PeerRecord:
    """In-memory state of a peer known to the local node."""

    peer_id: str
    ip_address: str
    tcp_port: int
    udp_port: int
    protocol_version: str = "1.0"
    certificate_identity: str | None = None
    certificate_fingerprint: str | None = None
    status: str = "UNKNOWN"
    last_seen_iso: str | None = None
    last_seen_monotonic: float | None = None
    discovered_at_monotonic: float | None = None
    discovery_time_ms: float | None = None
    heartbeat_count: int = 0
    offline_since_monotonic: float | None = None


class PeerRegistry:
    """Thread-safe/async-friendly registry of discovered and configured peers."""

    def __init__(
        self,
        local_peer_id: str,
        known_peers: list[KnownPeerConfig],
        db: DatabaseManager,
        logger: logging.Logger,
        start_monotonic: float | None = None,
    ) -> None:
        self.local_peer_id = local_peer_id
        self.db = db
        self.logger = logger
        self.start_monotonic = start_monotonic if start_monotonic is not None else time.monotonic()
        self._peers: dict[str, PeerRecord] = {}
        self._callbacks: list[StatusChangeCallback] = []

        for kp in known_peers:
            self._peers[kp.peer_id] = PeerRecord(
                peer_id=kp.peer_id,
                ip_address=kp.host,
                tcp_port=kp.tcp_port,
                udp_port=kp.udp_port,
                certificate_identity=kp.peer_id,
                status="UNKNOWN",
            )

    def register_status_callback(self, callback: StatusChangeCallback) -> None:
        """Register callback(peer_id, new_status) invoked on ONLINE/OFFLINE transitions."""
        self._callbacks.append(callback)

    def _emit_status_change(self, peer_id: str, new_status: str) -> None:
        for cb in list(self._callbacks):
            try:
                cb(peer_id, new_status)
            except Exception as exc:
                log_event(
                    self.logger,
                    event_type="STATUS_CALLBACK_ERROR",
                    message=f"Error in peer status callback for {peer_id}: {exc}",
                    level=logging.ERROR,
                )

    def initialize_in_db(self) -> None:
        """Persist initial configured peers (if not already present) in SQLite."""
        for rec in self._peers.values():
            existing = self.db.get_peer(rec.peer_id)
            if existing is None:
                self.db.upsert_peer(
                    peer_id=rec.peer_id,
                    ip_address=rec.ip_address,
                    tcp_port=rec.tcp_port,
                    udp_port=rec.udp_port,
                    status=rec.status,
                    certificate_identity=rec.certificate_identity,
                    last_seen=None,
                )

    def record_announcement(
        self,
        peer_id: str,
        ip_address: str,
        tcp_port: int,
        udp_port: int,
        protocol_version: str,
        certificate_identity: str | None = None,
        certificate_fingerprint: str | None = None,
        packet_type: str = "DISCOVERY",
    ) -> PeerRecord | None:
        """Update peer state from an incoming UDP discovery or heartbeat packet."""
        if peer_id == self.local_peer_id:
            return None

        now_mono = time.monotonic()
        now_iso = utc_now_iso()
        existing = self._peers.get(peer_id)

        first_discovery = False
        reconnected = False

        if existing is None:
            first_discovery = True
            discovery_ms = round((now_mono - self.start_monotonic) * 1000.0, 2)
            rec = PeerRecord(
                peer_id=peer_id,
                ip_address=ip_address,
                tcp_port=tcp_port,
                udp_port=udp_port,
                protocol_version=protocol_version,
                certificate_identity=certificate_identity or peer_id,
                certificate_fingerprint=certificate_fingerprint,
                status="ONLINE",
                last_seen_iso=now_iso,
                last_seen_monotonic=now_mono,
                discovered_at_monotonic=now_mono,
                discovery_time_ms=discovery_ms,
                heartbeat_count=1 if packet_type == "HEARTBEAT" else 0,
            )
            self._peers[peer_id] = rec
        else:
            prev_status = existing.status
            if existing.discovered_at_monotonic is None:
                first_discovery = True
                existing.discovered_at_monotonic = now_mono
                existing.discovery_time_ms = round((now_mono - self.start_monotonic) * 1000.0, 2)
            elif prev_status == "OFFLINE":
                reconnected = True

            existing.ip_address = ip_address
            existing.tcp_port = tcp_port
            existing.udp_port = udp_port
            existing.protocol_version = protocol_version
            if certificate_identity:
                existing.certificate_identity = certificate_identity
            if certificate_fingerprint:
                existing.certificate_fingerprint = certificate_fingerprint
            existing.last_seen_iso = now_iso
            existing.last_seen_monotonic = now_mono
            existing.status = "ONLINE"
            existing.offline_since_monotonic = None
            if packet_type == "HEARTBEAT":
                existing.heartbeat_count += 1
            rec = existing

        self.db.upsert_peer(
            peer_id=rec.peer_id,
            ip_address=rec.ip_address,
            tcp_port=rec.tcp_port,
            udp_port=rec.udp_port,
            status=rec.status,
            certificate_identity=rec.certificate_identity,
            last_seen=rec.last_seen_iso,
        )

        if first_discovery:
            self.db.record_event(
                peer_id=self.local_peer_id,
                event_type="PEER_DISCOVERED",
                details={
                    "discovered_peer": peer_id,
                    "ip_address": ip_address,
                    "tcp_port": tcp_port,
                    "udp_port": udp_port,
                    "discovery_time_ms": rec.discovery_time_ms,
                },
            )
            log_event(
                self.logger,
                event_type="PEER_DISCOVERED",
                message=f"Discovered peer {peer_id} at {ip_address}:{tcp_port}",
                details={"discovered_peer": peer_id, "discovery_time_ms": rec.discovery_time_ms},
            )
            self._emit_status_change(peer_id, "ONLINE")
        elif reconnected:
            self.db.record_event(
                peer_id=self.local_peer_id,
                event_type="PEER_ONLINE",
                details={"peer_id": peer_id, "packet_type": packet_type},
            )
            log_event(
                self.logger,
                event_type="PEER_ONLINE",
                message=f"Peer {peer_id} is back ONLINE",
                details={"peer_id": peer_id},
            )
            self._emit_status_change(peer_id, "ONLINE")

        return rec

    def check_timeouts(self, peer_timeout_sec: float) -> list[str]:
        """Mark peers OFFLINE if they exceeded peer_timeout_sec without a packet."""
        now_mono = time.monotonic()
        newly_offline: list[str] = []

        for peer_id, rec in self._peers.items():
            if rec.status != "ONLINE" or rec.last_seen_monotonic is None:
                continue
            elapsed = now_mono - rec.last_seen_monotonic
            if elapsed > peer_timeout_sec:
                rec.status = "OFFLINE"
                rec.offline_since_monotonic = now_mono
                newly_offline.append(peer_id)

                self.db.upsert_peer(
                    peer_id=rec.peer_id,
                    ip_address=rec.ip_address,
                    tcp_port=rec.tcp_port,
                    udp_port=rec.udp_port,
                    status="OFFLINE",
                    certificate_identity=rec.certificate_identity,
                    last_seen=rec.last_seen_iso,
                )
                self.db.record_event(
                    peer_id=self.local_peer_id,
                    event_type="PEER_OFFLINE",
                    details={
                        "peer_id": peer_id,
                        "elapsed_sec": round(elapsed, 3),
                        "timeout_sec": peer_timeout_sec,
                    },
                )
                log_event(
                    self.logger,
                    event_type="PEER_OFFLINE",
                    message=f"Peer {peer_id} marked OFFLINE after {elapsed:.2f}s timeout",
                    level=logging.WARNING,
                    details={"peer_id": peer_id, "elapsed_sec": round(elapsed, 3)},
                )
                self._emit_status_change(peer_id, "OFFLINE")

        return newly_offline

    def get(self, peer_id: str) -> PeerRecord | None:
        return self._peers.get(peer_id)

    def list_peers(self) -> list[PeerRecord]:
        return list(self._peers.values())

    def online_peer_ids(self) -> set[str]:
        return {pid for pid, rec in self._peers.items() if rec.status == "ONLINE"}
