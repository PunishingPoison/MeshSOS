"""Periodic UDP heartbeat sender and peer timeout monitor."""

from __future__ import annotations

import asyncio
import logging

from app.discovery.peer_registry import PeerRegistry
from app.monitoring.event_logger import log_event
from app.networking.udp_discovery import UdpDiscoveryService


class HeartbeatManager:
    """Sends periodic heartbeats and detects unavailable peers after peer_timeout_sec."""

    def __init__(
        self,
        peer_id: str,
        udp_service: UdpDiscoveryService,
        registry: PeerRegistry,
        heartbeat_interval_sec: float,
        peer_timeout_sec: float,
        logger: logging.Logger,
    ) -> None:
        self.peer_id = peer_id
        self.udp_service = udp_service
        self.registry = registry
        self.heartbeat_interval_sec = heartbeat_interval_sec
        self.peer_timeout_sec = peer_timeout_sec
        self.logger = logger

        self._send_task: asyncio.Task[None] | None = None
        self._monitor_task: asyncio.Task[None] | None = None
        self._running = False
        self.heartbeats_sent: int = 0

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self.udp_service.send_packet_to_known_peers("HEARTBEAT")
        self.heartbeats_sent += 1
        self._send_task = asyncio.create_task(self._heartbeat_loop())
        self._monitor_task = asyncio.create_task(self._timeout_monitor_loop())
        log_event(
            self.logger,
            event_type="HEARTBEAT_STARTED",
            message=f"Heartbeat manager started (interval={self.heartbeat_interval_sec}s, timeout={self.peer_timeout_sec}s)",
        )

    async def stop(self) -> None:
        self._running = False
        for task in (self._send_task, self._monitor_task):
            if task is not None:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        self._send_task = None
        self._monitor_task = None

    async def _heartbeat_loop(self) -> None:
        try:
            while self._running:
                await asyncio.sleep(self.heartbeat_interval_sec)
                self.udp_service.send_packet_to_known_peers("HEARTBEAT")
                self.heartbeats_sent += 1
        except asyncio.CancelledError:
            pass

    async def _timeout_monitor_loop(self) -> None:
        check_interval = min(0.5, max(0.05, self.heartbeat_interval_sec / 2.0))
        try:
            while self._running:
                await asyncio.sleep(check_interval)
                self.registry.check_timeouts(self.peer_timeout_sec)
        except asyncio.CancelledError:
            pass
