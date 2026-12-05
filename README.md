# MeshSOS

**MeshSOS: A Self-Healing Peer-to-Peer Emergency Communication Network**

An application-layer peer-to-peer overlay network built in Python (with a React monitoring dashboard in later phases) supporting UDP discovery and heartbeats, TLS 1.3 mutual-authenticated TCP messaging, Dijkstra multi-hop forwarding, and SQLite-backed store-and-forward delivery.

> **Scope Note:** MeshSOS is an application-layer P2P overlay network running three independent local peer processes (`PEER_A`, `PEER_B`, `PEER_C`) on `127.0.0.1` over separate ports and separate SQLite databases. It does not implement physical Wi-Fi mesh, Wi-Fi Direct, or Bluetooth networking.

## Current Implementation Status

- **Phase 1 (Complete):** Project setup, configuration validation, structured JSON logging, isolated per-peer SQLite databases, and three independently runnable peer processes.
- **Phases 2–11:** Pending approval.

## Peer Configuration (Local Development)

| Peer | Peer ID | Host | TCP Port | UDP Port | SQLite Database |
|---|---|---|---:|---:|---|
| Peer A | `PEER_A` | `127.0.0.1` | 50001 | 51001 | `backend/data/peer_a.db` |
| Peer B | `PEER_B` | `127.0.0.1` | 50002 | 51002 | `backend/data/peer_b.db` |
| Peer C | `PEER_C` | `127.0.0.1` | 50003 | 51003 | `backend/data/peer_c.db` |

## Setup (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
```

## Running the Three Independent Peers

Start each peer in its own terminal:

```powershell
.\.venv\Scripts\python.exe backend/run_peer.py --config configs/peer_a.json
.\.venv\Scripts\python.exe backend/run_peer.py --config configs/peer_b.json
.\.venv\Scripts\python.exe backend/run_peer.py --config configs/peer_c.json
```

Or use the helper scripts:

```powershell
.\scripts\start_local_peers.ps1
.\scripts\stop_local_peers.ps1
```

Stop a single peer (for example, `PEER_B`) without affecting the others:

```powershell
.\scripts\stop_local_peers.ps1 -Peers PEER_B
```

## Running Automated Tests

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -v
```
