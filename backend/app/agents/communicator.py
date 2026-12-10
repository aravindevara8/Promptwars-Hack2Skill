"""Communicator agent: generates driver and requester messages in EN, HI, or TE."""

import json

from app.gemini import CommunicatorAIOutput, GeminiService, sanitize_ai_text
from app.models import LanguageCode, Order, Plan

COMMS_SYSTEM_PROMPT = (
    "You draft concise emergency logistics messages. Produce JSON with driver_message "
    "(clear English dispatch instructions with vehicle, suppliers, route, ETA) and "
    "requester_message (reassuring update strictly in the requested language: 'en'=English, "
    "'hi'=Hindi, 'te'=Telugu). Do not use em dashes."
)


def template_driver_message(plan: Plan, order: Order) -> str:
    """Return concise driver dispatch instructions."""
    route_text = " -> ".join(plan.route)
    return (
        f"Dispatch {plan.vehicle_id} for {order.id} to {order.node}. "
        f"Suppliers: {', '.join(plan.supplier_ids)}. Safe route: {route_text}. "
        f"ETA: {plan.eta_minutes} min."
    )


def template_requester_message(order_id: str, language: LanguageCode, eta_minutes: int) -> str:
    """Return deterministic status message in English, Hindi, or Telugu."""
    if language == "hi":
        return f"Order {order_id} bheja gaya hai. Anumanit samay: {eta_minutes} min."
    if language == "te":
        return f"Order {order_id} pampinchabadindi. Samayam: {eta_minutes} nimishalu."
    return f"Order {order_id} dispatched. Estimated arrival: {eta_minutes} minutes."


def generate_messages(
    plan: Plan,
    order: Order,
    gemini: GeminiService | None = None,
    ai_disabled: bool = False,
) -> tuple[str, str, bool]:
    """Generate driver and requester messages in one Gemini call, or deterministic templates."""
    fallback_driver = template_driver_message(plan, order)
    fallback_req = template_requester_message(order.id, order.language, plan.eta_minutes)

    if ai_disabled or gemini is None or not gemini.is_configured():
        return fallback_driver, fallback_req, False

    payload = json.dumps(
        {
            "order_id": order.id,
            "destination": order.node,
            "language": order.language,
            "vehicle_id": plan.vehicle_id,
            "suppliers": plan.supplier_ids,
            "route": plan.route,
            "eta_minutes": plan.eta_minutes,
        }
    )
    ai_result = gemini.generate_structured(
        model=gemini.settings.gemini_triage_model,
        system_prompt=COMMS_SYSTEM_PROMPT,
        user_payload=payload,
        schema=CommunicatorAIOutput,
        task_label="communicator",
    )
    if ai_result is None:
        return fallback_driver, fallback_req, False

    return (
        sanitize_ai_text(ai_result.driver_message),
        sanitize_ai_text(ai_result.requester_message),
        True,
    )
