"""Planner agent: ranks orders by priority and explains trade-offs."""

import json

from app.agents.resource import AllocationResult
from app.gemini import GeminiService, PlannerAIOutput, sanitize_ai_text
from app.models import Order, Supplier

PLANNER_SYSTEM_PROMPT = (
    "You are the emergency logistics planner explainer. Given deterministic route, ETA, "
    "supplier, and queue data, write a concise 2-sentence plain-English explanation of why "
    "this plan was selected and which lower-priority orders wait (or that none wait). "
    "Never invent numbers or facts not in the JSON. Do not use em dashes."
)


def priority_score(order: Order, wait_minutes: int = 0) -> int:
    """Calculate deterministic priority score: urgency + vulnerability + wait time."""
    urgency_points = {"high": 30, "medium": 20, "low": 10}[order.urgency]
    vulnerable_points = 5 if order.vulnerable else 0
    wait_points = max(0, wait_minutes) // 10
    return urgency_points + vulnerable_points + wait_points


def build_tradeoff_explanation(
    order: Order,
    allocation: AllocationResult,
    suppliers: dict[str, Supplier],
    waiting_orders: list[Order],
    previous_route: list[str] | None = None,
) -> str:
    """Build deterministic trade-off explanation showing why this plan was selected."""
    sup_names = [
        suppliers[sid].name if sid in suppliers else sid for sid in allocation.supplier_ids
    ]
    sup_text = " + ".join(sup_names)
    parts = [
        f"Selected {sup_text} with vehicle {allocation.vehicle_id} "
        f"(ETA {allocation.eta_minutes} min, priority score {order.priority_score}).",
    ]
    if allocation.split_order:
        parts.append("Order was split across multiple suppliers due to single-depot stock limits.")
    if previous_route and previous_route != allocation.route:
        parts.append(
            f"Re-routed around flood hazards: previous {len(previous_route)}-hop path "
            f"replaced by safe {len(allocation.route)}-hop path."
        )
    if waiting_orders:
        lowest = waiting_orders[-1]
        parts.append(
            f"{len(waiting_orders)} lower-priority order(s) wait "
            f"(e.g. {lowest.id} at {lowest.node}, score {lowest.priority_score})."
        )
    else:
        parts.append("No other orders are delayed by this allocation.")
    return " ".join(parts)


def explain_plan(
    order: Order,
    allocation: AllocationResult,
    suppliers: dict[str, Supplier],
    waiting_orders: list[Order],
    previous_route: list[str] | None = None,
    gemini: GeminiService | None = None,
    ai_disabled: bool = False,
) -> tuple[str, bool]:
    """Generate plan trade-off explanation using Gemini when enabled, or deterministic text."""
    fallback = build_tradeoff_explanation(
        order=order,
        allocation=allocation,
        suppliers=suppliers,
        waiting_orders=waiting_orders,
        previous_route=previous_route,
    )
    if ai_disabled or gemini is None or not gemini.is_configured():
        return fallback, False

    payload = json.dumps(
        {
            "order_id": order.id,
            "destination": order.node,
            "priority_score": order.priority_score,
            "urgency": order.urgency,
            "vulnerable": order.vulnerable,
            "suppliers": [
                suppliers[sid].name if sid in suppliers else sid
                for sid in allocation.supplier_ids
            ],
            "vehicle_id": allocation.vehicle_id,
            "eta_minutes": allocation.eta_minutes,
            "split_order": allocation.split_order,
            "rerouted_from_hops": len(previous_route) if previous_route else 0,
            "new_route_hops": len(allocation.route),
            "waiting_orders": [
                {"id": w.id, "node": w.node, "score": w.priority_score}
                for w in waiting_orders[:3]
            ],
        }
    )
    ai_result = gemini.generate_structured(
        model=gemini.settings.gemini_planner_model,
        system_prompt=PLANNER_SYSTEM_PROMPT,
        user_payload=payload,
        schema=PlannerAIOutput,
        task_label="planner",
    )
    if ai_result is None:
        return fallback, False
    return sanitize_ai_text(ai_result.explanation), True
