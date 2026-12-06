# CNS-AAT1: Developing a Client-Server / Peer-to-Peer Model for Providing a Particular Service and Demonstration of Error-Free and Secure Communications Among Them [50 Marks]

## Report [PO9]

- **Course:** Computer Networks (`24AM5PCCNS`)
- **Assessment Component:** CNS-AAT1 (Alternative Assessment Tool 1 — 50 Marks)
- **Repository:** `https://github.com/PunishingPoison/MeshSOS.git`

---

## 1. Students Team [PO8]

| Sl. No. | Student Name [USN] | Primary Role & Ownership |
|---:|---|---|
| 1 | `[Member 1 Name]` `[USN]` | Peer Networking Engine (TCP Framing, UDP Discovery/Heartbeat, mTLS 1.3 Security, Routing & Store-and-Forward) |
| 2 | `[Member 2 Name]` `[USN]` | Persistent SQLite Storage, FastAPI Dashboard Backend, Loopback Control Server, Automated Evaluation & `pytest` Suite |
| 3 | `[Member 3 Name]` `[USN]` | Responsive React Dashboard UI/UX (`frontend-design`), Two-Sided Peer Chat Stations, React Flow Topology & Live Demonstration Guide |

> **Note:** Replace `[Member N Name]` and `[USN]` above with the team's registered names and USNs before final submission.

---

## 2. Title [CO1-PO3]

**AAT1: Design and Implementation of MeshSOS — A Self-Healing Peer-to-Peer Emergency Overlay Communication Network with Mutual TLS 1.3, Multi-Hop Forwarding, and Store-and-Forward Delivery [CO1-PO3]**

---

## 3. Area of Application

**Decentralized Emergency Communication, Disaster-Resilient Tactical Messaging, and Fault-Tolerant Application-Layer Overlay Networking.**

When conventional centralized messaging servers or relay paths experience partial outages or transient link failures, emergency coordination requires lightweight peer nodes capable of discovering active neighbors, encrypting point-to-point frames, dynamically computing shortest alternate paths around failed hops, and buffering undeliverable messages persistently until destination nodes reconnect.

**Architectural Scope Clarification (Application-Layer Overlay vs. Physical Mesh):**
MeshSOS is implemented as an **application-layer peer-to-peer (P2P) overlay network** rather than a physical Wi-Fi mesh, Wi-Fi Direct, or Bluetooth transport. In the local demonstration environment on one Windows 11 laptop, three independent Python operating-system processes (`PEER_A`, `PEER_B`, and `PEER_C`) bind to separate loopback ports on `127.0.0.1` and maintain three completely separate SQLite databases (`peer_a.db`, `peer_b.db`, `peer_c.db`). A mobile phone on the same Wi-Fi LAN opens the responsive React dashboard over HTTP/WebSockets (`0.0.0.0:8000`) to operate a dedicated peer chat station (`Peer C`) without running the Python peer engine on mobile hardware.

---

## 4. Application of Knowledge & Concepts Learned During Computer Networks Course [CO1-PO1]

MeshSOS directly operationalizes core transport, network, and application-layer concepts from `24AM5PCCNS`:

1. **Hybrid Peer-to-Peer & Client-Server Communication Model:**
   - **Data & Control Plane (Layer 1 — Pure P2P Overlay):** Every peer acts simultaneously as both a **server** (`AsyncTCPServer`, `UdpDiscoveryService`, and `PeerControlServer`) and a **client** (`AsyncTCPClient` and UDP datagram sender). Peers exchange emergency messages directly or via relay peers without any central message broker.
   - **Management Plane (Layer 2 — Client-Server Dashboard):** A FastAPI server binds to `0.0.0.0:8000` and serves the built React single-page application (SPA) to laptop and mobile web browsers, aggregating peer telemetry strictly via per-peer loopback HTTP control endpoints (`127.0.0.1:52001–52003`) without bypassing the P2P networking layer or sharing databases.

2. **Connectionless vs. Connection-Oriented Communication:**
   - **Connectionless UDP (`SOCK_DGRAM`):** Used for lightweight periodic `DISCOVERY` and `HEARTBEAT` announcements on ports `51001–51003`. Because UDP has no handshake or connection teardown overhead, peers quickly detect arrivals and timeout after missed heartbeats (`peer_timeout_sec = 6.0s` default vs. `2.0s` heartbeat interval).
   - **Connection-Oriented TCP (`SOCK_STREAM`):** Used for all `DATA`, `ACK`, `HOP_ACCEPTED`, `LINK_CONTROL`, and `PING` frames on ports `50001–50003`. Because TCP guarantees in-order, reliable byte streams, it handles large structured payloads safely alongside application-layer framing.

3. **Sockets, Custom Application Framing & APIs:**
   - Non-blocking `asyncio` socket servers/clients avoid head-of-line thread blocking.
   - Because TCP is an unstructured byte stream (where `read()` may fragment or coalesce packets), MeshSOS implements deterministic **4-byte unsigned network-byte-order (`!I`) length-prefixed framing** (`MAX_FRAME_SIZE = 1 MiB`) carrying UTF-8 JSON `WireEnvelope` payloads validated with Pydantic v2.
   - REST (`/api/*`) and WebSocket (`/ws/events`) APIs expose real-time topology updates, latency metrics, and peer chat histories.

