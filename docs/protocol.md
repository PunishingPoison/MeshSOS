# MeshSOS Wire Protocol Specification

## 1. TCP Length-Prefixed Framing

Every TCP frame uses a 4-byte unsigned integer header in network byte order (`!I`) followed by UTF-8 JSON bytes (`MAX_FRAME_SIZE = 1,048,576` bytes):

```text
+-------------------+-----------------------------------+
| 4-byte length (!I)| UTF-8 JSON WireEnvelope payload   |
+-------------------+-----------------------------------+
```

### `WireEnvelope`

```json
{
  "msg_type": "DATA | ACK | HOP_ACCEPTED | LINK_CONTROL | PING",
  "sender_peer_id": "PEER_A",
  "payload": { ... }
}
```

In TLS 1.3 mutual-authentication mode (`tls_enabled: true`), the server verifies that the authenticated client certificate Common Name (`CN`) matches `WireEnvelope.sender_peer_id`.

## 2. Application Message Schema (`DATA` Payload)

| Field | Type | Description |
|---|---|---|
| `message_id` | UUID string | Unique message identifier preserved across all hops |
| `protocol_version` | string | `"1.0"` |
| `sender_id` | string | Original sender peer ID |
| `destination_id` | string | Intended destination peer ID |
| `created_at` | ISO-8601 UTC | Creation timestamp |
| `expires_at` | ISO-8601 UTC / null | Optional TTL expiry timestamp |
| `priority` | `"NORMAL" \| "HIGH"` | Queue scheduling priority |
| `payload` | string | Application message text |
| `hop_count` | integer | Current hop count (incremented per hop) |
| `max_hops` | integer | Maximum permitted forwarding hops |
| `previous_hop` | string / null | Immediate forwarding peer |
| `checksum` | 64-char hex | SHA-256 over canonical JSON of origin fields |
| `route_trace` | list[string] | Ordered peer IDs traversed |

### Integrity Digest Calculation

Canonical JSON (`sort_keys=True`, `separators=(",", ":")`) is computed over:
`message_id`, `protocol_version`, `sender_id`, `destination_id`, `created_at`, `expires_at`, `priority`, and `payload`. Because `hop_count`, `previous_hop`, and `route_trace` are excluded, every intermediate relay and final destination validates the original end-to-end SHA-256 digest without re-signing.

## 3. Message Status Lifecycle

`CREATED` → `SENT` → `FORWARDED` / `STORED` → `DELIVERED` (or `EXPIRED` / `FAILED`).

- **`STORED`**: A relay has committed the message to `messages` and `pending_messages` in SQLite before returning a `STORED` acknowledgement.
- **`DELIVERED`**: The final destination validated, deduplicated, and persisted the message to its SQLite database.

## 4. Acknowledgements (`ACK` Payload)

`AcknowledgementMessage` contains `ack_id`, `message_id`, `ack_type` (`STORED` | `DELIVERED` | `FAILED`), `origin_peer_id`, `target_peer_id`, `hop_path`, `reverse_route`, `timestamp`, and `details` (including `latency_ms` and `offline_delivery_time_ms` when applicable). Acknowledgements are routed asynchronously back along `reverse_route` (or Dijkstra fallback) and queued for retry if a reverse peer is temporarily unreachable.

## 5. UDP Discovery & Heartbeat Datagrams

`UdpDiscoveryPacket` JSON fields:
`packet_type` (`DISCOVERY` | `HEARTBEAT`), `peer_id`, `ip_address`, `tcp_port`, `udp_port`, `protocol_version`, `timestamp`, `certificate_identity`, `certificate_fingerprint`.
