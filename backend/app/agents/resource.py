"""Resource agent: reserves stock, switches or splits suppliers, and tracks vehicles."""

from datetime import UTC, datetime

from pydantic import BaseModel, Field

from app.agents.router import RouteResult, find_safe_route
from app.models import GraphEdge, GraphNode, Order, Supplier, Vehicle


class AllocationResult(BaseModel):
    """Candidate allocation linking supplier(s), vehicle, route, and reserved stock."""

    found: bool
    supplier_ids: list[str] = Field(default_factory=list)
    reserved_by_supplier: dict[str, dict[str, int]] = Field(default_factory=dict)
    vehicle_id: str = ""
    route: list[str] = Field(default_factory=list)
    eta_minutes: int = 0
    split_order: bool = False
    reason: str | None = None


def list_active_suppliers(suppliers: list[Supplier]) -> list[Supplier]:
    """Return active suppliers."""
    return [supplier for supplier in suppliers if supplier.active]


def total_order_units(items: dict[str, int]) -> int:
    """Return total requested item count (at least 1 unit)."""
    return max(1, sum(max(0, qty) for qty in items.values()))


def _has_full_stock(supplier: Supplier, items: dict[str, int]) -> bool:
    """Check whether one supplier can fulfill every item in the order."""
    return all(supplier.stock.get(item, 0) >= qty for item, qty in items.items() if qty > 0)


def _combine_routes(legs: list[RouteResult]) -> tuple[list[str], int]:
    """Merge consecutive RouteResult paths without duplicating junction nodes."""
    combined_path: list[str] = []
    total_minutes = 0
    for leg in legs:
        total_minutes += leg.travel_minutes
        if not combined_path:
            combined_path.extend(leg.path)
        elif leg.path:
            combined_path.extend(leg.path[1:])
    return combined_path, total_minutes


def _best_vehicle_for_pickup(
    first_pickup_node: str,
    required_capacity: int,
    vehicles: list[Vehicle],
    nodes: dict[str, GraphNode],
    edges: list[GraphEdge],
    blocked_edges: set[str],
) -> tuple[Vehicle, RouteResult] | None:
    """Pick the fastest idle vehicle with sufficient capacity and a safe route to pickup."""
    candidates: list[tuple[int, str, Vehicle, RouteResult]] = []
    for vehicle in vehicles:
        if vehicle.status != "idle" or vehicle.capacity < required_capacity:
            continue
        leg = find_safe_route(vehicle.node, first_pickup_node, nodes, edges, blocked_edges)
        if leg.found:
            candidates.append((leg.travel_minutes, vehicle.id, vehicle, leg))
    if not candidates:
        return None
    candidates.sort(key=lambda entry: (entry[0], entry[1]))
    _, _, chosen_vehicle, chosen_leg = candidates[0]
    return chosen_vehicle, chosen_leg


def allocate_resources(
    order: Order,
    suppliers: list[Supplier],
    vehicles: list[Vehicle],
    nodes: dict[str, GraphNode],
    edges: list[GraphEdge],
    blocked_edges: set[str] | None = None,
) -> AllocationResult:
    """Select fastest safe supplier (or split suppliers) and an idle vehicle for an order."""
    blocked = blocked_edges or set()
    needed_items = {k: v for k, v in order.items.items() if v > 0}
    if not needed_items:
        needed_items = {"water": 10}
    required_capacity = total_order_units(needed_items)

    eligible_vehicles = [
        v for v in vehicles if v.status == "idle" and v.capacity >= required_capacity
    ]
    if not eligible_vehicles:
        return AllocationResult(
            found=False,
            reason=f"No idle vehicle with capacity >= {required_capacity}",
        )

    single = _try_single_supplier(
        order.node,
        needed_items,
        required_capacity,
        suppliers,
        vehicles,
        nodes,
        edges,
        blocked,
    )
    if single is not None:
        return single

    return _try_split_suppliers(
        order.node,
        needed_items,
        required_capacity,
        suppliers,
        vehicles,
        nodes,
        edges,
        blocked,
    )


def _try_single_supplier(
    dest_node: str,
    needed_items: dict[str, int],
    required_capacity: int,
    suppliers: list[Supplier],
    vehicles: list[Vehicle],
    nodes: dict[str, GraphNode],
    edges: list[GraphEdge],
    blocked: set[str],
) -> AllocationResult | None:
    """Find best single supplier with stock, safe route, and reachable idle vehicle."""
    ranked: list[tuple[int, int, str, Supplier, Vehicle, list[str], int]] = []
    for supplier in list_active_suppliers(suppliers):
        if not _has_full_stock(supplier, needed_items):
            continue
        sup_to_dest = find_safe_route(supplier.node, dest_node, nodes, edges, blocked)
        if not sup_to_dest.found:
            continue
        vehicle_pick = _best_vehicle_for_pickup(
            supplier.node, required_capacity, vehicles, nodes, edges, blocked
        )
        if vehicle_pick is None:
            continue
        vehicle, veh_to_sup = vehicle_pick
        path, travel_minutes = _combine_routes([veh_to_sup, sup_to_dest])
        primary_score = supplier.prep_minutes + sup_to_dest.travel_minutes
        total_eta = supplier.prep_minutes + travel_minutes
        ranked.append((primary_score, total_eta, supplier.id, supplier, vehicle, path, total_eta))

    if not ranked:
        return None
    ranked.sort(key=lambda item: (item[0], item[1], item[2]))
    _, _, _, chosen_sup, chosen_veh, full_path, total_eta = ranked[0]
    return AllocationResult(
        found=True,
        supplier_ids=[chosen_sup.id],
        reserved_by_supplier={chosen_sup.id: dict(needed_items)},
        vehicle_id=chosen_veh.id,
        route=full_path,
        eta_minutes=total_eta,
        split_order=False,
    )