4. **Addressing and Role of Port Numbers:**
   - Process isolation on a single host is achieved via **port multiplexing** on `127.0.0.1` alongside `0.0.0.0:8000` LAN exposure for the web dashboard:

| Node / Service | Bind IP | TCP Data Port (TLS 1.3) | UDP Discovery/HB Port | Loopback Control Port | Isolated SQLite DB |
|---|---|---:|---:|---:|---|
| Peer A (`PEER_A`) | `127.0.0.1` | `50001` | `51001` | `52001` | `backend/data/peer_a.db` |
| Peer B (`PEER_B`) | `127.0.0.1` | `50002` | `51002` | `52002` | `backend/data/peer_b.db` |
| Peer C (`PEER_C`) | `127.0.0.1` | `50003` | `51003` | `52003` | `backend/data/peer_c.db` |
| Dashboard Server | `0.0.0.0` | `8000` (HTTP / WS) | — | Queries `52001–52003` | None (aggregates live state) |

---

## 5. Communication Model, Protocols & Cryptographic Methods Used [CO1-PO1]

### Communication Model and Protocol Chosen [CO1-PO1]

- **Overlay Communication Model:** Three-node symmetric P2P mesh overlay (`PEER_A ↔ PEER_B`, `PEER_B ↔ PEER_C`, `PEER_A ↔ PEER_C`) where each node acts as an originator, Dijkstra router, store-and-forward relay, and destination endpoint.
- **Discovery & Liveness Protocol:** **UDP/IPv4** carrying JSON `UdpDiscoveryPacket` datagrams (`DISCOVERY` and `HEARTBEAT`), tolerating transient single-packet jitter before marking a peer `OFFLINE`.
- **Reliable Messaging & Acknowledgement Protocol:** **TCP/IPv4** wrapped in **TLS 1.3** with 4-byte (`!I`) length-prefixed JSON `WireEnvelope` frames (`DATA`, `HOP_ACCEPTED`, `ACK`, `LINK_CONTROL`, `PING`) plus reverse-path application-level `STORED` / `DELIVERED` / `FAILED` acknowledgements.
- **Routing Protocol:** Weighted **Dijkstra Shortest-Path** calculation (`heapq`) combining live peer availability (`PeerRegistry`) with toggleable logical link states (`NetworkGraph`), supporting `HIGH` and `NORMAL` priority queuing, TTL expiration (`expires_at`), hop limits (`max_hops`), and UUID deduplication (`processed_messages`).

### Cryptographic Method Used [CO1-PO1]

1. **Transport Layer Encryption & Mutual Authentication — Strict TLS 1.3 (`mTLS`):**
   - Built on Python `ssl.SSLContext` pinned to `minimum_version = TLSVersion.TLSv1_3` and `maximum_version = TLSVersion.TLSv1_3` (eliminating TLS 1.0/1.1/1.2 downgrade attacks).
   - Configured with `verify_mode = ssl.CERT_REQUIRED` against a dedicated X.509 **MeshSOS Root CA** (`backend/certificates/ca.crt`), forcing both client and server peers to present signed peer certificates (`peer_a.crt`, `peer_b.crt`, `peer_c.crt`) and private keys (`*.key`) with Subject Alternative Names (`DNS:PEER_A`, `IP:127.0.0.1`).
   - Application-layer identity binding ensures the authenticated TLS X.509 certificate Common Name (`CN`) extracted from `ssl_object.getpeercert()` equals `WireEnvelope.sender_peer_id`, preventing peer spoofing even between authenticated cluster members.
2. **End-to-End Message Integrity — SHA-256 over Canonical JSON:**
   - Origin fields (`message_id`, `protocol_version`, `sender_id`, `destination_id`, `created_at`, `expires_at`, `priority`, `payload`) are serialized deterministically (`sort_keys=True, separators=(",", ":")`) and hashed with **SHA-256**. Because mutable forwarding metadata (`hop_count`, `previous_hop`, `route_trace`) is excluded from the digest, every intermediate relay and final recipient independently detects tampering without private-key re-signing.

---

## 6. Justification of Selection [CO1-PO2]

| Design Decision | Alternatives Considered | Technical Justification for Selection |
|---|---|---|
| **TLS 1.3 Mutual Authentication (mTLS)** | Plaintext TCP or pre-shared symmetric key | Prevents passive eavesdropping, man-in-the-middle tampering, untrusted rogue-peer injection, and peer-identity spoofing in a single standardized 1-RTT cryptographic handshake. |
| **Dual Transport (UDP Heartbeat + TCP Data)** | TCP-only heartbeats or UDP-only messaging | UDP heartbeats avoid connection setup storms when peers fail; TCP guarantees lossless in-order delivery for JSON message envelopes and multi-hop relays. |
| **Weighted Dijkstra Overlay Routing** | Static routing table or flooding | Flooding wastes bandwidth and creates broadcast storms; static tables fail on link outages. Dijkstra guarantees loop-free, minimum-cost paths (`A→B→C` when `A↔C` is disabled). |
| **Per-Peer Isolated SQLite (WAL Mode)** | Shared single SQLite DB or JSON flat files | True process isolation (crash or restart of Peer C leaves Peers A and B unaffected), ACID crash recovery (`BEGIN IMMEDIATE ... COMMIT` before returning `STORED` ACK), and non-blocking reads under `PRAGMA journal_mode = WAL`. |
| **Asyncio `!I` Length-Prefixed Framing** | Newline-delimited JSON or raw `recv()` | Immune to embedded newlines in message payloads and immune to TCP stream fragmentation/coalescing. |
| **SHA-256 Origin Checksum** | Relying solely on hop-by-hop TLS | Provides end-to-end payload integrity verification across multi-hop store-and-forward relays where TLS terminates hop-by-hop. |

