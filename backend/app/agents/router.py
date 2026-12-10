"""Router agent: computes safe routes over the Musi road graph using Dijkstra."""

import heapq

from pydantic import BaseModel, Field

from app.models import GraphEdge, GraphNode


class RouteResult(BaseModel):
    """Result of a shortest safe path query."""

    found: bool
    path: list[str] = Field(default_factory=list)
    edge_ids: list[str] = Field(default_factory=list)
    travel_minutes: int = 0
    distance_km: float = 0.0
    reason: str | None = None


def build_adjacency(
    nodes: dict[str, GraphNode],
    edges: list[GraphEdge],
    blocked_edges: set[str],
) -> dict[str, list[tuple[str, GraphEdge]]]:
    """Build undirected adjacency list excluding blocked road edges."""
    adjacency: dict[str, list[tuple[str, GraphEdge]]] = {node_id: [] for node_id in nodes}
    for edge in edges:
        if edge.id in blocked_edges:
            continue
        if edge.from_node in adjacency and edge.to_node in adjacency:
            adjacency[edge.from_node].append((edge.to_node, edge))
            adjacency[edge.to_node].append((edge.from_node, edge))
    return adjacency


def find_safe_route(
    start_node: str,
    end_node: str,
    nodes: dict[str, GraphNode],
    edges: list[GraphEdge],
    blocked_edges: set[str] | None = None,
) -> RouteResult:
    """Find fastest safe path between two nodes using Dijkstra on travel_minutes."""
    if start_node not in nodes or end_node not in nodes:
        return RouteResult(found=False, reason="Unknown start or destination node")

    if start_node == end_node:
        return RouteResult(found=True, path=[start_node])

    blocked = blocked_edges or set()
    adjacency = build_adjacency(nodes, edges, blocked)

    # Heap entries: (total_minutes, total_km, current_node)
    heap: list[tuple[int, float, str]] = [(0, 0.0, start_node)]
    best_cost: dict[str, tuple[int, float]] = {start_node: (0, 0.0)}
    previous: dict[str, tuple[str, GraphEdge]] = {}

    while heap:
        minutes, dist_km, current = heapq.heappop(heap)
        if current == end_node:
            return _reconstruct_route(start_node, end_node, previous, minutes, dist_km)

        recorded = best_cost.get(current)
        if recorded is not None and (minutes, dist_km) > recorded:
            continue

        for neighbor, edge in adjacency.get(current, []):
            next_cost = (minutes + edge.travel_minutes, round(dist_km + edge.distance_km, 2))
            if neighbor not in best_cost or next_cost < best_cost[neighbor]:
                best_cost[neighbor] = next_cost
                previous[neighbor] = (current, edge)
                heapq.heappush(heap, (next_cost[0], next_cost[1], neighbor))

    return RouteResult(found=False, reason="No safe route available around blocked segments")


def _reconstruct_route(
    start_node: str,
    end_node: str,
    previous: dict[str, tuple[str, GraphEdge]],
    total_minutes: int,
    total_km: float,
) -> RouteResult:
    """Reconstruct node and edge lists from Dijkstra predecessor map."""
    path: list[str] = [end_node]
    edge_ids: list[str] = []
    cursor = end_node
    while cursor != start_node:
        prev_node, edge = previous[cursor]
        path.append(prev_node)
        edge_ids.append(edge.id)
        cursor = prev_node
    path.reverse()
    edge_ids.reverse()
    return RouteResult(
        found=True,
        path=path,
        edge_ids=edge_ids,
        travel_minutes=total_minutes,
        distance_km=total_km,
    )


def route_blocked_edge(
    route: list[str],
    edges: list[GraphEdge],
    blocked_edges: set[str],
) -> GraphEdge | None:
    """Return the first blocked edge encountered along a node path, or None."""
    if len(route) < 2 or not blocked_edges:
        return None
    edge_lookup: dict[tuple[str, str], GraphEdge] = {}
    for edge in edges:
        edge_lookup[(edge.from_node, edge.to_node)] = edge
        edge_lookup[(edge.to_node, edge.from_node)] = edge

    for idx in range(len(route) - 1):
        edge = edge_lookup.get((route[idx], route[idx + 1]))
        if edge is not None and edge.id in blocked_edges:
            return edge
    return None
