"""Manages independent peer OS processes and communicates via loopback control APIs."""

from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import sys
from pathlib import Path
from typing import Any

import httpx

from app.config.peer_config import PeerConfig, load_peer_config
from app.config.settings import CONFIGS_DIR, PIDS_DIR, PROJECT_ROOT

ALLOWED_PEER_CONFIGS: dict[str, Path] = {
    "PEER_A": CONFIGS_DIR / "peer_a.json",
    "PEER_B": CONFIGS_DIR / "peer_b.json",
    "PEER_C": CONFIGS_DIR / "peer_c.json",
}


class PeerProcessManager:
    """Starts, stops, restarts, and queries the three independent MeshSOS peer processes."""

    def __init__(
        self,
        peer_configs: dict[str, Path] | None = None,
        pid_dir: Path | None = None,
    ) -> None:
        self.peer_config_paths: dict[str, Path] = peer_configs or dict(ALLOWED_PEER_CONFIGS)
        self.pid_dir = pid_dir or PIDS_DIR
        self._managed_procs: dict[str, subprocess.Popen[str]] = {}
        self._configs: dict[str, PeerConfig] = {
            pid: load_peer_config(path) for pid, path in self.peer_config_paths.items()
        }
        self._http_client: httpx.AsyncClient | None = None
        self._http_loop: asyncio.AbstractEventLoop | None = None

    def _get_http_client(self) -> httpx.AsyncClient:
        """Return a reused loop-local AsyncClient without loading Windows SSL CA stores."""
        loop = asyncio.get_running_loop()
        if (
            self._http_client is None
            or self._http_client.is_closed
            or self._http_loop is not loop
        ):
            self._http_client = httpx.AsyncClient(
                verify=False,
                timeout=httpx.Timeout(8.0, connect=0.6),
                limits=httpx.Limits(max_connections=30, max_keepalive_connections=10),
            )
            self._http_loop = loop
        return self._http_client

    async def aclose(self) -> None:
        if self._http_client is not None and not self._http_client.is_closed:
            await self._http_client.aclose()
        self._http_client = None
        self._http_loop = None

    def validate_peer_id(self, peer_id: str) -> str:
        normalized = peer_id.strip().upper()
        if normalized not in self._configs:
            raise ValueError(f"Unknown peer_id: {peer_id}")
        return normalized

    def get_config(self, peer_id: str) -> PeerConfig:
        return self._configs[self.validate_peer_id(peer_id)]

    def list_peer_ids(self) -> list[str]:
        return sorted(self._configs.keys())

    def control_base_url(self, peer_id: str) -> str:
        cfg = self.get_config(peer_id)
        return f"http://127.0.0.1:{cfg.effective_control_port}"

    async def query_peer(
        self, peer_id: str, method: str, path: str, json_body: dict[str, Any] | None = None
    ) -> dict[str, Any] | None:
        """Send a request to a peer's loopback control server; returns None if unreachable."""
        url = f"{self.control_base_url(peer_id)}{path}"
        client = self._get_http_client()
        try:
            resp = await client.request(method, url, json=json_body)
            if resp.status_code >= 400:
                try:
                    err = resp.json()
                except Exception:
                    err = {"error": resp.text}
                return {"_http_error": resp.status_code, **err}
            return resp.json()
        except httpx.HTTPError:
            return None

    async def get_peer_status(self, peer_id: str) -> dict[str, Any]:
        pid = self.validate_peer_id(peer_id)
        cfg = self._configs[pid]
        live = await self.query_peer(pid, "GET", "/control/status")
        if live is not None and "_http_error" not in live:
            return {**live, "reachable": True}

        return {
            "peer_id": pid,
            "host": cfg.host,
            "tcp_port": cfg.tcp_port,
            "udp_port": cfg.udp_port,
            "control_port": cfg.effective_control_port,
            "status": "OFFLINE",
            "reachable": False,
            "protocol_version": cfg.protocol_version,
            "tls_enabled": cfg.security.tls_enabled,
            "certificate_identity": cfg.security.cert_identity,
            "certificate_fingerprint": None,
            "started_at": None,
            "heartbeats_sent": 0,
            "pending_count": 0,
            "duplicate_suppressed_count": 0,
            "rejected_message_count": 0,
            "security_failure_count": 0,
            "known_peers": [],
            "links": [],
            "routes": [],
            "route_history": [],
            "recovery_events": [],
        }

    async def get_all_statuses(self) -> list[dict[str, Any]]:
        results = await asyncio.gather(
            *(self.get_peer_status(pid) for pid in self.list_peer_ids())
        )
        return list(results)

    def _read_pid_file(self, peer_id: str) -> int | None:
        pid_file = self.pid_dir / f"{peer_id.lower()}.pid"
        if not pid_file.exists():
            return None
        raw = pid_file.read_text(encoding="utf-8").strip()
        return int(raw) if raw.isdigit() else None

    async def start_peer(self, peer_id: str) -> dict[str, Any]:
        pid = self.validate_peer_id(peer_id)
        status = await self.get_peer_status(pid)
        if status.get("reachable"):
            return status

        cfg_path = self.peer_config_paths[pid]
        run_peer_script = PROJECT_ROOT / "backend" / "run_peer.py"
        proc = subprocess.Popen(
            [sys.executable, str(run_peer_script), "--config", str(cfg_path)],
            cwd=str(PROJECT_ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
        self._managed_procs[pid] = proc

        # Wait briefly until peer control interface becomes reachable
        for _ in range(40):
            await asyncio.sleep(0.1)
            status = await self.get_peer_status(pid)
            if status.get("reachable"):
                return status
        return status

    @staticmethod
    def _kill_pid_tree(os_pid: int) -> None:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(os_pid)],
                capture_output=True,
                check=False,
            )
        else:
            try:
                os.kill(os_pid, signal.SIGTERM)
            except OSError:
                pass

    async def stop_peer(self, peer_id: str) -> dict[str, Any]:
        pid = self.validate_peer_id(peer_id)
        # Prefer graceful shutdown via loopback control API
        await self.query_peer(pid, "POST", "/control/shutdown")
        for _ in range(25):
            await asyncio.sleep(0.1)
            status = await self.get_peer_status(pid)
            if not status.get("reachable"):
                self._managed_procs.pop(pid, None)
                return status

        # Fallback: terminate full process tree (handles Windows .venv launcher shim + child)
        proc = self._managed_procs.pop(pid, None)
        if proc is not None and proc.poll() is None:
            self._kill_pid_tree(proc.pid)
        os_pid = self._read_pid_file(pid)
        if os_pid is not None:
            self._kill_pid_tree(os_pid)
        pid_file = self.pid_dir / f"{pid.lower()}.pid"
        if pid_file.exists():
            try:
                pid_file.unlink()
            except OSError:
                pass

        await asyncio.sleep(0.15)
        return await self.get_peer_status(pid)

    async def restart_peer(self, peer_id: str) -> dict[str, Any]:
        await self.stop_peer(peer_id)
        return await self.start_peer(peer_id)

    async def start_all(self) -> list[dict[str, Any]]:
        results = []
        for pid in self.list_peer_ids():
            results.append(await self.start_peer(pid))
        return results

    async def stop_all(self) -> list[dict[str, Any]]:
        results = []
        for pid in self.list_peer_ids():
            results.append(await self.stop_peer(pid))
        return results
