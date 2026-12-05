"""Phase 11 full end-to-end integration test covering all 10 demonstration scenarios."""

from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.api.server import create_dashboard_app
from app.config.settings import PROJECT_ROOT
from app.process_manager.peer_process_manager import PeerProcessManager
from tests.test_phase9_dashboard_api import _write_temp_cluster_configs


def test_full_end_to_end_demonstration_sequence(tmp_path: Path) -> None:
    cfg_paths = _write_temp_cluster_configs(tmp_path)
    pm = PeerProcessManager(peer_configs=cfg_paths, pid_dir=tmp_path / "pids")
    app = create_dashboard_app(
        process_manager=pm,
        dashboard_port=8000,
        frontend_dist_dir=PROJECT_ROOT / "frontend" / "dist",
    )

    with TestClient(app) as client:
        try:
            # 1. Start all three peers & confirm discovery
            client.post("/api/peers/start-all")
            deadline = time.monotonic() + 6.0
            while time.monotonic() < deadline:
                topo = client.get("/api/network/topology").json()
                if all(n["status"] == "ONLINE" for n in topo["nodes"]) and len(topo["routes"]) >= 6:
                    break
                time.sleep(0.1)
            else:
                raise AssertionError("Discovery failed in integration test")

            # 2. Direct message A -> C
            direct = client.post(
                "/api/messages/send",
                json={"source_id": "PEER_A", "destination_id": "PEER_C", "payload": "E2E Direct"},
            ).json()
            assert direct["status"] == "DELIVERED"

            # 3. Disable A-C -> multi-hop A -> B -> C
            client.post("/api/network/links/disable", json={"peer_a": "PEER_A", "peer_b": "PEER_C"})
            multihop = client.post(
                "/api/messages/send",
                json={"source_id": "PEER_A", "destination_id": "PEER_C", "payload": "E2E Multi-hop"},
            ).json()
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                m = client.get(f"/api/messages/{multihop['message_id']}").json()
                if m["status"] == "DELIVERED":
                    assert m["hop_count"] == 2
                    assert m["route_trace"] == ["PEER_A", "PEER_B", "PEER_C"]
                    break
                time.sleep(0.1)
            else:
                raise AssertionError("Multi-hop message did not deliver")

            # 4. Stop C -> send A -> C -> B stores -> restart C -> DELIVERED
            client.post("/api/peers/PEER_C/stop")
            time.sleep(1.1)
            stored = client.post(
                "/api/messages/send",
                json={"source_id": "PEER_A", "destination_id": "PEER_C", "payload": "E2E Store-Forward"},
            ).json()
            assert stored["status"] == "STORED"

            client.post("/api/peers/PEER_C/start")
            deadline = time.monotonic() + 8.0
            while time.monotonic() < deadline:
                m = client.get(f"/api/messages/{stored['message_id']}").json()
                if m["status"] == "DELIVERED":
                    break
                time.sleep(0.15)
            else:
                raise AssertionError("Store-and-forward message did not deliver after C restarted")

            # 5. Enable A-C, stop B -> alternate route recovery A -> C
            client.post("/api/network/links/enable", json={"peer_a": "PEER_A", "peer_b": "PEER_C"})
            client.post("/api/peers/PEER_B/stop")
            time.sleep(1.1)
            recovered = client.post(
                "/api/messages/send",
                json={"source_id": "PEER_A", "destination_id": "PEER_C", "payload": "E2E Recovered"},
            ).json()
            assert recovered["status"] == "DELIVERED"

            # 6. Verify metrics & built frontend SPA
            metrics = client.get("/api/metrics").json()
            assert metrics["overview"]["delivered_messages"] >= 4
            assert metrics["recovery_time"]["count"] >= 1
            assert metrics["offline_delivery_time"]["count"] >= 1
            assert client.get("/").status_code == 200
        finally:
            client.post("/api/peers/stop-all")
