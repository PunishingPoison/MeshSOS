"""Automated Phase 11 evaluation runner that measures real overlay performance metrics."""

from __future__ import annotations

import json
import socket
import sys
import tempfile
import time
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.api.server import create_dashboard_app
from app.process_manager.peer_process_manager import PeerProcessManager
from app.security.certificate_manager import generate_cluster_certificates


def _free_port(udp: bool = False) -> int:
    kind = socket.SOCK_DGRAM if udp else socket.SOCK_STREAM
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_message_status(client: TestClient, message_id: str, target_status: str, timeout: float = 8.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        r = client.get(f"/api/messages/{message_id}")
        if r.status_code == 200 and r.json().get("status") == target_status:
            return r.json()
        time.sleep(0.08)
    raise TimeoutError(f"Message {message_id} did not reach {target_status}")


def run_benchmark() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        cert_dir = tmp_path / "certs"
        generate_cluster_certificates(cert_dir)

        endpoints = {
            pid: (_free_port(False), _free_port(True), _free_port(False))
            for pid in ("PEER_A", "PEER_B", "PEER_C")
        }
        cfg_paths: dict[str, Path] = {}
        for pid in ("PEER_A", "PEER_B", "PEER_C"):
            tcp_p, udp_p, ctl_p = endpoints[pid]
            cfg = {
                "peer_id": pid,
                "host": "127.0.0.1",
                "tcp_port": tcp_p,
                "udp_port": udp_p,
                "control_port": ctl_p,
                "db_path": str(tmp_path / f"{pid.lower()}.db"),
                "log_path": str(tmp_path / f"{pid.lower()}.log"),
                "protocol_version": "1.0",
                "local_mode": True,
                "heartbeat_interval_sec": 0.5,
                "peer_timeout_sec": 1.6,
                "discovery_interval_sec": 0.5,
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
            p.write_text(json.dumps(cfg), encoding="utf-8")
            cfg_paths[pid] = p

        pm = PeerProcessManager(peer_configs=cfg_paths, pid_dir=tmp_path / "pids")
        app = create_dashboard_app(process_manager=pm, dashboard_port=8000)

        with TestClient(app) as client:
            try:
                client.post("/api/peers/start-all")
                deadline = time.monotonic() + 8.0
                while time.monotonic() < deadline:
                    topo = client.get("/api/network/topology").json()
                    if all(n["status"] == "ONLINE" for n in topo["nodes"]) and len(topo["routes"]) >= 6:
                        break
                    time.sleep(0.1)

                # Direct trials (5 messages A -> C)
                for i in range(5):
                    r = client.post(
                        "/api/messages/send",
                        json={"source_id": "PEER_A", "destination_id": "PEER_C", "payload": f"Direct trial {i+1}"},
                    )
                    _wait_message_status(client, r.json()["message_id"], "DELIVERED")

                # Multi-hop trials (5 messages A -> B -> C)
                client.post("/api/network/links/disable", json={"peer_a": "PEER_A", "peer_b": "PEER_C"})
                for i in range(5):
                    r = client.post(
                        "/api/messages/send",
                        json={"source_id": "PEER_A", "destination_id": "PEER_C", "payload": f"Multi-hop trial {i+1}", "priority": "HIGH"},
                    )
                    _wait_message_status(client, r.json()["message_id"], "DELIVERED")

                # Store-and-forward offline trial (stop C, send 2 messages, restart C)
                client.post("/api/peers/PEER_C/stop")
                time.sleep(1.8)
                offline_ids = []
                for i in range(2):
                    r = client.post(
                        "/api/messages/send",
                        json={"source_id": "PEER_A", "destination_id": "PEER_C", "payload": f"Offline trial {i+1}"},
                    )
                    offline_ids.append(r.json()["message_id"])
                client.post("/api/peers/PEER_C/start")
                for mid in offline_ids:
                    _wait_message_status(client, mid, "DELIVERED", timeout=10.0)

                # Route recovery trial (enable A-C, stop B, verify recovery)
                client.post("/api/network/links/enable", json={"peer_a": "PEER_A", "peer_b": "PEER_C"})
                client.post("/api/peers/PEER_B/stop")
                time.sleep(2.0)
                r = client.post(
                    "/api/messages/send",
                    json={"source_id": "PEER_A", "destination_id": "PEER_C", "payload": "Post-recovery direct message"},
                )
                _wait_message_status(client, r.json()["message_id"], "DELIVERED")

                return client.get("/api/metrics").json()
            finally:
                client.post("/api/peers/stop-all")


if __name__ == "__main__":
    results = run_benchmark()
    print(json.dumps(results, indent=2))
