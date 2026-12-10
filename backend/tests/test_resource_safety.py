"""Step 3 tests: resource allocation, supplier switching/splitting, and safety gate."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.agents.hazard import create_simulated_flood
from app.agents.resource import (
    allocate_resources,
    compute_vehicle_position,
    release_stock,
    reserve_stock,
)
from app.agents.safety import verify_plan
from app.models import GraphEdge, GraphNode, Hazard, Order, Plan, Supplier, Vehicle

DATA_DIR = Path(__file__).resolve().parents[1] / "app" / "data"


def _load_fixture_data() -> (
    tuple[dict[str, GraphNode], list[GraphEdge], list[Supplier], list[Vehicle]]
):
    raw_graph = json.loads((DATA_DIR / "graph.json").read_text(encoding="utf-8"))
    nodes = {item["id"]: GraphNode(**item) for item in raw_graph["nodes"]}
    edges = [GraphEdge(**item) for item in raw_graph["edges"]]
    raw_sup = json.loads((DATA_DIR / "suppliers.json").read_text(encoding="utf-8"))
    suppliers = [Supplier(**item) for item in raw_sup]
    raw_veh = json.loads((DATA_DIR / "vehicles.json").read_text(encoding="utf-8"))
    vehicles = [Vehicle(**item) for item in raw_veh]
    return nodes, edges, suppliers, vehicles


def test_supplier_choice_and_cutoff_switching() -> None:
    """When the closest supplier is cut off, allocation switches to the next fastest safe one."""
    nodes, edges, suppliers, vehicles = _load_fixture_data()
    order = Order(
        id="ord_1",
        message="Need water and food at Charminar shelter",
        node="charminar",
        items={"water": 20, "food": 15},
        people=35,
        urgency="high",
    )

    first = allocate_resources(order, suppliers, vehicles, nodes, edges)
    assert first.found is True
    assert first.supplier_ids == ["sup_begum"]
    assert first.split_order is False

    # Cut off Begum Bazaar Depot -> switches to Gudimalkapur or Rajendranagar
    for supplier in suppliers:
        if supplier.id == "sup_begum":
            supplier.active = False

    switched = allocate_resources(order, suppliers, vehicles, nodes, edges)
    assert switched.found is True
    assert switched.supplier_ids != ["sup_begum"]
    assert switched.supplier_ids[0] in {"sup_gudimalkapur", "sup_rajendranagar"}


def test_split_supplier_and_stock_reservation_lifecycle() -> None:
    """Orders exceeding one supplier's stock split across multiple safe suppliers."""
    nodes, edges, suppliers, vehicles = _load_fixture_data()
    # Reduce stock so no single supplier has 100 medical kits, but two combined do
    for supplier in suppliers:
        supplier.stock["medical"] = 60

    order = Order(
        id="ord_split",
        message="Need 100 medical kits at Koti Medical Hub",
        node="koti",
        items={"medical": 100},
        people=100,
        vulnerable=True,
        urgency="high",
    )

    alloc = allocate_resources(order, suppliers, vehicles, nodes, edges)
    assert alloc.found is True
    assert alloc.split_order is True
    assert len(alloc.supplier_ids) == 2

    sup_map = {s.id: s for s in suppliers}
    before_total = sum(s.stock["medical"] for s in suppliers)
    assert reserve_stock(sup_map, alloc.reserved_by_supplier) is True
    after_reserve_total = sum(s.stock["medical"] for s in suppliers)
    assert after_reserve_total == before_total - 100

    release_stock(sup_map, alloc.reserved_by_supplier)
    assert sum(s.stock["medical"] for s in suppliers) == before_total


