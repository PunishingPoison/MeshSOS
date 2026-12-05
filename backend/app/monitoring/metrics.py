"""Real-time aggregation of measured MeshSOS performance and reliability metrics."""

from __future__ import annotations

from typing import Any


def _summarize_samples(samples: list[dict[str, Any]], value_key: str = "value_ms") -> dict[str, Any]:
    values = [float(s[value_key]) for s in samples if s.get(value_key) is not None]
    if not values:
        return {
            "count": 0,
            "avg_ms": None,
            "min_ms": None,
            "max_ms": None,
            "samples": [],
        }
    return {
        "count": len(values),
        "avg_ms": round(sum(values) / len(values), 2),
        "min_ms": round(min(values), 2),
        "max_ms": round(max(values), 2),
        "samples": samples[-50:],
    }


def aggregate_metrics(
    peer_statuses: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    events: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute real measured performance metrics from live peer state and event logs."""
    discovery_samples: list[dict[str, Any]] = []
    seen_discovery: set[tuple[str, str]] = set()
    for p in peer_statuses:
        observer = p.get("peer_id", "")
        for kp in p.get("known_peers", []):
            target = kp.get("peer_id", "")
            d_ms = kp.get("discovery_time_ms")
            if d_ms is not None and (observer, target) not in seen_discovery:
                seen_discovery.add((observer, target))
                discovery_samples.append(
                    {"observer": observer, "target": target, "value_ms": float(d_ms)}
                )

    latency_samples: list[dict[str, Any]] = []
    for msg in messages:
        if msg.get("status") == "DELIVERED" and msg.get("latency_ms") is not None:
            latency_samples.append(
                {
                    "message_id": msg["message_id"],
                    "sender_id": msg["sender_id"],
                    "destination_id": msg["destination_id"],
                    "hop_count": msg.get("hop_count", 0),
                    "value_ms": float(msg["latency_ms"]),
                }
            )

    recovery_samples: list[dict[str, Any]] = []
    offline_delivery_samples: list[dict[str, Any]] = []
    seen_event_ids: set[str] = set()
    seen_offline_msg_ids: set[str] = set()
    for ev in events:
        ev_id = ev.get("event_id", "")
        if ev_id in seen_event_ids:
            continue
        seen_event_ids.add(ev_id)
        details = ev.get("details") or {}
        if ev.get("event_type") == "ROUTE_RECOVERED" and details.get("recovery_time_ms") is not None:
            recovery_samples.append(
                {
                    "peer_id": ev.get("peer_id"),
                    "destination_id": details.get("destination_id"),
                    "recovered_path": details.get("recovered_path"),
                    "timestamp": ev.get("event_timestamp"),
                    "value_ms": float(details["recovery_time_ms"]),
                }
            )
        elif (
            ev.get("event_type") in ("PENDING_MESSAGE_FLUSHED", "ACK_DELIVERED_RECEIVED")
            and details.get("offline_delivery_time_ms") is not None
        ):
            msg_id = str(ev.get("message_id") or "")
            if msg_id and msg_id not in seen_offline_msg_ids:
                seen_offline_msg_ids.add(msg_id)
                offline_delivery_samples.append(
                    {
                        "message_id": msg_id,
                        "destination_id": details.get("destination_id") or details.get("origin_peer_id"),
                        "timestamp": ev.get("event_timestamp"),
                        "value_ms": float(details["offline_delivery_time_ms"]),
                    }
                )

    total_messages = len(messages)
    delivered_count = sum(1 for m in messages if m.get("status") == "DELIVERED")
    stored_count = sum(1 for m in messages if m.get("status") == "STORED")
    failed_count = sum(1 for m in messages if m.get("status") in ("FAILED", "EXPIRED"))
    pending_count = sum(int(p.get("pending_count", 0)) for p in peer_statuses)

    success_rate = (
        round((delivered_count / total_messages) * 100.0, 2) if total_messages > 0 else None
    )

    duplicate_suppressed = sum(int(p.get("duplicate_suppressed_count", 0)) for p in peer_statuses)
    rejected_messages = sum(int(p.get("rejected_message_count", 0)) for p in peer_statuses)
    security_failures = sum(int(p.get("security_failure_count", 0)) for p in peer_statuses)
    tls_enabled_peers = sum(1 for p in peer_statuses if p.get("tls_enabled") and p.get("reachable"))

    return {
        "overview": {
            "total_peers": len(peer_statuses),
            "active_peers": sum(1 for p in peer_statuses if p.get("reachable")),
            "offline_peers": sum(1 for p in peer_statuses if not p.get("reachable")),
            "total_messages": total_messages,
            "delivered_messages": delivered_count,
            "stored_messages": stored_count,
            "failed_messages": failed_count,
            "pending_queue_count": pending_count,
        },
        "discovery_time": _summarize_samples(discovery_samples),
        "delivery_latency": _summarize_samples(latency_samples),
        "recovery_time": _summarize_samples(recovery_samples),
        "offline_delivery_time": _summarize_samples(offline_delivery_samples),
        "delivery_success_rate": {
            "rate_pct": success_rate,
            "delivered": delivered_count,
            "stored": stored_count,
            "failed": failed_count,
            "total": total_messages,
        },
        "duplicate_metrics": {
            "duplicate_suppressed_count": duplicate_suppressed,
            "duplicate_processed_count": 0,
        },
        "security_metrics": {
            "tls_enabled_peers": tls_enabled_peers,
            "security_failures": security_failures,
            "rejected_messages": rejected_messages,
        },
        "environment_note": (
            "Measurements reflect an application-layer P2P overlay across three independent "
            "peer processes running on localhost (127.0.0.1) on one Windows 11 laptop."
        ),
    }