---

## 7. Project and Team Plan: Gantt Chart [CO1-CO4-PO8, PO10]

| Phase | Deliverable / Activity | Timeline (Week / Milestone) | Assigned Owner | Verification Output |
|---|---|---|---|---|
| **P1** | Architecture, Port Plan, Isolated `PeerNode` & SQLite Schema | Week 1 | Member 1 & 2 | `test_phase1_setup.py` passing |
| **P2** | Asyncio `!I` TCP Framing, Server & Client Transport | Week 2 | Member 1 | `test_phase2_tcp.py` passing |
| **P3** | UDP Peer Discovery, Heartbeat & `WSAECONNRESET` Handling | Week 3 | Member 1 | `test_phase3_discovery.py` passing |
| **P4** | Direct Messaging, SHA-256 Validation & UUID Deduplication | Week 4 | Member 1 & 2 | `test_phase4_direct_messaging.py` passing |
| **P5** | Dynamic `NetworkGraph` & Dijkstra Multi-Hop Relay | Week 5 | Member 1 | `test_phase5_routing.py` passing |
| **P6** | SQLite WAL Store-and-Forward Queue & Auto-Flush | Week 6 | Member 2 | `test_phase6_store_and_forward.py` passing |
| **P7** | Root CA, TLS 1.3 mTLS Contexts & CN Identity Binding | Week 7 | Member 1 | `test_phase7_security.py` passing |
| **P8** | Link Failure Controls, Route Recovery & Partition Tests | Week 8 | Member 2 | `test_phase8_recovery.py` passing |
| **P9** | FastAPI Aggregator, Process Manager & WebSocket Hub | Week 9 | Member 2 | `test_phase9_dashboard_api.py` passing |
| **P10** | Light Swiss-Rescue React SPA, Chat Stations & Live Demo | Week 10 | Member 3 | `test_phase10_frontend_serving.py` + Browser E2E |
| **P11** | Full Benchmark (`run_evaluation.py`), Hardening & AAT1 Report | Week 11–12 | Full Team | `test_phase11_integration.py` + Report |

```mermaid
flowchart LR
    P1["P1-P3: Overlay Core\n(Isolation, TCP Framing, UDP HB)"] --> P2["P4-P6: Messaging & Persistence\n(Dedup, Dijkstra, Store-Forward)"]
    P2 --> P3["P7-P8: Security & Self-Healing\n(TLS 1.3 mTLS, Route Recovery)"]
    P3 --> P4["P9-P11: Dashboard & Verification\n(FastAPI, React UI, Benchmarks, Report)"]
```

---

## 8. Design & Algorithms [CO1-PO3]

### Overall Two-Layer Architecture

```mermaid
flowchart TB
    subgraph L2["Layer 2: Dashboard & Mobile Interface (0.0.0.0:8000)"]
        UI["React SPA\n(Overview, Peer A/B Laptop Tabs, Peer C Mobile Tab, Topology)"]
        API["FastAPI + WebSocket Hub\n(Aggregates loopback telemetry; zero shared DB)"]
        UI <-->|"HTTP / WS"| API
    end

    subgraph L1["Layer 1: Independent P2P Overlay Processes (127.0.0.1)"]
        PA["PEER_A\nTCP 50001 | UDP 51001 | Ctl 52001\npeer_a.db + peer_a.crt"]
        PB["PEER_B\nTCP 50002 | UDP 51002 | Ctl 52002\npeer_b.db + peer_b.crt"]
        PC["PEER_C\nTCP 50003 | UDP 51003 | Ctl 52003\npeer_c.db + peer_c.crt"]
        PA <-->|"TLS 1.3 TCP + UDP HB"| PB
        PB <-->|"TLS 1.3 TCP + UDP HB"| PC
        PA <-->|"TLS 1.3 TCP + UDP HB"| PC
    end

    API <-->|"HTTPS/HTTP Loopback Control\n(52001-52003)"| PA
    API <-->|"Loopback Control"| PB
    API <-->|"Loopback Control"| PC
```

### Multi-Hop & Store-and-Forward Protocol Flow

