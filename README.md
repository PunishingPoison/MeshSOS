# MeshSOS

**MeshSOS: A Self-Healing Peer-to-Peer Emergency Communication Network**  
*A Secure Peer-to-Peer Overlay Network with Multi-Hop Forwarding and Store-and-Forward Message Delivery.*

> **Scope Note:** MeshSOS is an **application-layer P2P overlay network**. All three peer processes (`PEER_A`, `PEER_B`, `PEER_C`) run independently on the development laptop over `127.0.0.1` with separate ports and separate SQLite databases, while a FastAPI + React dashboard binds to `0.0.0.0:8000` for laptop and mobile Wi-Fi browser access. Physical Wi-Fi mesh, Wi-Fi Direct, and Bluetooth are outside scope.

## Implemented Capabilities (Phases 1–11 Complete)

- **Three Independent Peer Processes:** `PEER_A`, `PEER_B`, `PEER_C` with isolated SQLite WAL databases (`backend/data/peer_*.db`), structured JSON logs, and independent startup/shutdown.
- **UDP Discovery & Heartbeats:** Mutual peer discovery, configurable heartbeat interval (`2.0s`) and timeout (`6.0s`), and Windows `SIO_UDP_CONNRESET` handling.
- **TLS 1.3 Mutual Authentication & Integrity:** Local Root CA + per-peer X.509 certificates, strict `TLSv1.3` with `CERT_REQUIRED`, CN-to-`sender_peer_id` verification, and SHA-256 canonical message checksums.
- **TCP Length-Prefixed Framing:** Async `asyncio` TCP server/client using 4-byte network-order (`!I`) length-prefixed JSON envelopes.
- **Dijkstra Multi-Hop Routing & Failure Recovery:** Weighted logical graph, automatic route recalculation on peer timeout or logical link toggles, and reverse-route asynchronous `ACK` return.
- **Durable Store-and-Forward & Deduplication:** Atomic SQLite queuing (`pending_messages`) prior to `STORED` ACK, persistence across relay restarts, `HIGH`/`NORMAL` priority ordering, TTL expiry checks, and `processed_messages` duplicate suppression.
- **FastAPI + WebSocket + Responsive React Dashboard:** 6-page dark UI (Overview, React Flow Topology, Messaging, Peer Management, Live Monitoring, Measured Experiment Results with Recharts & JSON/CSV export) accessible from mobile browsers over Wi-Fi.

## Port Allocation

| Component | Peer ID | Host | TCP (TLS 1.3) | UDP (Discovery/HB) | Loopback Control | Database |
|---|---|---|---:|---:|---:|---|
| Peer A | `PEER_A` | `127.0.0.1` | 50001 | 51001 | 52001 | `backend/data/peer_a.db` |
| Peer B | `PEER_B` | `127.0.0.1` | 50002 | 51002 | 52002 | `backend/data/peer_b.db` |
| Peer C | `PEER_C` | `127.0.0.1` | 50003 | 51003 | 52003 | `backend/data/peer_c.db` |
| Dashboard | — | `0.0.0.0` | 8000 (HTTP/WS) | — | — | Aggregates peer APIs |

## Quick Start (Windows PowerShell)

```powershell
# 1. Python environment & dependencies
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt

# 2. Generate local CA and peer TLS 1.3 certificates
.\scripts\generate_certificates.ps1

# 3. Build React frontend
cd frontend; npm install; npm run build; cd ..

# 4. (Optional, one-time Admin) Allow port 8000 on Private Wi-Fi for mobile phone access
.\scripts\configure_firewall.ps1

# 5. Start the dashboard (prints detected mobile LAN URL)
.\scripts\start_dashboard.ps1
```

You can start/stop the peers either from the dashboard (**Overview** / **Peers** tabs) or directly via PowerShell:

```powershell
.\scripts\start_local_peers.ps1
.\scripts\stop_local_peers.ps1 -Peers PEER_B
.\scripts\stop_local_peers.ps1
```

## Automated Tests & Documentation

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -v
.\.venv\Scripts\python.exe scripts/run_evaluation.py
```

- [Architecture](docs/architecture.md)
- [Wire Protocol](docs/protocol.md)
- [Setup Guide](docs/setup.md)
- [Testing & Measured Results](docs/testing.md)
- [Academic Report & Demo Sequence](docs/report_material.md)
