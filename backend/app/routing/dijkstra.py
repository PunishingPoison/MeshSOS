"""Dijkstra's shortest-path algorithm for MeshSOS overlay routing."""

from __future__ import annotations

import heapq


def compute_shortest_path(
    adjacency: dict[str, dict[str, float]],
    source: str,
    destination: str,
) -> tuple[list[str], float] | None:
    """Compute the lowest-cost path from source to destination using Dijkstra's algorithm.

    Returns (path_list, total_cost) or None if no valid path exists.
    """
    if source == destination:
        return ([source], 0.0)
    if source not in adjacency:
        return None

    distances: dict[str, float] = {source: 0.0}
    previous: dict[str, str] = {}
    heap: list[tuple[float, str, list[str]]] = [(0.0, source, [source])]
    visited: set[str] = set()

    while heap:
        dist, node, path = heapq.heappop(heap)
        if node in visited:
            continue
        visited.add(node)

        if node == destination:
            return (path, dist)

        for neighbor, weight in sorted(adjacency.get(node, {}).items()):
            if neighbor in visited or weight <= 0:
                continue
            new_dist = dist + weight
            best = distances.get(neighbor)
            new_path = path + [neighbor]
            if best is None or new_dist < best:
                distances[neighbor] = new_dist
                previous[neighbor] = node
                heapq.heappush(heap, (new_dist, neighbor, new_path))

    return None


def compute_all_shortest_paths(
    adjacency: dict[str, dict[str, float]],
    source: str,
) -> dict[str, tuple[list[str], float]]:
    """Compute shortest paths from source to all reachable destinations."""
    results: dict[str, tuple[list[str], float]] = {}
    for target in sorted(adjacency.keys()):
        if target == source:
            continue
        path_info = compute_shortest_path(adjacency, source, target)
        if path_info is not None:
            results[target] = path_info
    return results
