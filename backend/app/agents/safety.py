"""Safety gate agent: verifies route, stock, vehicle capacity, freshness, and approval."""

from datetime import datetime

from pydantic import BaseModel, Field

from app.agents.hazard import active_blocked_edges, latest_hazard_age_minutes
from app.agents.resource import total_order_units
from app.agents.router import route_blocked_edge
from app.models import GraphEdge, Hazard, Order, Plan, Supplier, Vehicle


class SafetyResult(BaseModel):
    """Result of deterministic safety verification."""

    approved: bool
    reason: str | None = None
    failed_checks: list[str] = Field(default_factory=list)


def _check_route(
    plan: Plan,
    edges: list[GraphEdge],
    hazards: list[Hazard],
    failed: list[str],
    reasons: list[str],
) -> None:
    """Validate that plan route exists and crosses no blocked flood edges."""
    if not plan.route:
        failed.append("route_missing")
        reasons.append(f"plan {plan.id} rejected, route is empty")
        return
    bad_edge = route_blocked_edge(plan.route, edges, active_blocked_edges(hazards))
    if bad_edge is not None:
        failed.append("blocked_edge")
        reasons.append(
            f"plan {plan.id} rejected, segment {bad_edge.label} crosses flood zone {bad_edge.zone}"
        )


def _check_stock(
    plan: Plan,
    suppliers: dict[str, Supplier],
    stock_reserved: bool,
    failed: list[str],
    reasons: list[str],
) -> None:
    """Validate stock reservation and active status of assigned suppliers."""
    if not stock_reserved or not plan.supplier_ids:
        failed.append("stock_not_reserved")
        reasons.append(f"plan {plan.id} rejected, supplier stock is not reserved")
        return
    inactive = [
        sup_id
        for sup_id in plan.supplier_ids
        if sup_id not in suppliers or not suppliers[sup_id].active
    ]
    if inactive:
        failed.append("supplier_inactive")
        reasons.append(f"plan {plan.id} rejected, supplier {', '.join(inactive)} is cut off")


def _check_vehicle(
    plan: Plan,
    order: Order,
    vehicles: dict[str, Vehicle],
    allow_assigned_vehicle: bool,
    failed: list[str],
    reasons: list[str],
) -> None:
    """Validate vehicle availability and carrying capacity."""
    vehicle = vehicles.get(plan.vehicle_id)
    needed_units = total_order_units(order.items)
    if vehicle is None:
        failed.append("vehicle_missing")
        reasons.append(f"plan {plan.id} rejected, vehicle {plan.vehicle_id} not found")
        return
    if not allow_assigned_vehicle and vehicle.status != "idle":
        failed.append("vehicle_busy")
        reasons.append(f"plan {plan.id} rejected, vehicle {vehicle.id} is not idle")
        return
    if vehicle.capacity < needed_units:
        failed.append("vehicle_capacity")
        reasons.append(
            f"plan {plan.id} rejected, vehicle {vehicle.id} capacity {vehicle.capacity} "
            f"below required {needed_units} units"
        )


def _check_freshness(
    plan: Plan,
    hazards: list[Hazard],
    now: datetime | None,
    max_hazard_age_minutes: float,
    failed: list[str],
    reasons: list[str],
) -> None:
    """Reject plans relying on hazard observations older than the freshness limit."""
    hazard_age = latest_hazard_age_minutes(hazards, now=now)
    if hazard_age is not None and hazard_age > max_hazard_age_minutes:
        failed.append("stale_hazard_data")
        reasons.append(
            f"plan {plan.id} rejected, hazard data is {int(hazard_age)} minutes old "
            f"(limit {int(max_hazard_age_minutes)} minutes)"
        )


def verify_plan(
    plan: Plan,
    order: Order,
    suppliers: dict[str, Supplier],
    vehicles: dict[str, Vehicle],
    edges: list[GraphEdge],
    hazards: list[Hazard],
    stock_reserved: bool,
    human_approved: bool = False,
    require_human_approval: bool = False,
    allow_assigned_vehicle: bool = False,
    now: datetime | None = None,
    max_hazard_age_minutes: float = 30.0,
) -> SafetyResult:
    """Verify all mandatory safety preconditions before a plan can proceed."""
    failed: list[str] = []
    reasons: list[str] = []

    _check_route(plan, edges, hazards, failed, reasons)
    _check_stock(plan, suppliers, stock_reserved, failed, reasons)
    _check_vehicle(plan, order, vehicles, allow_assigned_vehicle, failed, reasons)
    _check_freshness(plan, hazards, now, max_hazard_age_minutes, failed, reasons)

    if require_human_approval and not human_approved:
        failed.append("human_approval_required")
        reasons.append(f"plan {plan.id} rejected, human approval required before dispatch")

    if failed:
        return SafetyResult(approved=False, reason="; ".join(reasons), failed_checks=failed)
    return SafetyResult(approved=True)