```mermaid
sequenceDiagram
    participant A as PEER_A (Sender)
    participant B as PEER_B (Relay)
    participant C as PEER_C (Destination)

    Note over A,C: Direct link A-C disabled -> Dijkstra chooses A -> B -> C
    A->>B: TLS 1.3 Frame DATA (hop_count=1, route=[A])
    Note over B: Validate SHA-256, check dedup, C is OFFLINE
    B->>B: BEGIN IMMEDIATE -> save messages + pending_messages -> COMMIT
    B-->>A: ACK (STORED at PEER_B)
    Note over C: PEER_C starts and broadcasts UDP DISCOVERY
    C--)B: UDP DISCOVERY / HEARTBEAT
    B->>B: Registry triggers _on_peer_status_changed(C=ONLINE) -> flush_pending_messages()
    B->>C: TLS 1.3 Frame DATA (hop_count=2, route=[A, B])
    C->>C: Validate SHA-256 & dedup -> save DELIVERED -> measure latency_ms
    C-->>B: ACK (DELIVERED, hop_path=[A, B, C])
    B->>A: Reverse-route ACK (DELIVERED) over TLS 1.3
```

### Algorithm 1 — Peer Client (Discovery Sender, Route Lookup & Outbound `send_message`)

1. **Initialization:** Bind local UDP socket (disabling `SIO_UDP_CONNRESET` on Windows) and load TLS 1.3 client `SSLContext` (`CERT_REQUIRED`, CA trust store, own certificate/key).
2. **UDP Heartbeat Loop:** Every `heartbeat_interval_sec` (`2.0s` runtime / `0.5s` evaluation), serialize `UdpDiscoveryPacket` (`DISCOVERY` or `HEARTBEAT`, TCP/UDP ports, protocol version, certificate identity & fingerprint) and send to each peer in `PeerRegistry`.
3. **Send Message (`send_message`):**
   - Generate UUID `message_id`, UTC `created_at`, optional `expires_at`, and SHA-256 `checksum` over canonical origin fields.
   - Persist record with status `CREATED` in sender's own SQLite DB.
   - Resolve `next_hop` via Dijkstra shortest-path lookup (`RoutingTable.get_route(destination_id)`).
   - **Store-and-Forward Fallback:** If destination is offline and unreachable directly, check if an online enabled neighbor has an enabled edge toward the destination so the relay can hold the message; otherwise retain locally in `pending_messages` as `STORED`.
   - When `next_hop` exists, open TLS 1.3 TCP connection with `server_hostname = next_hop`, verify server cert `CN == next_hop`, write `!I`-framed `WireEnvelope("DATA", ...)`, and await synchronous `HOP_ACCEPTED` or `ACK`. On transport failure, call `_commit_pending_message(...)` immediately.

### Algorithm 2 — Peer Server (TLS Listener, Relay Validation, Dijkstra Forwarding & Flush)

1. **Startup:** Bind `AsyncTCPServer` on `127.0.0.1:<tcp_port>` using `SO_EXCLUSIVEADDRUSE` on Windows and TLS 1.3 `SSLContext(CERT_REQUIRED)`. Start UDP heartbeat timeout monitor loop.
2. **Timeout Detection:** Every check interval, if `now - peer.last_seen > peer_timeout_sec` (`6.0s` default / `1.6s` evaluation), transition peer to `OFFLINE`, recompute Dijkstra routing table, and emit `PEER_OFFLINE` + `ROUTE_CHANGED`.
3. **Inbound Frame Handler (`handle_incoming_data`):**
   - Read 4-byte `!I` length prefix via `readexactly(4)`, reject `length <= 0` or `length > MAX_FRAME_SIZE`, and verify X.509 `CN == envelope.sender_peer_id`.
   - Validate schema, `protocol_version`, expiry TTL, `hop_count <= max_hops`, and `verify_message_checksum(payload)`. Return `ACK(FAILED)` on any violation.
   - **Duplicate Suppression:** Query `processed_messages(message_id)`. If present, increment `duplicate_suppressed_count`, log `DUPLICATE_SUPPRESSED`, and return idempotent `ACK` without reprocessing.
   - **Destination Match:** If `destination_id == self.peer_id`, append `self.peer_id` to `route_trace`, compute `latency_ms`, persist `DELIVERED`, record `processed_messages`, and return `ACK(DELIVERED)`.
   - **Relay / Store-and-Forward:** Otherwise call `_relay_or_store`. Look up `next_hop` via `compute_shortest_path(adjacency, self.peer_id, destination_id)`.
     - If `next_hop is None`, execute atomic SQLite transaction (`messages` + `pending_messages`) **before** returning `ACK(STORED)`.
     - If `next_hop` exists, increment `hop_count`, append `self.peer_id` to `route_trace`, record `FORWARDED`, spawn async task `_deliver_to_next_hop`, and return `HOP_ACCEPTED`.
4. **Automatic Flush:** When UDP discovery/heartbeat transitions a peer to `ONLINE` (or link state becomes enabled), trigger `flush_pending_messages(ignore_schedule=True)` ordered by priority (`HIGH` first) to deliver queued messages immediately.

---

## 9. Tools & APIs Used for Implementation [CO1-PO5]

