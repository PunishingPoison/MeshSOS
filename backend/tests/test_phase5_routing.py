"""Phase 5 acceptance tests: Dijkstra routing, multi-hop forwarding, and reverse ACK delivery."""

from __future__ import annotations

import asyncio
from pathlib import Path

from app.main import PeerNode
from app.routing.dijkstra import compute_shortest_path
from tests.test_phase3_discovery import _build_three_peer_configs, _wait_until


def test_dijkstra_weighted_shortest_path() -> None:
    adj = {
        "PEER_A": {"PEER_B": 1.0, "PEER_C": 5.0},
        "PEER_B": {"PEER_A": 1.0, "PEER_C": 1.0},
        "PEER_C": {"PEER_A": 5.0, "PEER_B": 1.0},
    }
    res = compute_shortest_path(adj, "PEER_A", "PEER_C")
    assert res == (["PEER_A", "PEER_B", "PEER_C"], 2.0)


def test_multihop_forwarding_a_to_c_via_b_and_reverse_ack(tmp_path: Path) -> None:
    async def scenario() -> None:
        configs = _build_three_peer_configs(tmp_path)
        node_a = PeerNode(configs["PEER_A"], pid_dir=tmp_path)
        node_b = PeerNode(configs["PEER_B"], pid_dir=tmp_path)
        node_c = PeerNode(configs["PEER_C"], pid_dir=tmp_path)

        await node_a.start()
        await node_b.start()
        await node_c.start()
        try:
            await _wait_until(
                lambda: node_a.registry.online_peer_ids() == {"PEER_B", "PEER_C"}
                and node_b.registry.online_peer_ids() == {"PEER_A", "PEER_C"}
                and node_c.registry.online_peer_ids() == {"PEER_A", "PEER_B"}
            )

            # Disable direct A-C logical link across all nodes
            for node in (node_a, node_b, node_c):
                node.set_logical_link("PEER_A", "PEER_C", enabled=False)

            route_a_to_c = node_a.routing_table.get_route("PEER_C")
            assert route_a_to_c is not None
            assert route_a_to_c.path == ["PEER_A", "PEER_B", "PEER_C"]
            assert route_a_to_c.next_hop == "PEER_B"

            sent = await node_a.message_manager.send_message(
                destination_id="PEER_C",
                payload="Multi-hop SOS via Peer B",
            )
            msg_id = sent["message_id"]

            # Wait for asynchronous multi-hop forwarding and reverse ACK return to A
            await _wait_until(
                lambda: (node_a.message_manager.repo.get_message(msg_id) or {}).get("status")
                == "DELIVERED"
            )

            a_record = node_a.message_manager.repo.get_message(msg_id)
            b_record = node_b.message_manager.repo.get_message(msg_id)
            c_record = node_c.message_manager.repo.get_message(msg_id)

            assert a_record is not None and a_record["status"] == "DELIVERED"
            assert a_record["hop_count"] == 2
            assert a_record["route_trace"] == ["PEER_A", "PEER_B", "PEER_C"]

            assert b_record is not None and b_record["status"] == "DELIVERED"
            b_event_types = [e["event_type"] for e in b_record["events"]]
            assert "MESSAGE_FORWARDED" in b_event_types
            assert "RELAY_DELIVERY_CONFIRMED" in b_event_types

            assert c_record is not None and c_record["status"] == "DELIVERED"
            assert c_record["hop_count"] == 2
            assert c_record["route_trace"] == ["PEER_A", "PEER_B", "PEER_C"]
        finally:
            await node_a.stop()
            await node_b.stop()
            await node_c.stop()

    asyncio.run(scenario())
