"""Phase 6 acceptance tests: durable store-and-forward delivery and relay restart persistence."""

from __future__ import annotations

import asyncio
from pathlib import Path

from app.main import PeerNode
from tests.test_phase3_discovery import _build_three_peer_configs, _wait_until


def test_store_and_forward_when_destination_offline_and_after_relay_restart(tmp_path: Path) -> None:
    async def scenario() -> None:
        configs = _build_three_peer_configs(tmp_path)
        node_a = PeerNode(configs["PEER_A"], pid_dir=tmp_path)
        node_b = PeerNode(configs["PEER_B"], pid_dir=tmp_path)
        node_c = PeerNode(configs["PEER_C"], pid_dir=tmp_path)

        # Start A and B while C is offline
        await node_a.start()
        await node_b.start()
        try:
            await _wait_until(
                lambda: "PEER_B" in node_a.registry.online_peer_ids()
                and "PEER_A" in node_b.registry.online_peer_ids()
            )
            # Disable direct A-C logical link so A sends to C via B
            node_a.set_logical_link("PEER_A", "PEER_C", enabled=False)
            node_b.set_logical_link("PEER_A", "PEER_C", enabled=False)

            sent = await node_a.message_manager.send_message(
                destination_id="PEER_C",
                payload="Store-and-forward emergency packet",
                priority="HIGH",
            )
            msg_id = sent["message_id"]

            # B must have committed it to pending_messages and returned STORED to A
            assert sent["status"] == "STORED"
            assert node_b.message_manager.pending_queue.count() == 1
            b_stored = node_b.message_manager.repo.get_message(msg_id)
            assert b_stored is not None and b_stored["status"] == "STORED"

            # Restart relay B to verify SQLite pending queue survives process restart
            await node_b.stop()
            node_b = PeerNode(configs["PEER_B"], pid_dir=tmp_path)
            node_b.set_logical_link("PEER_A", "PEER_C", enabled=False)
            await node_b.start()
            assert node_b.message_manager.pending_queue.count() == 1

            # Now bring C online; B must detect C, forward the pending message, and confirm DELIVERED to A
            await node_c.start()
            await _wait_until(
                lambda: (node_a.message_manager.repo.get_message(msg_id) or {}).get("status")
                == "DELIVERED",
                timeout_sec=6.0,
            )

            assert node_b.message_manager.pending_queue.count() == 0
            c_msg = node_c.message_manager.repo.get_message(msg_id)
            assert c_msg is not None
            assert c_msg["status"] == "DELIVERED"
            assert c_msg["payload"] == "Store-and-forward emergency packet"

            b_events = [e["event_type"] for e in node_b.db.list_events(limit=50)]
            assert "PENDING_MESSAGE_FLUSHED" in b_events
        finally:
            await node_a.stop()
            await node_b.stop()
            await node_c.stop()

    asyncio.run(scenario())