def _try_split_suppliers(
    dest_node: str,
    needed_items: dict[str, int],
    required_capacity: int,
    suppliers: list[Supplier],
    vehicles: list[Vehicle],
    nodes: dict[str, GraphNode],
    edges: list[GraphEdge],
    blocked: set[str],
) -> AllocationResult:
    """Split order across fastest reachable suppliers when one supplier lacks full stock."""
    remaining = dict(needed_items)
    reachable: list[tuple[int, Supplier, RouteResult]] = []
    for supplier in list_active_suppliers(suppliers):
        leg = find_safe_route(supplier.node, dest_node, nodes, edges, blocked)
        if leg.found:
            reachable.append((supplier.prep_minutes + leg.travel_minutes, supplier, leg))
    reachable.sort(key=lambda item: (item[0], item[1].id))

    chosen_suppliers: list[Supplier] = []
    reserved: dict[str, dict[str, int]] = {}
    for _, supplier, _ in reachable:
        taken: dict[str, int] = {}
        for item, qty in list(remaining.items()):
            if qty <= 0:
                continue
            avail = supplier.stock.get(item, 0)
            if avail > 0:
                take = min(avail, qty)
                taken[item] = take
                remaining[item] -= take
        if taken:
            chosen_suppliers.append(supplier)
            reserved[supplier.id] = taken
        if all(qty <= 0 for qty in remaining.values()):
            break

    if any(qty > 0 for qty in remaining.values()) or not chosen_suppliers:
        return AllocationResult(
            found=False,
            reason="Insufficient reachable supplier stock to fulfill order",
        )

    vehicle_pick = _best_vehicle_for_pickup(
        chosen_suppliers[0].node, required_capacity, vehicles, nodes, edges, blocked
    )
    if vehicle_pick is None:
        return AllocationResult(
            found=False,
            reason="No safe route for an idle vehicle to reach suppliers",
        )

    vehicle, veh_leg = vehicle_pick
    legs: list[RouteResult] = [veh_leg]
    for idx in range(len(chosen_suppliers) - 1):
        hop = find_safe_route(
            chosen_suppliers[idx].node, chosen_suppliers[idx + 1].node, nodes, edges, blocked
        )
        if not hop.found:
            return AllocationResult(
                found=False,
                reason="Cannot connect split suppliers with a safe route",
            )
        legs.append(hop)

    final_leg = find_safe_route(chosen_suppliers[-1].node, dest_node, nodes, edges, blocked)
    if not final_leg.found:
        return AllocationResult(found=False, reason="No safe route from supplier to destination")
    legs.append(final_leg)

    full_path, travel_minutes = _combine_routes(legs)
    prep_minutes = max(s.prep_minutes for s in chosen_suppliers)
    return AllocationResult(
        found=True,
        supplier_ids=[s.id for s in chosen_suppliers],
        reserved_by_supplier=reserved,
        vehicle_id=vehicle.id,
        route=full_path,
        eta_minutes=prep_minutes + travel_minutes,
        split_order=len(chosen_suppliers) > 1,
    )


def reserve_stock(
    suppliers: dict[str, Supplier],
    allocations: dict[str, dict[str, int]],
) -> bool:
    """Atomically reserve allocated quantities; return False if any supplier is short."""
    for sup_id, items in allocations.items():
        supplier = suppliers.get(sup_id)
        if supplier is None or not supplier.active:
            return False
        for item, qty in items.items():
            if supplier.stock.get(item, 0) < qty:
                return False

    for sup_id, items in allocations.items():
        supplier = suppliers[sup_id]
        for item, qty in items.items():
            supplier.stock[item] = supplier.stock.get(item, 0) - qty
    return True


def release_stock(
    suppliers: dict[str, Supplier],
    allocations: dict[str, dict[str, int]],
) -> None:
    """Restore previously reserved quantities back into supplier stock."""
    for sup_id, items in allocations.items():
        supplier = suppliers.get(sup_id)
        if supplier is None:
            continue
        for item, qty in items.items():
            supplier.stock[item] = supplier.stock.get(item, 0) + qty


def compute_vehicle_position(
    vehicle: Vehicle,
    edges: list[GraphEdge],
    now: datetime | None = None,
) -> tuple[str, int]:
    """Compute current vehicle node and percent progress from departed_at without a loop."""
    if vehicle.status == "idle" or not vehicle.departed_at or len(vehicle.route) < 2:
        return vehicle.node, 0

    departed = datetime.fromisoformat(vehicle.departed_at.replace("Z", "+00:00"))
    if departed.tzinfo is None:
        departed = departed.replace(tzinfo=UTC)
    ref_time = now or datetime.now(UTC)
    elapsed_minutes = max(0.0, (ref_time - departed).total_seconds() / 60.0)

    edge_minutes: dict[tuple[str, str], int] = {}
    for edge in edges:
        edge_minutes[(edge.from_node, edge.to_node)] = edge.travel_minutes
        edge_minutes[(edge.to_node, edge.from_node)] = edge.travel_minutes

    cumulative = 0.0
    total_duration = 0
    leg_durations: list[int] = []
    for idx in range(len(vehicle.route) - 1):
        dur = edge_minutes.get((vehicle.route[idx], vehicle.route[idx + 1]), 3)
        leg_durations.append(dur)
        total_duration += dur

    if total_duration <= 0 or elapsed_minutes >= total_duration:
        return vehicle.route[-1], 100

    for idx, dur in enumerate(leg_durations):
        if elapsed_minutes < cumulative + dur:
            pct = int(round((elapsed_minutes / total_duration) * 100))
            return vehicle.route[idx], pct
        cumulative += dur

    return vehicle.route[-1], 100