| Category | Tool / Library / API | Version / Specification | Purpose in MeshSOS |
|---|---|---|---|
| **Language & Runtime** | Python & `asyncio` | Python `3.13.7` (`>=3.11`) | Asynchronous TCP/UDP sockets, concurrency, peer subprocesses |
| **Security & Crypto** | Python `ssl`, `hashlib`, OpenSSL (`ca.crt` / `peer_*.crt`) | Strict TLS 1.3 (`CERT_REQUIRED`) & SHA-256 | Mutual peer authentication, transport confidentiality, origin integrity |
| **Validation & Serialization** | Pydantic | `>=2.7.0,<3.0.0` | Strict validation for `WireEnvelope`, `MeshMessage`, `PeerConfig` |
| **Persistence** | SQLite (`sqlite3`, WAL mode) | 5 tables per peer DB | Isolated per-peer message history, dedup table, event logs, pending queue |
| **Dashboard Backend** | FastAPI + Uvicorn + HTTPX + WebSockets | `fastapi>=0.115.0`, `uvicorn>=0.32.0`, `httpx>=0.27.0` | LAN-accessible HTTP API, peer process lifecycle manager, live WS telemetry |
| **Frontend UI** | React + Vite + Tailwind CSS + React Flow + Recharts + Lucide | React `18.3.1`, Vite `6.0.5`, `@xyflow/react ^12.4.0`, `recharts ^2.15.0`, `tailwindcss ^4.0.0` | Light Swiss-rescue interface, two-sided peer chats, live interactive graph, latency charts |
| **Verification & Capture** | `pytest` (`>=8.0.0`) & Playwright / Chromium / Wireshark | 20 automated tests + `Npcap Loopback` | Protocol unit/integration testing, real E2E browser checks, TLS traffic inspection |

---

## 10. Code / Client and Server Developed [CO1-PO5]

### A. Length-Prefixed Framing (`backend/app/networking/message_framing.py`)

```python
HEADER_FORMAT = "!I"
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)
MAX_FRAME_SIZE = 1024 * 1024  # 1 MiB safety limit

class WireEnvelope(BaseModel):
    """Top-level envelope sent over MeshSOS TCP connections."""
    msg_type: str = Field(..., pattern="^(DATA|ACK|HOP_ACCEPTED|LINK_CONTROL|PING)$")
    sender_peer_id: str = Field(..., min_length=1, max_length=64)
    payload: dict[str, Any] = Field(default_factory=dict)

def encode_frame(envelope: WireEnvelope) -> bytes:
    """Serialize a WireEnvelope into a 4-byte length-prefixed UTF-8 JSON frame."""
    body = envelope.model_dump_json().encode("utf-8")
    if len(body) > MAX_FRAME_SIZE:
        raise ValueError(f"Frame body size {len(body)} exceeds maximum {MAX_FRAME_SIZE} bytes")
    return struct.pack(HEADER_FORMAT, len(body)) + body

async def read_frame(
    reader: asyncio.StreamReader,
    max_frame_size: int = MAX_FRAME_SIZE,
) -> WireEnvelope | None:
    """Read a single length-prefixed WireEnvelope from an asyncio StreamReader."""
    try:
        header = await reader.readexactly(HEADER_SIZE)
    except asyncio.IncompleteReadError as exc:
        if not exc.partial:
            return None
        raise FramingError("Incomplete frame header while reading from TCP stream") from exc

    (length,) = struct.unpack(HEADER_FORMAT, header)
    if length <= 0 or length > max_frame_size:
        raise FramingError(f"Invalid frame length: {length}")

    payload_bytes = await reader.readexactly(length)
    raw_obj = json.loads(payload_bytes.decode("utf-8"))
    return WireEnvelope.model_validate(raw_obj)
```

### B. Client Code — Mutual-TLS Outbound TCP Client (`backend/app/networking/tcp_client.py`)

```python
async def send_envelope(
    self,
    host: str,
    port: int,
    envelope: WireEnvelope,
    expected_peer_id: str | None = None,
    expect_response: bool = True,
) -> WireEnvelope | None:
    """Open a TCP/TLS connection, verify peer identity, write one frame, and optionally read reply."""
    server_hostname = expected_peer_id if self.ssl_context is not None else None
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(
                host=host,
                port=port,
                ssl=self.ssl_context,
                server_hostname=server_hostname,
            ),
            timeout=self.connect_timeout_sec,
        )
    except (OSError, asyncio.TimeoutError, ssl.SSLError) as exc:
        raise TCPTransportError(f"Failed to connect to {host}:{port}: {exc}") from exc

    try:
        if self.require_tls and expected_peer_id is not None:
            auth_peer_id = extract_authenticated_identity(writer)
            if auth_peer_id != expected_peer_id:
                raise TCPTransportError(
                    f"Peer identity mismatch: expected '{expected_peer_id}', authenticated '{auth_peer_id}'"
                )

        await write_frame(writer, envelope)
        if not expect_response:
            return None

        response = await asyncio.wait_for(read_frame(reader), timeout=self.io_timeout_sec)
        if response is None:
            raise TCPTransportError(f"Peer {host}:{port} closed connection without response")
        return response
    finally:
        writer.close()
        await writer.wait_closed()
```

### C. Server Code — Mutual-TLS TCP Server & Relay (`backend/app/networking/tcp_server.py` & `tls_context.py`)

