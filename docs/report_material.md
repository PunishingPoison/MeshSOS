# MeshSOS Academic Report & Demonstration Material

## 1. Abstract

MeshSOS is a decentralized, self-healing peer-to-peer emergency communication overlay network designed to exchange prioritized messages without a central messaging broker. Each peer executes as an independent process managing UDP peer discovery and heartbeat monitoring, mutual-TLS 1.3 TCP transport with length-prefixed JSON framing, Dijkstra shortest-path multi-hop routing, SHA-256 application integrity validation, duplicate message suppression, and SQLite-backed store-and-forward delivery. A FastAPI backend and responsive React dashboard allow laptop and mobile phone browsers on the same Wi-Fi LAN to observe live topology, inject messages through the peer engine, simulate logical link/node failures, and export measured experiment results.

## 2. Key Design Decisions & Guarantees

1. **Application-Layer Overlay vs. Physical Mesh:** MeshSOS runs on top of standard IP/TCP/UDP sockets (`127.0.0.1` in local development). It does not modify OS routing tables or use Wi-Fi Direct / Bluetooth.
2. **Durability Before Storage Acknowledgement:** Relays commit `messages` and `pending_messages` inside an atomic SQLite WAL transaction (`BEGIN IMMEDIATE` ... `COMMIT`) before emitting an application-level `STORED` acknowledgement.
3. **Decoupled Multi-Hop Acknowledgements:** Because intermediate connections must not block across multi-hop forwarding or offline delays, relays immediately reply `HOP_ACCEPTED` / `STORED` and route final `DELIVERED` acknowledgements back along recorded `reverse_route` hops (or Dijkstra fallback) on separate TLS 1.3 TCP connections.
4. **Transport & Identity Security:** Both client and server `SSLContext`s restrict TLS to `TLSVersion.TLSv1_3` with `CERT_REQUIRED`. Every inbound TCP frame verifies that the authenticated X.509 certificate Common Name matches `WireEnvelope.sender_peer_id`.
5. **Windows UDP Resilience:** On Windows `ProactorEventLoop`, sending a UDP datagram to an offline peer's port triggers ICMP Port Unreachable (`WSAECONNRESET`), which terminates asyncio UDP readers unless `SIO_UDP_CONNRESET` (`0x9800000C`) is disabled via `WSAIoctl`. MeshSOS applies this automatically on `win32`.

## 3. Demonstration Sequence (20-Step Live Walkthrough)

1. Start the dashboard (`.\scripts\start_dashboard.ps1`) and open `http://127.0.0.1:8000` on the laptop and `http://<LAN_IP>:8000` on the mobile phone.
2. Click **Start All Peers** on Overview (or run `.\scripts\start_local_peers.ps1`).
3. Observe `PEER_A`, `PEER_B`, and `PEER_C` transitioning to `ONLINE` via UDP discovery.
4. Send a direct `PEER_A → PEER_C` message on Messaging and show `DELIVERED` (`hop_count = 1`).
5. On Topology, click **Disable** on `PEER_A ↔ PEER_C`.
6. Send another `PEER_A → PEER_C` message and show `PEER_A → PEER_B → PEER_C` (`hop_count = 2`).
7. On Peers, click **Stop** on `PEER_C`.
8. Send `PEER_A → PEER_C` (`HIGH` priority) and observe status `STORED` with `Pending Queue = 1` on `PEER_B`.
9. Click **Start** on `PEER_C`; show automatic store-and-forward flush and status transition to `DELIVERED`.
10. Re-enable `PEER_A ↔ PEER_C`, click **Stop** on `PEER_B`, send `PEER_A → PEER_C`, and inspect `ROUTE_RECOVERED` in Monitoring and Results.
11. Run `pytest backend/tests/test_phase7_security.py -v` to demonstrate untrusted cert and tampered-checksum rejections, and inspect local loopback traffic (`tcp.port == 50001 || udp.port == 51001`) in Wireshark (`Npcap Loopback Adapter`).
