"""Helpers to construct application-level delivery and storage acknowledgements."""

from __future__ import annotations

from typing import Any

from app.messaging.message_model import AcknowledgementMessage, AckType, MeshMessage


def build_ack(
    msg: MeshMessage,
    ack_type: AckType,
    origin_peer_id: str,
    hop_path: list[str] | None = None,
    details: dict[str, Any] | None = None,
) -> AcknowledgementMessage:
    """Create an AcknowledgementMessage addressed back to the original sender."""
    trace = list(hop_path if hop_path is not None else msg.route_trace)
    if origin_peer_id not in trace:
        trace.append(origin_peer_id)
    reverse_route = list(reversed(trace))
    return AcknowledgementMessage(
        message_id=msg.message_id,
        ack_type=ack_type,
        origin_peer_id=origin_peer_id,
        target_peer_id=msg.sender_id,
        hop_path=trace,
        reverse_route=reverse_route,
        details=details or {},
    )