```python
def create_server_ssl_context(ca_cert_path: Path, cert_path: Path, key_path: Path) -> ssl.SSLContext:
    """Create a strict TLS 1.3 SSLContext requiring client certificates."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.maximum_version = ssl.TLSVersion.TLSv1_3
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.load_verify_locations(cafile=str(ca_cert_path))
    ctx.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
    return ctx

def extract_authenticated_identity(writer: asyncio.StreamWriter) -> str | None:
    """Extract the peer Common Name (CN) from a mutually authenticated TLS socket."""
    ssl_obj = writer.get_extra_info("ssl_object")
    if ssl_obj is None:
        return None
    cert = ssl_obj.getpeercert()
    if not cert:
        return None
    for rdn in cert.get("subject", ()):
        for key, value in rdn:
            if key == "commonName":
                return str(value)
    return None

# Inside AsyncTCPServer.start(): Windows strict exclusive port binding
if sys.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    sock.bind((self.host, self.port))
    sock.listen(128)
    sock.setblocking(False)
    self._server = await asyncio.start_server(
        self._handle_connection,
        sock=sock,
        ssl=self.ssl_context,
    )
```

### D. Routing & Integrity Modules (`backend/app/routing/dijkstra.py` & `security/integrity.py`)

```python
def compute_shortest_path(
    adjacency: dict[str, list[tuple[str, float]]],
    source: str,
    destination: str,
) -> tuple[list[str], float] | None:
    """Compute the minimum-cost path from source to destination using Dijkstra's algorithm."""
    if source == destination:
        return [source], 0.0
    distances: dict[str, float] = {source: 0.0}
    previous: dict[str, str] = {}
    heap: list[tuple[float, str]] = [(0.0, source)]
    visited: set[str] = set()

    while heap:
        curr_dist, node = heapq.heappop(heap)
        if node in visited:
            continue
        visited.add(node)
        if node == destination:
            path = [destination]
            cur = destination
            while cur in previous:
                cur = previous[cur]
                path.append(cur)
            path.reverse()
            return path, curr_dist
        for neighbor, weight in adjacency.get(node, []):
            if neighbor in visited or weight <= 0:
                continue
            new_dist = curr_dist + weight
            if new_dist < distances.get(neighbor, float("inf")):
                distances[neighbor] = new_dist
                previous[neighbor] = node
                heapq.heappush(heap, (new_dist, neighbor))
    return None

def compute_message_checksum(message_data: dict[str, Any]) -> str:
    """Compute SHA-256 hex digest over canonical origin message fields."""
    canonical_bytes = canonicalize_message_fields(message_data)
    return hashlib.sha256(canonical_bytes).hexdigest()
```

---

## 11. Results & Screenshots [CO1-PO5]

### A. Automated Test Suite Results (`pytest`)

Command executed in the workspace virtual environment after all fixes:

```text
.\.venv\Scripts\python.exe -m pytest backend/tests -q
20 passed, 1 warning in 47.03s
```

| Test Module | Verified Networking & Security Capabilities |
|---|---|
| `backend/tests/test_phase1_setup.py` | Independent PID isolation, unique TCP/UDP ports, separate SQLite DBs (`peer_a.db`, `peer_b.db`, `peer_c.db`), graceful shutdown |
| `backend/tests/test_phase2_tcp.py` | 4-byte `!I` framing, fragmented TCP stream reassembly, malformed/oversized frame rejection, concurrent connections |
| `backend/tests/test_phase3_discovery.py` | Mutual UDP discovery, missed-heartbeat tolerance, `OFFLINE` detection after timeout, peer recovery |
| `backend/tests/test_phase4_direct_messaging.py` | Direct `PEER_A → PEER_C` delivery, `DELIVERED` ACK, UUID deduplication, tampered checksum / expired TTL / max-hop rejection |
| `backend/tests/test_phase5_routing.py` | Weighted Dijkstra routing, `PEER_A → PEER_B → PEER_C` multi-hop relay (`hop_count = 2`), reverse-path ACK |
| `backend/tests/test_phase6_store_and_forward.py` | Offline destination queuing, `STORED` ACK, SQLite WAL persistence across relay restart, priority (`HIGH`) flush |
| `backend/tests/test_phase7_security.py` | Strict TLS 1.3 handshake (`TLSv1_3` min/max), rogue CA rejection, certificate `CN` spoofing rejection, plaintext client rejection, SHA-256 tamper rejection |
| `backend/tests/test_phase8_recovery.py` | Alternate path recovery when relay fails, full partition queue preservation |
| `backend/tests/test_phase9_dashboard_api.py` | FastAPI peer control endpoints, link toggle APIs, `/api/metrics`, `/ws/events` streaming |
| `backend/tests/test_phase10_frontend_serving.py` | Production React SPA served at `/`, dynamic LAN URL exposure in `/api/health` |
| `backend/tests/test_phase11_integration.py` | Complete end-to-end 3-process P2P scenario executed through live Dashboard API |

### B. Measured Live Overlay Benchmark (`scripts/run_evaluation.py`)

Executed across three live independent TLS 1.3 peer subprocesses (`heartbeat_interval_sec=0.5`, `peer_timeout_sec=1.6`):

