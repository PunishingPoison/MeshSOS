# MeshSOS System Architecture

## 1. Architectural Scope

MeshSOS is an **application-layer peer-to-peer (P2P) overlay network**, not a physical Wi-Fi mesh, Wi-Fi Direct, or Bluetooth transport. On the development laptop, three independent Python OS processes (`PEER_A`, `PEER_B`, `PEER_C`) bind to distinct local loopback ports (`127.0.0.1`) and maintain three separate SQLite databases. A FastAPI dashboard backend binds to `0.0.0.0:8000` so a mobile phone on the same Wi-Fi LAN can monitor and control the overlay from a mobile web browser without running Python or peer networking code.

## 2. Two-Layer Design

### Layer 1: Peer Networking Engine (`backend/app/`)

Each peer process runs `PeerNode` (`backend/app/main.py`) containing:

1. **Peer Discovery & Heartbeats (`discovery/`, `networking/udp_discovery.py`):** Sends periodic `DISCOVERY` and `HEARTBEAT` UDP datagrams to configured peer endpoints. `PeerRegistry` tracks peer availability (`UNKNOWN` → `ONLINE` → `OFFLINE`) and marks a peer offline only after `peer_timeout_sec` (default `6.0s`, vs `2.0s` heartbeat interval) so a single missed packet does not trigger false failures.
2. **TCP Transport & Framing (`networking/tcp_server.py`, `tcp_client.py`, `message_framing.py`):** Non-blocking `asyncio` TCP servers/clients using 4-byte unsigned network-order (`!I`) length-prefixed UTF-8 JSON frames (`WireEnvelope`).
3. **Security (`security/tls_context.py`, `certificate_manager.py`, `integrity.py`):** Enforces TLS 1.3 (`TLSVersion.TLSv1_3` min/max) with mutual certificate verification (`CERT_REQUIRED`) against a local Root CA (`ca.crt`), maps verified X.509 `CN` identity to `sender_peer_id`, and computes/verifies SHA-256 checksums over canonical origin message JSON.
4. **Routing (`routing/network_graph.py`, `dijkstra.py`, `routing_table.py`):** Maintains a weighted logical graph combining peer availability with dashboard-toggleable logical link states, computing shortest paths via Dijkstra's algorithm and recording `ROUTE_CHANGED` / `ROUTE_RECOVERED` events.
5. **Messaging, Deduplication & Store-and-Forward (`messaging/`, `storage/`):** Validates schema, protocol version, peer identities, expiry TTL, hop count, and SHA-256 integrity; suppresses duplicate UUIDs via `processed_messages`; forwards across hops asynchronously; commits undelivered relay messages to `pending_messages` in SQLite before returning a `STORED` acknowledgement; and automatically flushes queued messages when destinations or alternate routes recover.
6. **Loopback Control Server (`networking/peer_control_server.py`):** Exposes a local-only HTTP/JSON control API on `127.0.0.1:52001..52003` for dashboard inspection and message injection.

### Layer 2: Dashboard & Management Interface (`api/`, `process_manager/`, `frontend/`)

1. **FastAPI Backend (`api/server.py`, `routes.py`, `websocket.py`):** Aggregates peer state over loopback control endpoints, never directly mutates peer SQLite databases, detects the laptop's Wi-Fi LAN IP at runtime, and broadcasts state diffs over `/ws/events`.
2. **Peer Process Manager (`process_manager/peer_process_manager.py`):** Safely starts, stops, and restarts only allowlisted peer configurations (`PEER_A`, `PEER_B`, `PEER_C`).
3. **Responsive React Dashboard (`frontend/src/`):** Built with React, Vite, Tailwind CSS, React Flow (`@xyflow/react`), and Recharts, served directly by FastAPI from `frontend/dist/`.

## 3. Port & Storage Allocation

| Peer | Bind Host | TCP (TLS 1.3) | UDP (Discovery/HB) | Loopback Control | SQLite Database |
|---|---|---:|---:|---:|---|
| `PEER_A` | `127.0.0.1` | 50001 | 51001 | 52001 | `backend/data/peer_a.db` |
| `PEER_B` | `127.0.0.1` | 50002 | 51002 | 52002 | `backend/data/peer_b.db` |
| `PEER_C` | `127.0.0.1` | 50003 | 51003 | 52003 | `backend/data/peer_c.db` |
| Dashboard | `0.0.0.0` | 8000 (HTTP/WS) | — | — | Aggregates peer APIs |
