"""Logical overlay network graph tracking peer availability and logical link states."""

from __future__ import annotations

import threading
from dataclasses import dataclass

from app.config.peer_config import KnownPeerConfig


@dataclass
class LogicalLink:
    """Undirected logical link between two peers."""

    peer_a: str
    peer_b: str
    enabled: bool = True
    cost: float = 1.0

    @property
    def key(self) -> tuple[str, str]:
        return (self.peer_a, self.peer_b) if self.peer_a <= self.peer_b else (self.peer_b, self.peer_a)


class NetworkGraph:
    """Maintains logical links and peer availability for shortest-path routing."""

    def __init__(self, local_peer_id: str, known_peers: list[KnownPeerConfig]) -> None:
        self.local_peer_id = local_peer_id
        self._lock = threading.RLock()
        self._node_online: dict[str, bool] = {local_peer_id: True}
        self._links: dict[tuple[str, str], LogicalLink] = {}

        all_peer_ids = [local_peer_id] + [kp.peer_id for kp in known_peers]
        for kp in known_peers:
            self._node_online[kp.peer_id] = False
            self.set_link(local_peer_id, kp.peer_id, enabled=kp.link_enabled, cost=kp.link_cost)

        # Initialize logical full mesh links among other known peers (e.g., B <-> C)
        for i in range(len(all_peer_ids)):
            for j in range(i + 1, len(all_peer_ids)):
                u, v = all_peer_ids[i], all_peer_ids[j]
                key = self._edge_key(u, v)
                if key not in self._links:
                    self._links[key] = LogicalLink(peer_a=key[0], peer_b=key[1], enabled=True, cost=1.0)

    @staticmethod
    def _edge_key(u: str, v: str) -> tuple[str, str]:
        return (u, v) if u <= v else (v, u)

    def set_node_status(self, peer_id: str, is_online: bool) -> bool:
        """Update node availability. Returns True if state changed."""
        with self._lock:
            prev = self._node_online.get(peer_id)
            self._node_online[peer_id] = is_online
            return prev != is_online

    def is_node_online(self, peer_id: str) -> bool:
        with self._lock:
            return self._node_online.get(peer_id, False)

    def set_link(self, peer_a: str, peer_b: str, enabled: bool, cost: float | None = None) -> bool:
        """Create or update a logical link's enabled state and cost. Returns True if changed."""
        if peer_a == peer_b:
            return False
        key = self._edge_key(peer_a, peer_b)
        with self._lock:
            existing = self._links.get(key)
            if existing is None:
                self._links[key] = LogicalLink(
                    peer_a=key[0],
                    peer_b=key[1],
                    enabled=enabled,
                    cost=cost if cost is not None else 1.0,
                )
                return True
            changed = (existing.enabled != enabled) or (cost is not None and existing.cost != cost)
            existing.enabled = enabled
            if cost is not None:
                existing.cost = cost
            return changed

    def get_link(self, peer_a: str, peer_b: str) -> LogicalLink | None:
        with self._lock:
            link = self._links.get(self._edge_key(peer_a, peer_b))
            if link is None:
                return None
            return LogicalLink(link.peer_a, link.peer_b, link.enabled, link.cost)

    def list_links(self) -> list[dict]:
        with self._lock:
            return [
                {
                    "source": link.peer_a,
                    "target": link.peer_b,
                    "enabled": link.enabled,
                    "cost": link.cost,
                    "active": (
                        link.enabled
                        and self._node_online.get(link.peer_a, False)
                        and self._node_online.get(link.peer_b, False)
                    ),
                }
                for link in sorted(self._links.values(), key=lambda l: l.key)
            ]

    def active_adjacency(self) -> dict[str, dict[str, float]]:
        """Build adjacency dict containing only ONLINE nodes and enabled links."""
        with self._lock:
            adj: dict[str, dict[str, float]] = {
                pid: {} for pid, online in self._node_online.items() if online
            }
            for link in self._links.values():
                if not link.enabled:
                    continue
                if self._node_online.get(link.peer_a, False) and self._node_online.get(link.peer_b, False):
                    adj.setdefault(link.peer_a, {})[link.peer_b] = link.cost
                    adj.setdefault(link.peer_b, {})[link.peer_a] = link.cost
            return adj
