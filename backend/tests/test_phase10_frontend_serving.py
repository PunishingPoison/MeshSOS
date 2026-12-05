"""Phase 10 acceptance test: verify FastAPI serves the built React SPA and LAN URL metadata."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.api.server import create_dashboard_app
from app.config.settings import PROJECT_ROOT
from app.process_manager.peer_process_manager import PeerProcessManager


def test_dashboard_serves_built_react_frontend_and_lan_health(tmp_path: Path) -> None:
    dist_dir = PROJECT_ROOT / "frontend" / "dist"
    assert (dist_dir / "index.html").exists(), "frontend/dist/index.html must be built"

    pm = PeerProcessManager(pid_dir=tmp_path / "pids")
    app = create_dashboard_app(process_manager=pm, dashboard_port=8000, frontend_dist_dir=dist_dir)

    with TestClient(app) as client:
        index_resp = client.get("/")
        assert index_resp.status_code == 200
        assert "MeshSOS" in index_resp.text

        health = client.get("/api/health").json()
        assert health["status"] == "ok"
        assert "lan_ip" in health
        assert health["dashboard_url"].endswith(":8000")
