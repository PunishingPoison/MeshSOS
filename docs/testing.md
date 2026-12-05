# MeshSOS Testing and Evaluation Results

## 1. Test Environment

- **Platform:** Windows 11 laptop, Python 3.13.7, Node.js v26.7.0
- **Topology:** Three independent Python peer processes (`PEER_A`, `PEER_B`, `PEER_C`) bound to `127.0.0.1` on ports `50001–50003` (TCP TLS 1.3), `51001–51003` (UDP), and `52001–52003` (loopback control), each with its own SQLite database.
- **Scope Clarification:** All measured results represent a **local application-layer overlay environment** on one laptop, not physical Wi-Fi mesh performance across three separate hardware devices.

## 2. Automated Verification Matrix

| Scenario | Test File | Verified Behavior |
|---|---|---|
| Peer Config & Isolation | `backend/tests/test_phase1_setup.py` | Unique IDs/ports, separate SQLite DBs, independent OS shutdown |
| TCP Framing & Transport | `backend/tests/test_phase2_tcp.py` | 4-byte `!I` framing, fragmented streams, malformed frame rejection, concurrency |
| UDP Discovery & Heartbeat | `backend/tests/test_phase3_discovery.py` | Mutual discovery, missed-heartbeat tolerance, `OFFLINE` timeout, recovery |
| Direct Messaging & Dedup | `backend/tests/test_phase4_direct_messaging.py` | Direct `A → C`, `DELIVERED` ACK, duplicate UUID suppression, tamper/TTL/hop rejection |
| Multi-Hop Routing | `backend/tests/test_phase5_routing.py` | Weighted Dijkstra, `A → B → C` forwarding, reverse-route ACK delivery |
| Store-and-Forward | `backend/tests/test_phase6_store_and_forward.py` | Offline destination queuing, `STORED` ACK, SQLite persistence across relay restart |
| TLS 1.3 & Security | `backend/tests/test_phase7_security.py` | Strict TLS 1.3 mTLS, rogue CA rejection, identity spoofing block, plaintext rejection, SHA-256 check |
| Failure & Route Recovery | `backend/tests/test_phase8_recovery.py` | Alternate path recovery on relay failure, partition queue preservation |
| FastAPI & WebSocket | `backend/tests/test_phase9_dashboard_api.py` | Real peer control APIs, link toggles, `/api/metrics`, `/ws/events` |
| Frontend Bundle Serving | `backend/tests/test_phase10_frontend_serving.py` | Built React SPA served at `/`, dynamic LAN URL in `/api/health` |
| Full E2E Demo Sequence | `backend/tests/test_phase11_integration.py` | End-to-end demo flow across all 3 subprocesses via dashboard API |

## 3. Measured Benchmark Output (`scripts/run_evaluation.py`)

Executed against three live independent TLS 1.3 peer processes (`heartbeat_interval_sec=0.5`, `peer_timeout_sec=1.6`):

- **Direct 1-Hop Delivery Latency (`PEER_A → PEER_C`, 6 messages):** `6.44 ms` to `15.46 ms` (mean `8.58 ms`)
- **Multi-Hop 2-Hop Delivery Latency (`PEER_A → PEER_B → PEER_C`, 5 online messages):** `15.10 ms` to `24.75 ms` (mean `17.60 ms`)
- **Offline Store-and-Forward Delivery Time (from `PEER_C` reconnect to flush, 2 messages):** `12.09 ms` and `29.21 ms` (mean `20.65 ms`; end-to-end creation-to-delivery latency including intentional offline hold: `3437.85 ms` and `3778.21 ms`)
- **Route Recalculation Time:** `0.00 ms` when switching immediately to an alternate online path (`LINK_DISABLED`), `6623.13 ms` across full peer restart outage
- **Delivery Success Rate:** `100.0%` (`13 / 13` messages delivered)
- **Duplicate Processing Count:** `0` duplicates processed twice
