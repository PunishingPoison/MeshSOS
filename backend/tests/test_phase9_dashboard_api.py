"""Phase 9 acceptance tests: FastAPI dashboard backend, peer control, WebSocket, and metrics."""

from __future__ import annotations

import json
import socket
import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.api.server import create_dashboard_app
from app.process_manager.peer_process_manager import PeerProcessManager
from app.security.certificate_manager import generate_cluster_certificates


def _free_port(udp: bool = False) -> int:
    kind = socket.SOCK_DGRAM if udp else socket.SOCK_STREAM
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _write_temp_cluster_configs(tmp_path: Path) -> dict[str, Path]:
    cert_dir = tmp_path / "certs"
    generate_cluster_certificates(cert_dir)

    endpoints = {
        pid: (_free_port(False), _free_port(True), _free_port(False))
        for pid in ("PEER_A", "PEER_B", "PEER_C")
    }
    cfg_paths: dict[str, Path] = {}
    for pid in ("PEER_A", "PEER_B", "PEER_C"):
        tcp_p, udp_p, ctl_p = endpoints[pid]
        data = {
            "peer_id": pid,
            "host": "127.0.0.1",
            "tcp_port": tcp_p,
            "udp_port": udp_p,
            "control_port": ctl_p,
            "db_path": str(tmp_path / f"{pid.lower()}.db"),
            "log_path": str(tmp_path / f"{pid.lower()}.log"),
            "protocol_version": "1.0",
            "local_mode": True,
            "heartbeat_interval_sec": 0.2,
            "peer_timeout_sec": 0.8,
            "discovery_interval_sec": 0.2,
            "max_hops": 5,
            "known_peers": [
                {
                    "peer_id": other,
                    "host": "127.0.0.1",
                    "tcp_port": endpoints[other][0],
                    "udp_port": endpoints[other][1],
                    "link_enabled": True,
                    "link_cost": 1.0,
                }
                for other in ("PEER_A", "PEER_B", "PEER_C")
                if other != pid
            ],
            "security": {
                "tls_enabled": True,
                "ca_cert_path": str(cert_dir / "ca.crt"),
                "cert_path": str(cert_dir / f"{pid.lower()}.crt"),
                "key_path": str(cert_dir / f"{pid.lower()}.key"),
                "cert_identity": pid,
            },
        }
        p = tmp_path / f"{pid.lower()}.json"
        p.write_text(json.dumps(data), encoding="utf-8")
        cfg_paths[pid] = p
    return cfg_paths


def test_dashboard_api_controls_real_peers_and_websocket(tmp_path: Path) -> None:
    cfg_paths = _write_temp_cluster_configs(tmp_path)
    pm = PeerProcessManager(peer_configs=cfg_paths, pid_dir=tmp_path / "pids")
    app = create_dashboard_app(process_manager=pm, dashboard_port=8000)

    with TestClient(app) as client:
        try:
            # 1. Health endpoint detects LAN IP and reports 0/3 peers initially
            health = client.get("/api/health")
            assert health.status_code == 200
            assert health.json()["total_peers"] == 3

            # 2. Start all three independent peer subprocesses via API
            start_resp = client.post("/api/peers/start-all")
            assert start_resp.status_code == 200

            # Wait for all peers to discover one another
            deadline = time.monotonic() + 6.0
            while time.monotonic() < deadline:
                topo = client.get("/api/network/topology").json()
                if all(n["status"] == "ONLINE" for n in topo["nodes"]) and len(topo["routes"]) >= 6:
                    break
                time.sleep(0.15)
            else:
                raise AssertionError("Peers did not finish discovery via API")

            # 3. Disable A-C logical link via API and verify route A -> B -> C
            dis = client.post(
                "/api/network/links/disable",
                json={"peer_a": "PEER_A", "peer_b": "PEER_C"},
            )
            assert dis.status_code == 200
            routes_resp = client.get("/api/network/routes").json()
            a_to_c = [
                r
                for r in routes_resp["routes"]
                if r["source_id"] == "PEER_A" and r["destination_id"] == "PEER_C"
            ]
            assert len(a_to_c) == 1
            assert a_to_c[0]["path"] == ["PEER_A", "PEER_B", "PEER_C"]

            # 4. Send message via API -> enters PEER_A's real engine and travels via PEER_B -> PEER_C
            send_resp = client.post(
                "/api/messages/send",
                json={
                    "source_id": "PEER_A",
                    "destination_id": "PEER_C",
                    "payload": "Dashboard API multi-hop TLS 1.3 test",
                    "priority": "HIGH",
                },
            )
            assert send_resp.status_code == 200
            msg_id = send_resp.json()["message_id"]

            deadline = time.monotonic() + 5.0
            delivered_msg = None
            while time.monotonic() < deadline:
                msg_resp = client.get(f"/api/messages/{msg_id}")
                if msg_resp.status_code == 200 and msg_resp.json()["status"] == "DELIVERED":
                    delivered_msg = msg_resp.json()
                    break
                time.sleep(0.1)
            assert delivered_msg is not None
            assert delivered_msg["hop_count"] == 2
            assert delivered_msg["route_trace"] == ["PEER_A", "PEER_B", "PEER_C"]

            # 4b. Verify per-peer message endpoint & /api/snapshot include peer_messages for A, B, C
            for pid in ("PEER_A", "PEER_B", "PEER_C"):
                pm_resp = client.get(f"/api/peers/{pid}/messages")
                assert pm_resp.status_code == 200
                assert any(m["message_id"] == msg_id for m in pm_resp.json()["messages"])
            snap_resp = client.get("/api/snapshot")
            assert snap_resp.status_code == 200
            assert "PEER_C" in snap_resp.json()["peer_messages"]

            # 5. Metrics & events reflect actual measurements
            metrics = client.get("/api/metrics").json()
            assert metrics["overview"]["delivered_messages"] >= 1
            assert metrics["discovery_time"]["count"] >= 6
            assert metrics["delivery_latency"]["count"] >= 1

            # 6. WebSocket /ws/events sends initial SNAPSHOT
            with client.websocket_connect("/ws/events") as ws:
                first_msg = ws.receive_json()
                assert first_msg["type"] == "SNAPSHOT"
                assert len(first_msg["data"]["peers"]) == 3

            # 7. Reject unknown peer_id cleanly (no arbitrary command execution)
            bad_peer = client.post("/api/peers/INVALID_PEER/start")
            assert bad_peer.status_code == 404
        finally:
            client.post("/api/peers/stop-all")
