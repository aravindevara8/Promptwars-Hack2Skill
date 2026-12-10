"""Step 2 tests: Dijkstra routing, flood edge blocking, and Open-Meteo caching."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from app.agents.hazard import (
    WeatherCache,
    active_blocked_edges,
    create_simulated_flood,
    latest_hazard_age_minutes,
)
from app.agents.router import find_safe_route, route_blocked_edge
from app.models import GraphEdge, GraphNode, Hazard

DATA_DIR = Path(__file__).resolve().parents[1] / "app" / "data"


def _load_graph() -> tuple[dict[str, GraphNode], list[GraphEdge]]:
    raw = json.loads((DATA_DIR / "graph.json").read_text(encoding="utf-8"))
    nodes = {item["id"]: GraphNode(**item) for item in raw["nodes"]}
    edges = [GraphEdge(**item) for item in raw["edges"]]
    return nodes, edges


def test_dijkstra_finds_shortest_path_and_reroutes_around_flood() -> None:
    """Blocking Z3 removes Chaderghat/Moosarambagh bridges and forces a safe detour."""
    nodes, edges = _load_graph()

    before = find_safe_route("koti", "malakpet", nodes, edges, blocked_edges=set())
    assert before.found is True
    assert before.path == ["koti", "chaderghat_north", "chaderghat_south", "malakpet"]
    assert before.travel_minutes == 11

    flood = create_simulated_flood("haz_z3", "Z3", nodes, edges, severity="high")
    blocked = active_blocked_edges([flood])
    assert "e39" in blocked
    assert len(flood.polygon) == 4
    assert flood.simulated is True

    after = find_safe_route("koti", "malakpet", nodes, edges, blocked_edges=blocked)
    assert after.found is True
    assert after.travel_minutes > before.travel_minutes
    assert route_blocked_edge(after.path, edges, blocked) is None

    # Disconnected node returns no safe route when all incident edges are blocked
    all_malakpet = {e.id for e in edges if "malakpet" in (e.from_node, e.to_node)}
    isolated = find_safe_route("koti", "malakpet", nodes, edges, blocked_edges=all_malakpet)
    assert isolated.found is False
    assert isolated.reason == "No safe route available around blocked segments"

    # Cross-city route from begum_bazaar to dilsukhnagar reroutes when Z3 floods
    cross_before = find_safe_route(
        "begum_bazaar", "dilsukhnagar", nodes, edges, blocked_edges=set()
    )
    cross_after = find_safe_route(
        "begum_bazaar", "dilsukhnagar", nodes, edges, blocked_edges=blocked
    )
    assert cross_before.found is True
    assert cross_after.found is True
    assert cross_after.travel_minutes > cross_before.travel_minutes
    assert route_blocked_edge(cross_before.path, edges, blocked) is not None
    assert route_blocked_edge(cross_after.path, edges, blocked) is None


def test_same_node_and_unknown_node_routing() -> None:
    """Verify edge cases for zero-hop routes and invalid node IDs."""
    nodes, edges = _load_graph()

    same = find_safe_route("begum_bazaar", "begum_bazaar", nodes, edges)
    assert same.found is True
    assert same.path == ["begum_bazaar"]
    assert same.travel_minutes == 0

    unknown = find_safe_route("begum_bazaar", "nonexistent_node", nodes, edges)
    assert unknown.found is False


def test_hazard_freshness_calculation() -> None:
    """Verify hazard age calculation accurately detects stale (>30 min) observations."""
    now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    fresh = Hazard(
        id="h1",
        blocked_edges=["e39"],
        observed_at=(now - timedelta(minutes=10)).isoformat(),
    )
    stale = Hazard(
        id="h2",
        blocked_edges=["e47"],
        observed_at=(now - timedelta(minutes=45)).isoformat(),
    )

    assert latest_hazard_age_minutes([], now=now) is None
    assert latest_hazard_age_minutes([stale], now=now) == 45.0
    assert latest_hazard_age_minutes([stale, fresh], now=now) == 10.0


def test_weather_cache_uses_ttl_and_falls_back_on_error() -> None:
    """Verify Open-Meteo is called once per TTL window and degrades gracefully on HTTP failure."""
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        if "/v1/forecast" in str(request.url):
            return httpx.Response(
                200,
                json={"current": {"temperature_2m": 28.5, "precipitation": 30.0}},
            )
        return httpx.Response(200, json={"daily": {"river_discharge": [260.0, 210.0, 180.0]}})

    cache = WeatherCache(ttl_seconds=600)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        first = cache.get_weather(client=client)
        second = cache.get_weather(client=client)

    assert call_count == 2  # 1 forecast + 1 flood request on first call only
    assert first.cached is False
    assert first.flood_risk == "high"
    assert first.river_discharge_m3s == 260.0
    assert second.cached is True

    def failing_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    fresh_cache = WeatherCache(ttl_seconds=600)
    with httpx.Client(transport=httpx.MockTransport(failing_handler)) as fail_client:
        fallback = fresh_cache.get_weather(client=fail_client)

    assert fallback.source == "cached_fallback"
    assert fallback.flood_risk == "elevated"
