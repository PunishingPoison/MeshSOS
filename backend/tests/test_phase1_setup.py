"""Phase 1 acceptance tests: configuration, isolated SQLite databases, and independent peer processes."""

from __future__ import annotations

import json
import socket
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

from app.config.peer_config import (
    PeerConfig,
    load_peer_config,
    validate_cluster_uniqueness,
)
from app.config.settings import PROJECT_ROOT
from app.storage.database import DatabaseManager

CONFIG_FILES = [
    PROJECT_ROOT / "configs" / "peer_a.json",
    PROJECT_ROOT / "configs" / "peer_b.json",
    PROJECT_ROOT / "configs" / "peer_c.json",
]

EXPECTED_TABLES = {
    "delivery_events",
    "messages",
    "peers",
    "pending_messages",
    "processed_messages",
}


def _wait_for_file(path: Path, timeout_sec: float = 5.0) -> None:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        if path.exists() and path.stat().st_size > 0:
            return
        time.sleep(0.05)
    raise TimeoutError(f"Timed out waiting for file: {path}")


def _wait_for_peer_row(db_path: Path, peer_id: str, expected_status: str, timeout_sec: float = 5.0) -> dict:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        if db_path.exists():
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            try:
                row = conn.execute("SELECT * FROM peers WHERE peer_id = ?", (peer_id,)).fetchone()
                if row is not None and row["status"] == expected_status:
                    return dict(row)
            except sqlite3.OperationalError:
                pass
            finally:
                conn.close()
        time.sleep(0.05)
    raise TimeoutError(f"Timed out waiting for {peer_id} status={expected_status} in {db_path}")


def test_peer_configs_are_valid_and_unique() -> None:
    configs = [load_peer_config(path) for path in CONFIG_FILES]
    validate_cluster_uniqueness(configs)

    assert [c.peer_id for c in configs] == ["PEER_A", "PEER_B", "PEER_C"]
    assert [c.tcp_port for c in configs] == [50001, 50002, 50003]
    assert [c.udp_port for c in configs] == [51001, 51002, 51003]
    assert all(c.host == "127.0.0.1" for c in configs)
    assert len({c.resolved_db_path() for c in configs}) == 3


def test_cluster_uniqueness_rejects_shared_database(tmp_path: Path) -> None:
    cfg_a = load_peer_config(CONFIG_FILES[0])
    cfg_b = load_peer_config(CONFIG_FILES[1])
    shared_db = str(tmp_path / "shared.db")

    cfg_a_mod = PeerConfig.model_validate({**cfg_a.model_dump(), "db_path": shared_db})
    cfg_b_mod = PeerConfig.model_validate({**cfg_b.model_dump(), "db_path": shared_db})

    with pytest.raises(ValueError, match="share a SQLite database"):
        validate_cluster_uniqueness([cfg_a_mod, cfg_b_mod])


def test_isolated_sqlite_databases_and_schema(tmp_path: Path) -> None:
    db_a = DatabaseManager(tmp_path / "peer_a.db")
    db_b = DatabaseManager(tmp_path / "peer_b.db")
    db_c = DatabaseManager(tmp_path / "peer_c.db")

    try:
        for db, pid, tcp, udp in [
            (db_a, "PEER_A", 50001, 51001),
            (db_b, "PEER_B", 50002, 51002),
            (db_c, "PEER_C", 50003, 51003),
        ]:
            db.connect()
            assert EXPECTED_TABLES.issubset(set(db.list_tables()))
            db.upsert_peer(pid, "127.0.0.1", tcp, udp, "ONLINE", pid)

        assert db_a.get_peer("PEER_A") is not None
        assert db_a.get_peer("PEER_B") is None
        assert db_b.get_peer("PEER_B") is not None
        assert db_b.get_peer("PEER_C") is None
        assert db_c.get_peer("PEER_C") is not None
        assert db_c.get_peer("PEER_A") is None
    finally:
        db_a.close()
        db_b.close()
        db_c.close()


def _free_port(udp: bool = False) -> int:
    kind = socket.SOCK_DGRAM if udp else socket.SOCK_STREAM
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_three_independent_peer_processes_and_isolated_shutdown(tmp_path: Path) -> None:
    run_peer_script = PROJECT_ROOT / "backend" / "run_peer.py"
    temp_configs: list[Path] = []
    loaded_configs: list[PeerConfig] = []

    endpoints = {
        "PEER_A": (_free_port(False), _free_port(True), _free_port(False)),
        "PEER_B": (_free_port(False), _free_port(True), _free_port(False)),
        "PEER_C": (_free_port(False), _free_port(True), _free_port(False)),
    }

    for src_cfg_path in CONFIG_FILES:
        raw = json.loads(src_cfg_path.read_text(encoding="utf-8"))
        pid = raw["peer_id"]
        name = pid.lower()
        raw["tcp_port"], raw["udp_port"], raw["control_port"] = endpoints[pid]
        for kp in raw.get("known_peers", []):
            kp["tcp_port"], kp["udp_port"], _ = endpoints[kp["peer_id"]]
        raw["db_path"] = str(tmp_path / f"{name}.db")
        raw["log_path"] = str(tmp_path / f"{name}.log")
        temp_cfg = tmp_path / f"{name}.json"
        temp_cfg.write_text(json.dumps(raw), encoding="utf-8")
        temp_configs.append(temp_cfg)
        loaded_configs.append(load_peer_config(temp_cfg))

    procs: list[subprocess.Popen[str]] = []
    try:
        for temp_cfg in temp_configs:
            proc = subprocess.Popen(
                [sys.executable, str(run_peer_script), "--config", str(temp_cfg)],
                cwd=str(PROJECT_ROOT),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
            )
            procs.append(proc)

        # Verify all 3 processes run simultaneously with distinct PIDs
        assert len({p.pid for p in procs}) == 3
        for proc, cfg in zip(procs, loaded_configs):
            assert proc.poll() is None, f"{cfg.peer_id} exited prematurely"
            row = _wait_for_peer_row(cfg.resolved_db_path(), cfg.peer_id, "ONLINE")
            assert row["tcp_port"] == cfg.tcp_port
            assert row["udp_port"] == cfg.udp_port
            _wait_for_file(cfg.resolved_log_path())

        # Stop Peer B alone; Peer A and Peer C must stay alive
        procs[1].terminate()
        procs[1].wait(timeout=5)
        time.sleep(0.3)

        assert procs[0].poll() is None, "PEER_A stopped unexpectedly when PEER_B stopped"
        assert procs[2].poll() is None, "PEER_C stopped unexpectedly when PEER_B stopped"

        # Verify structured JSON logs contain PEER_STARTED for each peer
        for cfg in loaded_configs:
            lines = cfg.resolved_log_path().read_text(encoding="utf-8").strip().splitlines()
            entries = [json.loads(line) for line in lines]
            assert all(entry["peer_id"] == cfg.peer_id for entry in entries)
            assert any(entry["event"] == "PEER_STARTED" for entry in entries)
    finally:
        for proc in procs:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
