"""Phase 8 acceptance tests: failure detection, route recalculation, recovery timing, and partition safety."""

from __future__ import annotations

import asyncio
from pathlib import Path

from app.main import PeerNode
from tests.test_phase3_discovery import _build_three_peer_configs, _wait_until


def test_alternate_route_recovery_when_relay_fails(tmp_path: Path) -> None:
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

            # Force route A -> B -> C by giving A-C a higher cost initially (cost 5.0)
            node_a.set_logical_link("PEER_A", "PEER_C", enabled=True, cost=5.0)
            node_b.set_logical_link("PEER_A", "PEER_C", enabled=True, cost=5.0)
            node_c.set_logical_link("PEER_A", "PEER_C", enabled=True, cost=5.0)

            route_initial = node_a.routing_table.get_route("PEER_C")
            assert route_initial is not None
            assert route_initial.path == ["PEER_A", "PEER_B", "PEER_C"]

            # Stop B -> heartbeat timeout detects B OFFLINE -> A recalculates route directly to C
            await node_b.stop()
            await _wait_until(
                lambda: node_a.registry.get("PEER_B").status == "OFFLINE"
                and (node_a.routing_table.get_route("PEER_C") is not None)
                and node_a.routing_table.get_route("PEER_C").path == ["PEER_A", "PEER_C"]
            )

            # Deliver message through recovered direct route
            sent = await node_a.message_manager.send_message(
                destination_id="PEER_C",
                payload="Recovered route A->C message",
            )
            assert sent["status"] == "DELIVERED"

            # Verify ROUTE_RECOVERED event and timing were recorded
            events_a = node_a.db.list_events(limit=50)
            assert any(e["event_type"] == "ROUTE_RECOVERED" for e in events_a)
            assert len(node_a.routing_table.recovery_events) >= 1
        finally:
            await node_a.stop()
            await node_b.stop()
            await node_c.stop()

    asyncio.run(scenario())


def test_partitioned_network_preserves_pending_until_link_enabled(tmp_path: Path) -> None:
    async def scenario() -> None:
        configs = _build_three_peer_configs(tmp_path)
        node_a = PeerNode(configs["PEER_A"], pid_dir=tmp_path)
        node_c = PeerNode(configs["PEER_C"], pid_dir=tmp_path)

        # B is offline AND A-C direct link is disabled -> no route exists
        await node_a.start()
        await node_c.start()
        try:
            await _wait_until(lambda: "PEER_C" in node_a.registry.online_peer_ids())
            node_a.set_logical_link("PEER_A", "PEER_C", enabled=False)
            node_c.set_logical_link("PEER_A", "PEER_C", enabled=False)

            assert node_a.routing_table.get_route("PEER_C") is None

            sent = await node_a.message_manager.send_message(
                destination_id="PEER_C",
                payload="Partitioned pending message",
            )
            msg_id = sent["message_id"]
            assert sent["status"] == "STORED"
            assert node_a.message_manager.pending_queue.count() == 1

            # Wait briefly and verify it does NOT falsely claim delivery while partitioned
            await asyncio.sleep(0.3)
            assert (node_a.message_manager.repo.get_message(msg_id) or {}).get("status") == "STORED"

            # Enable A-C link -> route recovers and pending message automatically delivers
            node_a.set_logical_link("PEER_A", "PEER_C", enabled=True)
            node_c.set_logical_link("PEER_A", "PEER_C", enabled=True)
            await _wait_until(
                lambda: (node_a.message_manager.repo.get_message(msg_id) or {}).get("status")
                == "DELIVERED"
            )
            assert node_a.message_manager.pending_queue.count() == 0
        finally:
            await node_a.stop()
            await node_c.stop()

    asyncio.run(scenario())