def test_safety_gate_rejects_bad_plans_with_specific_reasons() -> None:
    """Safety gate catches blocked edges, unreserved stock, overcapacity, stale hazards, no-ok."""
    nodes, edges, suppliers, vehicles = _load_fixture_data()
    sup_map = {s.id: s for s in suppliers}
    veh_map = {v.id: v for v in vehicles}
    now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)

    order = Order(
        id="ord_safe",
        message="Need 40 water packs at Malakpet",
        node="malakpet",
        items={"water": 40},
        people=40,
        urgency="high",
    )

    # 1. Blocked edge rejection
    flood_z3 = create_simulated_flood("haz_z3", "Z3", nodes, edges)
    flood_z3.observed_at = (now - timedelta(minutes=5)).isoformat()
    bad_route_plan = Plan(
        id="plan_12",
        order_id=order.id,
        supplier_ids=["sup_begum"],
        vehicle_id="veh_01",
        route=["kachiguda", "chaderghat_north", "chaderghat_south", "malakpet"],
        eta_minutes=18,
    )
    res_blocked = verify_plan(
        bad_route_plan,
        order,
        sup_map,
        veh_map,
        edges,
        [flood_z3],
        stock_reserved=True,
        now=now,
    )
    assert res_blocked.approved is False
    assert "blocked_edge" in res_blocked.failed_checks
    assert "Z3" in (res_blocked.reason or "")

    # 2. Unreserved stock + vehicle capacity exceeded
    safe_plan = Plan(
        id="plan_13",
        order_id=order.id,
        supplier_ids=["sup_uppal"],
        vehicle_id="veh_04",  # capacity 60
        route=["begum_bazaar", "afzalgunj", "osmania_hospital"],
        eta_minutes=15,
    )
    large_order = order.model_copy(update={"items": {"water": 90}})
    res_cap = verify_plan(
        safe_plan,
        large_order,
        sup_map,
        veh_map,
        edges,
        [],
        stock_reserved=False,
        now=now,
    )
    assert res_cap.approved is False
    assert "stock_not_reserved" in res_cap.failed_checks
    assert "vehicle_capacity" in res_cap.failed_checks

    # 3. Stale hazard (>30 min) and missing human approval before dispatch
    stale_hazard = Hazard(
        id="haz_old",
        blocked_edges=["e01"],
        observed_at=(now - timedelta(minutes=40)).isoformat(),
    )
    res_stale = verify_plan(
        safe_plan,
        order,
        sup_map,
        veh_map,
        edges,
        [stale_hazard],
        stock_reserved=True,
        human_approved=False,
        require_human_approval=True,
        now=now,
    )
    assert res_stale.approved is False
    assert "stale_hazard_data" in res_stale.failed_checks
    assert "human_approval_required" in res_stale.failed_checks

    # 4. Passing check when all preconditions and human approval hold
    fresh_hazard = Hazard(
        id="haz_fresh",
        blocked_edges=["e01"],
        observed_at=(now - timedelta(minutes=5)).isoformat(),
    )
    res_ok = verify_plan(
        safe_plan,
        order,
        sup_map,
        veh_map,
        edges,
        [fresh_hazard],
        stock_reserved=True,
        human_approved=True,
        require_human_approval=True,
        now=now,
    )
    assert res_ok.approved is True


def test_vehicle_position_calculated_on_read() -> None:
    """Vehicle progress along route advances deterministically from departed_at."""
    _, edges, _, vehicles = _load_fixture_data()
    now = datetime(2026, 12, 10, 12, 10, tzinfo=UTC)
    veh = vehicles[0].model_copy(
        update={
            "status": "en_route",
            "route": ["kachiguda", "chaderghat_north", "chaderghat_south", "malakpet"],
            "departed_at": (now - timedelta(minutes=6)).isoformat(),
        }
    )
    node_id, pct = compute_vehicle_position(veh, edges, now=now)
    assert node_id == "chaderghat_north"
    assert 0 < pct < 100

    next_node, next_pct = compute_vehicle_position(veh, edges, now=now + timedelta(minutes=2))
    assert next_node == "chaderghat_south"
    assert next_pct > pct

    arrived_node, arrived_pct = compute_vehicle_position(
        veh, edges, now=now + timedelta(minutes=30)
    )
    assert arrived_node == "malakpet"
    assert arrived_pct == 100
