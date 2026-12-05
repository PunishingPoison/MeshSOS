"""Routing table computation, next-hop lookup, and route history tracking."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass

from app.monitoring.event_logger import log_event
from app.routing.dijkstra import compute_all_shortest_paths, compute_shortest_path
from app.routing.network_graph import NetworkGraph
from app.storage.database import DatabaseManager, utc_now_iso


@dataclass
class RouteEntry:
    destination_id: str
    next_hop: str
    path: list[str]
    cost: float


class RoutingTable:
    """Maintains shortest-path routes from the local peer and records route changes."""

    def __init__(
        self,
        local_peer_id: str,
        graph: NetworkGraph,
        db: DatabaseManager,
        logger: logging.Logger,
    ) -> None:
        self.local_peer_id = local_peer_id
        self.graph = graph
        self.db = db
        self.logger = logger
        self._lock = threading.RLock()
        self._routes: dict[str, RouteEntry] = {}
        self.route_history: list[dict] = []
        self._route_disrupted_at: dict[str, float] = {}
        self.recovery_events: list[dict] = []

    def recalculate(self, reason: str = "TOPOLOGY_UPDATE") -> dict[str, RouteEntry]:
        """Recompute all shortest paths using Dijkstra and log any changes."""
        with self._lock:
            adj = self.graph.active_adjacency()
            computed = compute_all_shortest_paths(adj, self.local_peer_id)

            new_routes: dict[str, RouteEntry] = {}
            for dest, (path, cost) in computed.items():
                if len(path) >= 2:
                    new_routes[dest] = RouteEntry(
                        destination_id=dest,
                        next_hop=path[1],
                        path=path,
                        cost=cost,
                    )

            all_dests = set(self._routes.keys()) | set(new_routes.keys())
            now_mono = time.monotonic()
            for dest in sorted(all_dests):
                old_entry = self._routes.get(dest)
                new_entry = new_routes.get(dest)
                old_path = old_entry.path if old_entry else None
                new_path = new_entry.path if new_entry else None
                if old_path != new_path:
                    change_record = {
                        "timestamp": utc_now_iso(),
                        "destination_id": dest,
                        "old_path": old_path,
                        "new_path": new_path,
                        "reason": reason,
                    }
                    self.route_history.append(change_record)
                    if len(self.route_history) > 200:
                        self.route_history = self.route_history[-200:]
                    self.db.record_event(
                        peer_id=self.local_peer_id,
                        event_type="ROUTE_CHANGED",
                        details=change_record,
                    )
                    log_event(
                        self.logger,
                        event_type="ROUTE_CHANGED",
                        message=f"Route to {dest} updated: {old_path} -> {new_path} ({reason})",
                        details=change_record,
                    )

                    if old_path is not None and new_path is None:
                        self._route_disrupted_at[dest] = now_mono
                    elif new_path is not None and (
                        dest in self._route_disrupted_at
                        or (old_path is not None and reason.startswith(("PEER_OFFLINE", "LINK_DISABLED")))
                    ):
                        start_t = self._route_disrupted_at.pop(dest, now_mono)
                        recovery_ms = round(max(0.0, (now_mono - start_t) * 1000.0), 2)
                        rec_event = {
                            "timestamp": utc_now_iso(),
                            "destination_id": dest,
                            "old_path": old_path,
                            "recovered_path": new_path,
                            "recovery_time_ms": recovery_ms,
                            "reason": reason,
                        }
                        self.recovery_events.append(rec_event)
                        self.db.record_event(
                            peer_id=self.local_peer_id,
                            event_type="ROUTE_RECOVERED",
                            details=rec_event,
                        )
                        log_event(
                            self.logger,
                            event_type="ROUTE_RECOVERED",
                            message=f"Recovered route to {dest}: {new_path} in {recovery_ms}ms",
                            details=rec_event,
                        )

            self._routes = new_routes
            return dict(self._routes)

    def get_route(self, destination_id: str) -> RouteEntry | None:
        with self._lock:
            return self._routes.get(destination_id)

    def get_next_hop(self, destination_id: str) -> str | None:
        with self._lock:
            entry = self._routes.get(destination_id)
            return entry.next_hop if entry is not None else None

    def get_path_from(self, source_id: str, destination_id: str) -> list[str] | None:
        """Compute shortest path from an arbitrary online node using the current graph."""
        adj = self.graph.active_adjacency()
        res = compute_shortest_path(adj, source_id, destination_id)
        return res[0] if res is not None else None

    def list_routes(self) -> list[dict]:
        with self._lock:
            return [
                {
                    "source_id": self.local_peer_id,
                    "destination_id": r.destination_id,
                    "next_hop": r.next_hop,
                    "path": r.path,
                    "cost": r.cost,
                }
                for r in sorted(self._routes.values(), key=lambda x: x.destination_id)
            ]
