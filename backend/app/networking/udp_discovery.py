"""UDP peer discovery and heartbeat packet transport."""

from __future__ import annotations

import asyncio
import ctypes
import json
import logging
import socket
import sys
from typing import Any, Callable

from pydantic import BaseModel, Field

from app.discovery.peer_registry import PeerRegistry
from app.monitoring.event_logger import log_event
from app.storage.database import utc_now_iso


class UdpDiscoveryPacket(BaseModel):
    """Schema for UDP discovery and heartbeat datagrams."""

    packet_type: str = Field(..., pattern="^(DISCOVERY|HEARTBEAT)$")
    peer_id: str = Field(..., min_length=1, max_length=64)
    ip_address: str = Field(..., min_length=1)
    tcp_port: int = Field(..., ge=1024, le=65535)
    udp_port: int = Field(..., ge=1024, le=65535)
    protocol_version: str = Field(..., min_length=1)
    timestamp: str
    certificate_identity: str | None = None
    certificate_fingerprint: str | None = None


class _UdpDatagramProtocol(asyncio.DatagramProtocol):
    def __init__(self, on_datagram: Callable[[bytes, tuple[str, int]], None]) -> None:
        self._on_datagram = on_datagram

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        self._on_datagram(data, addr)

    def error_received(self, exc: Exception) -> None:
        # Windows raises ConnectionResetError (WSAECONNRESET) on UDP socket when target port is closed;
        # ignore safely so the peer's UDP listener stays healthy.
        _ = exc


class UdpDiscoveryService:
    """Manages UDP socket listening and sending for discovery and heartbeat packets."""

    def __init__(
        self,
        peer_id: str,
        host: str,
        tcp_port: int,
        udp_port: int,
        protocol_version: str,
        certificate_identity: str | None,
        certificate_fingerprint: str | None,
        registry: PeerRegistry,
        logger: logging.Logger,
        discovery_interval_sec: float = 2.0,
        broadcast_enabled: bool = False,
        broadcast_port: int = 51000,
    ) -> None:
        self.peer_id = peer_id
        self.host = host
        self.tcp_port = tcp_port
        self.udp_port = udp_port
        self.protocol_version = protocol_version
        self.certificate_identity = certificate_identity
        self.certificate_fingerprint = certificate_fingerprint
        self.registry = registry
        self.logger = logger
        self.discovery_interval_sec = discovery_interval_sec
        self.broadcast_enabled = broadcast_enabled
        self.broadcast_port = broadcast_port

        self._transport: asyncio.DatagramTransport | None = None
        self._task: asyncio.Task[None] | None = None
        self._running = False
        self.recent_packets: list[dict[str, Any]] = []

    async def start(self) -> None:
        if self._running:
            return

        loop = asyncio.get_running_loop()
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        if sys.platform == "win32":
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            # Prevent Windows WSAECONNRESET (ICMP Port Unreachable) from breaking the asyncio UDP reader
            _sio_udp_connreset = -1744830452  # 0x9800000C
            _bytes_ret = ctypes.c_ulong(0)
            _opt = ctypes.c_int(0)
            try:
                ctypes.windll.ws2_32.WSAIoctl(
                    sock.fileno(),
                    _sio_udp_connreset,
                    ctypes.byref(_opt),
                    ctypes.sizeof(_opt),
                    None,
                    0,
                    ctypes.byref(_bytes_ret),
                    None,
                    None,
                )
            except OSError:
                pass
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if self.broadcast_enabled:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.bind((self.host, self.udp_port))
        self.udp_port = sock.getsockname()[1]

        transport, _ = await loop.create_datagram_endpoint(
            lambda: _UdpDatagramProtocol(self._handle_datagram),
            sock=sock,
        )
        self._transport = transport
        self._running = True
        self.registry.initialize_in_db()

        # Send immediate discovery announcement on startup
        self.send_packet_to_known_peers("DISCOVERY")
        self._task = asyncio.create_task(self._discovery_loop())

        log_event(
            self.logger,
            event_type="UDP_DISCOVERY_STARTED",
            message=f"UDP discovery listening on {self.host}:{self.udp_port}",
            details={"host": self.host, "udp_port": self.udp_port},
        )

    async def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

        if self._transport is not None:
            self._transport.close()
            self._transport = None

        log_event(
            self.logger,
            event_type="UDP_DISCOVERY_STOPPED",
            message=f"UDP discovery on {self.host}:{self.udp_port} stopped",
        )

    def _build_packet(self, packet_type: str) -> bytes:
        packet = UdpDiscoveryPacket(
            packet_type=packet_type,
            peer_id=self.peer_id,
            ip_address=self.host,
            tcp_port=self.tcp_port,
            udp_port=self.udp_port,
            protocol_version=self.protocol_version,
            timestamp=utc_now_iso(),
            certificate_identity=self.certificate_identity,
            certificate_fingerprint=self.certificate_fingerprint,
        )
        return packet.model_dump_json().encode("utf-8")

    def send_packet_to_known_peers(self, packet_type: str) -> int:
        if self._transport is None:
            return 0

        payload = self._build_packet(packet_type)
        sent = 0
        for peer in self.registry.list_peers():
            try:
                self._transport.sendto(payload, (peer.ip_address, peer.udp_port))
                sent += 1
            except OSError:
                pass

        if self.broadcast_enabled and packet_type == "DISCOVERY":
            try:
                self._transport.sendto(payload, ("255.255.255.255", self.broadcast_port))
            except OSError:
                pass

        return sent

    async def _discovery_loop(self) -> None:
        try:
            while self._running:
                await asyncio.sleep(self.discovery_interval_sec)
                self.send_packet_to_known_peers("DISCOVERY")
        except asyncio.CancelledError:
            pass

    def _handle_datagram(self, data: bytes, addr: tuple[str, int]) -> None:
        try:
            raw = json.loads(data.decode("utf-8"))
            packet = UdpDiscoveryPacket.model_validate(raw)
        except Exception as exc:
            log_event(
                self.logger,
                event_type="UDP_INVALID_PACKET",
                message=f"Ignored malformed UDP packet from {addr}: {exc}",
                level=logging.WARNING,
            )
            return

        if packet.peer_id == self.peer_id:
            return

        if packet.protocol_version != self.protocol_version:
            log_event(
                self.logger,
                event_type="UDP_PROTOCOL_MISMATCH",
                message=f"Ignored UDP packet with unknown protocol {packet.protocol_version} from {packet.peer_id}",
                level=logging.WARNING,
            )
            return

        self.recent_packets.append(
            {
                "packet_type": packet.packet_type,
                "from_peer": packet.peer_id,
                "timestamp": packet.timestamp,
                "addr": f"{addr[0]}:{addr[1]}",
            }
        )
        if len(self.recent_packets) > 100:
            self.recent_packets = self.recent_packets[-100:]

        self.registry.record_announcement(
            peer_id=packet.peer_id,
            ip_address=packet.ip_address,
            tcp_port=packet.tcp_port,
            udp_port=packet.udp_port,
            protocol_version=packet.protocol_version,
            certificate_identity=packet.certificate_identity,
            certificate_fingerprint=packet.certificate_fingerprint,
            packet_type=packet.packet_type,
        )
