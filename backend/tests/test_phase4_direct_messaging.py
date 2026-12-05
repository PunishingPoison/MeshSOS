"""Phase 4 acceptance tests: direct messaging, persistence, ACKs, deduplication, and validation."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.main import PeerNode
from app.messaging.message_model import MeshMessage, MessagePriority
from tests.test_phase3_discovery import _build_three_peer_configs, _wait_until


def test_direct_messaging_a_to_c_and_persistence(tmp_path: Path) -> None:
    async def scenario() -> None:
        configs = _build_three_peer_configs(tmp_path)
        node_a = PeerNode(configs["PEER_A"], pid_dir=tmp_path)
        node_c = PeerNode(configs["PEER_C"], pid_dir=tmp_path)

        await node_a.start()
        await node_c.start()
        try:
            await _wait_until(lambda: "PEER_C" in node_a.registry.online_peer_ids())

            result = await node_a.message_manager.send_message(
                destination_id="PEER_C",
                payload="SOS medical supplies needed at sector 4",
                priority=MessagePriority.HIGH,
            )

            assert result["status"] == "DELIVERED"
            assert result["sender_id"] == "PEER_A"
            assert result["destination_id"] == "PEER_C"
            assert result["priority"] == "HIGH"

            c_msg = node_c.message_manager.repo.get_message(result["message_id"])
            assert c_msg is not None
            assert c_msg["status"] == "DELIVERED"
            assert c_msg["payload"] == "SOS medical supplies needed at sector 4"

            a_events = [e["event_type"] for e in result["events"]]
            assert "MESSAGE_CREATED" in a_events
            assert "MESSAGE_SENT" in a_events
            assert "ACK_DELIVERED_RECEIVED" in a_events
        finally:
            await node_a.stop()
            await node_c.stop()

    asyncio.run(scenario())


def test_duplicate_message_suppression_and_validation_rejections(tmp_path: Path) -> None:
    async def scenario() -> None:
        configs = _build_three_peer_configs(tmp_path)
        node_a = PeerNode(configs["PEER_A"], pid_dir=tmp_path)
        node_c = PeerNode(configs["PEER_C"], pid_dir=tmp_path)

        await node_a.start()
        await node_c.start()
        try:
            msg = MeshMessage.create(
                sender_id="PEER_A",
                destination_id="PEER_C",
                payload="Duplicate test payload",
            )
            wire_dict = msg.model_copy(update={"hop_count": 1}).model_dump(mode="json")

            c_info = node_a.registry.get("PEER_C")
            assert c_info is not None

            # 1. First transmission -> DELIVERED
            resp1 = await node_a.connection_manager.send(
                c_info.ip_address, c_info.tcp_port, "DATA", wire_dict
            )
            assert resp1 is not None
            assert resp1.payload["ack_type"] == "DELIVERED"
            assert node_c.message_manager.duplicate_suppressed_count == 0

            # 2. Second transmission of same UUID -> duplicate suppressed
            resp2 = await node_a.connection_manager.send(
                c_info.ip_address, c_info.tcp_port, "DATA", wire_dict
            )
            assert resp2 is not None
            assert resp2.payload["ack_type"] == "DELIVERED"
            assert resp2.payload["details"]["duplicate"] is True
            assert node_c.message_manager.duplicate_suppressed_count == 1

            # 3. Tampered payload -> CHECKSUM_MISMATCH rejected
            tampered = dict(wire_dict, payload="Tampered SOS payload")
            resp3 = await node_a.connection_manager.send(
                c_info.ip_address, c_info.tcp_port, "DATA", tampered
            )
            assert resp3 is not None
            assert resp3.payload["ack_type"] == "FAILED"
            assert resp3.payload["details"]["error_code"] == "CHECKSUM_MISMATCH"

            # 4. Expired message -> MESSAGE_EXPIRED rejected
            past = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat()
            expired_msg = MeshMessage.create(
                sender_id="PEER_A",
                destination_id="PEER_C",
                payload="Expired message",
                expires_at=past,
            )
            resp4 = await node_a.connection_manager.send(
                c_info.ip_address,
                c_info.tcp_port,
                "DATA",
                expired_msg.model_copy(update={"hop_count": 1}).model_dump(mode="json"),
            )
            assert resp4 is not None
            assert resp4.payload["ack_type"] == "FAILED"
            assert resp4.payload["details"]["error_code"] == "MESSAGE_EXPIRED"

            # 5. Exceeded max_hops -> MAX_HOPS_EXCEEDED rejected
            over_hop = msg.model_copy(update={"hop_count": 99}).model_dump(mode="json")
            resp5 = await node_a.connection_manager.send(
                c_info.ip_address, c_info.tcp_port, "DATA", over_hop
            )
            assert resp5 is not None
            assert resp5.payload["ack_type"] == "FAILED"
            assert resp5.payload["details"]["error_code"] == "MAX_HOPS_EXCEEDED"
        finally:
            await node_a.stop()
            await node_c.stop()

    asyncio.run(scenario())