| Evaluation Metric | Measured Result (Local Windows 11 Overlay) |
|---|---|
| **Direct 1-Hop Delivery Latency (`PEER_A → PEER_C`, 6 msgs)** | `6.44 ms` to `15.46 ms` (mean **`8.58 ms`**) |
| **Multi-Hop 2-Hop Delivery Latency (`PEER_A → PEER_B → PEER_C`, 5 msgs)** | `15.10 ms` to `24.75 ms` (mean **`17.60 ms`**) |
| **Store-and-Forward Reconnect Flush Time (2 offline msgs)** | `12.09 ms` and `29.21 ms` (mean **`20.65 ms`**; total hold+delivery `3437.85 ms` & `3778.21 ms`) |
| **Route Recalculation Time (`LINK_DISABLED` alternate online path)** | **`0.00 ms`** (immediate Dijkstra failover) |
| **Full Node Restart Outage Recovery (`stop` → `start`)** | **`6623.13 ms`** |
| **End-to-End Delivery Success Rate** | **`100.0%`** (`13 / 13` messages delivered) |
| **Duplicate Processing Count** | **`0`** duplicate deliveries |

### C. Web Dashboard & Dedicated Peer Chat Verification

End-to-end browser verification on `http://127.0.0.1:8000/` confirmed `0` console errors and `0` failed HTTP responses (`>= 400`), delivering bidirectional TLS 1.3 chat messages between Laptop (`Peer A` / `Peer B`) and Mobile (`Peer C`) stations (`13.69 ms` Peer A → Peer C direct; `12.04 ms` Peer C → Peer A `SOS High` reply):

![MeshSOS Light-Themed Emergency Overlay Command & Peer Chat Stations Dashboard](./screenshots/meshsos_light_dashboard.png)

*Figure 1: Redesigned light-themed MeshSOS Dashboard (`Plus Jakarta Sans` + `JetBrains Mono`) showing `Operational` peer status, dedicated Peer A & Peer B laptop stations, copyable Wi-Fi LAN link for Peer C's mobile browser station (`http://10.149.114.187:8000/?peer=PEER_C`), and the 5-stage Guided Live Demonstration tracker.*

---

## 12. Modifications / Changes Requested & Implementation Updates [CO1-PO7]

1. **Windows Socket Reliability (`SO_EXCLUSIVEADDRUSE` & `SIO_UDP_CONNRESET`):**
   - *Issue Observed:* On Windows, `SO_REUSEADDR` permitted duplicate socket binds, causing peers to go `OFFLINE` unexpectedly during messaging; additionally, sending UDP packets to an offline peer raised `WSAECONNRESET` (ICMP Port Unreachable) on Windows `ProactorEventLoop`, terminating asyncio datagram listeners.
   - *Fix Implemented:* Enforced `socket.SO_EXCLUSIVEADDRUSE` on `win32` TCP/UDP/HTTP control binds and cleared `SIO_UDP_CONNRESET` (`0x9800000C`) via `ctypes.windll.ws2_32.WSAIoctl`.
2. **Dashboard Control-Plane Pooling (`httpx.AsyncClient`):**
   - *Issue Observed:* Instantiating a fresh `httpx.AsyncClient()` per control request repeatedly parsed the Windows root certificate store inside the FastAPI event loop, causing >5s telemetry stalls under chat polling.
   - *Fix Implemented:* Reused a loop-local `httpx.AsyncClient(verify=False, ...)` connection pool in `PeerProcessManager._get_http_client()` with clean shutdown via `aclose()`.
3. **Frontend Redesign, Dedicated Peer Chat Stations & Guided Demo (`frontend-design`):**
   - *Change Requested:* Transition from dark telemetry cards to an aesthetic, clean, minimal light theme with dedicated chat rooms so two tabs operate on the laptop (`Peer A`, `Peer B`) and one on a mobile phone (`Peer C`), reading only that peer's own SQLite database.
   - *Update Implemented:* Styled CSS variables (`#f8fafc` canvas, `#ffffff` cards, `Plus Jakarta Sans` & `JetBrains Mono` typography), created dedicated `?peer=PEER_A|B|C` views, added QR/LAN URL sharing for the mobile phone, and built the 5-step Guided Live Demonstration checklist.
4. **Ethical Transparency & Accurate Scope Reporting [PO7]:**
   - Avoided misrepresenting the local loopback overlay as physical hardware mesh networking or offline Bluetooth/Wi-Fi Direct; documented test scopes explicitly across UI labels, `docs/testing.md`, and this report.

---

## 13. Learning Outcome [CO1-PO11]

1. Implemented a production-grade asynchronous TCP/UDP overlay engine in Python (`asyncio`), mastering byte-stream framing, socket options across OS kernels (`win32` vs POSIX), and non-blocking event-driven I/O.
2. Configured X.509 certificate hierarchies and strict mutual TLS 1.3 authentication (`CERT_REQUIRED`) paired with canonical SHA-256 digests, experiencing firsthand how cryptographic identity verification prevents spoofing and MITM attacks.
3. Built a self-healing distributed routing and SQLite WAL store-and-forward pipeline from first principles—handling link outages, split-brain tolerance, reverse-route ACKs, and UUID deduplication.
4. Practiced full-stack diagnostics (profiling FastAPI SSL context overhead, automated pytest suites across 11 phases, live latency benchmarking, and headless browser E2E verification), strengthening life-long debugging and modern engineering skills.

---

## 14. COs and POs / PSO Mapped Through the Application

**CNS-AAT1 maps primarily to `CO1` and `CO4` (with applied design/tool integration spanning `CO2` and `CO3`).**

