"""Phase 3 acceptance tests: UDP peer discovery, heartbeat monitoring, and offline/recovery transitions."""

from __future__ import annotations

import asyncio
import socket
import time
from pathlib import Path

from app.config.peer_config import KnownPeerConfig, PeerConfig, SecurityConfig
from app.main import PeerNode


def _free_ports() -> tuple[int, int]:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as tcp_s:
        tcp_s.bind(("127.0.0.1", 0))
        tcp_port = int(tcp_s.getsockname()[1])
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp_s:
        udp_s.bind(("127.0.0.1", 0))
        udp_port = int(udp_s.getsockname()[1])
    return tcp_port, udp_port


def _build_three_peer_configs(
    tmp_path: Path,
    heartbeat_interval_sec: float = 0.2,
    peer_timeout_sec: float = 0.7,
    discovery_interval_sec: float = 0.2,
) -> dict[str, PeerConfig]:
    endpoints = {}
    for pid in ("PEER_A", "PEER_B", "PEER_C"):
        tcp_p, udp_p = _free_ports()
        endpoints[pid] = (tcp_p, udp_p)

    configs: dict[str, PeerConfig] = {}
    for pid in ("PEER_A", "PEER_B", "PEER_C"):
        tcp_p, udp_p = endpoints[pid]
        known = [
            KnownPeerConfig(
                peer_id=other,
                host="127.0.0.1",
                tcp_port=endpoints[other][0],
                udp_port=endpoints[other][1],
            )
            for other in ("PEER_A", "PEER_B", "PEER_C")
            if other != pid
        ]
        configs[pid] = PeerConfig(
            peer_id=pid,
            host="127.0.0.1",
            tcp_port=tcp_p,
            udp_port=udp_p,
            db_path=str(tmp_path / f"{pid.lower()}.db"),
            log_path=str(tmp_path / f"{pid.lower()}.log"),
            heartbeat_interval_sec=heartbeat_interval_sec,
            peer_timeout_sec=peer_timeout_sec,
            discovery_interval_sec=discovery_interval_sec,
            known_peers=known,
            security=SecurityConfig(
                tls_enabled=False,
                cert_path="backend/certificates/peer_a.crt",
                key_path="backend/certificates/peer_a.key",
                cert_identity=pid,
            ),
        )
    return configs


async def _wait_until(predicate, timeout_sec: float = 4.0) -> None:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        if predicate():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("Timed out waiting for condition")


def test_udp_discovery_and_heartbeat_lifecycle(tmp_path: Path) -> None:
    async def scenario() -> None:
        configs = _build_three_peer_configs(tmp_path)
        node_a = PeerNode(configs["PEER_A"], pid_dir=tmp_path)
        node_b = PeerNode(configs["PEER_B"], pid_dir=tmp_path)
        node_c = PeerNode(configs["PEER_C"], pid_dir=tmp_path)

        await node_a.start()
        await node_b.start()
        await node_c.start()
        try:
            # 1. All 3 peers discover one another
            await _wait_until(
                lambda: node_a.registry.online_peer_ids() == {"PEER_B", "PEER_C"}
                and node_b.registry.online_peer_ids() == {"PEER_A", "PEER_C"}
                and node_c.registry.online_peer_ids() == {"PEER_A", "PEER_B"}
            )

            # Confirm SQLite peers table reflects discovery on Peer A
            b_row = node_a.db.get_peer("PEER_B")
            assert b_row is not None and b_row["status"] == "ONLINE"
            assert node_a.registry.get("PEER_B").discovery_time_ms is not None

            # 2. Stop Peer B; ensure it is NOT immediately offline after 1 missed heartbeat (0.25s < 0.7s)
            await node_b.stop()
            await asyncio.sleep(0.25)
            assert node_a.registry.get("PEER_B").status == "ONLINE"

            # After peer_timeout_sec (0.7s), Peer A and Peer C mark Peer B OFFLINE
            await _wait_until(
                lambda: node_a.registry.get("PEER_B").status == "OFFLINE"
                and node_c.registry.get("PEER_B").status == "OFFLINE"
            )
            events_a = [e["event_type"] for e in node_a.db.list_events(limit=50)]
            assert "PEER_DISCOVERED" in events_a
            assert "PEER_OFFLINE" in events_a

            # 3. Restart Peer B; Peer A and Peer C rediscover it as ONLINE
            node_b = PeerNode(configs["PEER_B"], pid_dir=tmp_path)
            await node_b.start()
            await _wait_until(
                lambda: node_a.registry.get("PEER_B").status == "ONLINE"
                and node_c.registry.get("PEER_B").status == "ONLINE"
            )
            events_a_after = [e["event_type"] for e in node_a.db.list_events(limit=50)]
            assert "PEER_ONLINE" in events_a_after
        finally:
            await node_a.stop()
            await node_b.stop()
            await node_c.stop()

    asyncio.run(scenario())