### Course Outcomes (Computer Networks — `24AM5PCCNS`)

| CO | Course Outcome Statement |
|---|---|
| **CO1** | Apply the appropriate networking concepts and techniques for building networking applications, ensuring the quality and security of the data during transmission. |
| **CO2** | Analyze various key networking mechanisms required to achieve efficient and secure communication across the Internetwork. |
| **CO3** | Design and build efficient networks for the given requirements with appropriate addressing schemes and simulation tools. |
| **CO4** | Engage in independent/collaborative learning and make the presentation of the applications built along with documentation of the same. |

### Programme Outcomes (`PO1`–`PO11`), Knowledge Profiles (`WK`), and PSOs

- **PO1 (Engineering Knowledge):** Apply networking sockets, TCP/UDP, addressing, ports, TLS 1.3, and SHA-256 (`WK1`–`WK4`).
- **PO2 (Problem Analysis):** Analyze tradeoffs between UDP heartbeats vs TCP streams, flooding vs Dijkstra routing, and hop-by-hop TLS vs end-to-end digests (`WK1`–`WK4`).
- **PO3 (Design/Development of Solutions):** Design two-layer MeshSOS emergency overlay with multi-hop store-and-forward resilience (`WK5`).
- **PO4 (Conduct Investigations of Complex Problems):** Design and interpret `run_evaluation.py` latency, recovery, and 20-test automated fault-injection experiments (`WK8`).
- **PO5 (Engineering Tool Usage):** Apply Python `asyncio`, `ssl`, SQLite WAL, FastAPI, React, React Flow, Recharts, `pytest`, and Wireshark (`WK2`, `WK6`).
- **PO6 (The Engineer and The World):** Design resilient disaster-response communication supporting community public safety (`WK1`, `WK5`, `WK7`).
- **PO7 (Ethics):** Uphold ethical engineering honesty by distinguishing application-layer overlay tests from physical mesh claims and preventing spoofing/tampering (`WK9`).
- **PO8 (Individual & Collaborative Teamwork):** Divide engine, persistence/API, frontend, and verification milestones cleanly across team members.
- **PO9 (Communication):** Author clean technical documentation (`architecture.md`, `protocol.md`, `CNS-AAT1` report) and structured live demonstration flows.
- **PO10 (Project Management & Finance):** Track deliverables through an 11-phase schedule/Gantt milestone plan using open-source tools (zero licensing cost).
- **PO11 (Life-Long Learning):** Adapt quickly across Windows kernel socket semantics (`SO_EXCLUSIVEADDRUSE`, `WSAIoctl`), TLS 1.3 debugging, and React 18 UI design (`WK8`).
- **PSOs:** `PSO1`: Software Systems · `PSO2`: Recommendation System · `PSO3`: Data-Driven System.

### COs–POs/PSOs Mapping Table — Computer Networks [`24AM5PCCNS`]

| COs | PO1 | PO2 | PO3 | PO4 | PO5 | PO6 | PO7 | PO8 | PO9 | PO10 | PO11 | PSO1 | PSO2 | PSO3 |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **WKs** | **4** | **4** | **5** | — | **6** | **7** | **9** | — | — | — | **8** | **2** | — | — |
| **CO1** | 3 | — | 2 | — | 2 | 2 | 1 | — | — | — | 3 | 2 | — | — |
| **CO2** | — | 2 | — | — | — | — | — | — | — | — | — | — | — | — |
| **CO3** | — | 2 | 3 | — | 3 | 2 | 1 | — | — | — | 3 | 2 | — | — |
| **CO4** | — | — | — | — | — | — | — | 3 | 3 | — | — | — | — | — |

**Application Justification:** MeshSOS satisfies `CO1` (3→`PO1`, `PO11`; 2→`PO3`, `PO5`, `PO6`, `PSO1`) by combining custom TCP framing, UDP heartbeats, TLS 1.3 mTLS, and SHA-256 digests into a resilient software system; addresses `CO2`/`CO3` through Dijkstra routing, fault injection, and Wireshark-inspectable loopback topologies; and fulfills `CO4` (3→`PO8`, `PO9`) through modular team execution, live dashboard demonstration, and structured reporting.

---

## 15. Sustainable Development Goals (SDG) Mapped with Justification [PO6]

| Mapped SDG | Title | Justification of Mapping to MeshSOS |
|---|---|---|
| **SDG 9** | **Industry, Innovation, and Infrastructure** | Builds resilient, decentralized communication infrastructure (`Target 9.1`) that continues routing critical messages around failed relay links through automated multi-hop failover and persistent SQLite store-and-forward queues without costly proprietary servers. |
| **SDG 11** | **Sustainable Cities and Communities** | Directly strengthens urban and community emergency preparedness (`Target 11.5` — reducing disaster disruption) by enabling priority (`HIGH`) first-responder alerts, audit trails, and mobile browser coordination dashboards on everyday consumer hardware. |
| **SDG 16** | **Peace, Justice, and Strong Institutions** | Safeguards trustworthy emergency institutions and communication integrity (`Target 16.6`) using strict mutual TLS 1.3 certificate identity verification and immutable SHA-256 checksums to block impersonation and message tampering. |
