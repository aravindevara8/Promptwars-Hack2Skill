"""Typed incident orchestrator coordinating specialist agents in order."""

from datetime import UTC, datetime

from app.agents.communicator import generate_messages
from app.agents.hazard import (
    WeatherCache,
    WeatherSummary,
    active_blocked_edges,
    create_simulated_flood,
)
from app.agents.planner import explain_plan, priority_score
from app.agents.resource import (
    AllocationResult,
    allocate_resources,
    compute_vehicle_position,
    release_stock,
    reserve_stock,
)
from app.agents.router import route_blocked_edge
from app.agents.safety import verify_plan
from app.agents.triage import triage_request
from app.config import Settings
from app.gemini import GeminiService
from app.models import Event, Hazard, HazardSeverity, Order, Plan, Supplier, Vehicle, utc_now_iso
from app.storage import MemoryStore


class IncidentOrchestrator:
    """Coordinates triage, hazard, resource, router, safety, planner, and comms agents."""

    def __init__(
        self,
        store: MemoryStore,
        settings: Settings,
        gemini: GeminiService | None = None,
    ) -> None:
        """Initialize orchestrator with store, runtime settings, and Gemini wrapper."""
        self.store = store
        self.settings = settings
        self.gemini = gemini or GeminiService(settings)
        self.ai_disabled: bool = settings.disable_ai
        self.weather_cache = WeatherCache(ttl_seconds=settings.weather_cache_seconds)
        self.seed_demo_scenario()

    def seed_demo_scenario(self) -> None:
        """Populate clean simulated demo orders and plans on startup or reset."""
        self.store.reset_seed_state()
        self.store.add_event(
            agent="System",
            action="demo_seeded",
            detail="Loaded 50-node Hyderabad Musi graph, simulated suppliers, and 4 vehicles.",
        )
        self.submit_request(
            message=(
                "Urgent: 35 people including elderly stranded at Malakpet, "
                "need water and medical kits"
            ),
            explicit_node="malakpet",
            use_ai=False,
        )
        self.submit_request(
            message="मदद: चारमीनार शेल्टर में 25 लोगों के लिए पानी और खाना चाहिए",
            explicit_node="charminar",
            use_ai=False,
        )

    def reset_demo(self) -> dict[str, object]:
        """Restore initial simulated demo state."""
        self.seed_demo_scenario()
        return self.get_state()

    def set_ai_disabled(self, disabled: bool) -> bool:
        """Toggle the Disable AI fallback switch."""
        self.ai_disabled = disabled
        mode = "Rule-based fallback active" if disabled else "Gemini AI enabled"
        self.store.add_event(agent="System", action="ai_mode_changed", detail=mode)
        return self.ai_disabled

    def get_weather(self, force_refresh: bool = False) -> WeatherSummary:
        """Return cached Open-Meteo weather and river discharge summary."""
        return self.weather_cache.get_weather(force_refresh=force_refresh)

    def submit_request(
        self,
        message: str,
        explicit_node: str | None = None,
        use_ai: bool = True,
    ) -> tuple[Order, Plan | None]:
        """Run Triage -> Planner/Router/Resource -> SafetyGate pipeline for a new request."""
        order_id = self.store.next_id("order")
        order, used_ai = triage_request(
            order_id=order_id,
            message=message.strip(),
            nodes=self.store.nodes,
            existing_orders=list(self.store.orders.values()),
            explicit_node=explicit_node,
            gemini=self.gemini,
            ai_disabled=self.ai_disabled or not use_ai,
        )
        order.priority_score = priority_score(order, wait_minutes=0)
        self.store.save_order(order)
        self._log_triage_event(order, used_ai)

        if order.duplicate_of is not None:
            order.status = "blocked"
            self.store.save_order(order)
            self.store.add_event(
                agent="Planner",
                action="duplicate_held",
                detail=(
                    f"{order.id} held because active order {order.duplicate_of} "
                    f"covers {order.node}."
                ),
            )
            return order, None

        return order, self._plan_order(order, use_ai=use_ai)

    def _log_triage_event(self, order: Order, used_ai: bool) -> None:
        """Append anonymized triage metadata to the agent event log."""
        mode_tag = "Gemini" if used_ai else "fallback"
        dup_note = f" (duplicate of {order.duplicate_of})" if order.duplicate_of else ""
        self.store.add_event(
            agent="Triage",
            action="order_created",
            detail=(
                f"{order.id} [{order.language}, {mode_tag}] at {order.node}: "
                f"{order.people} people, urgency={order.urgency}, "
                f"score={order.priority_score}{dup_note}."
            ),
        )

    def _plan_order(
        self,
        order: Order,
        previous_route: list[str] | None = None,
        use_ai: bool = True,
    ) -> Plan | None:
        """Attempt up to 2 safety-verified plans for an order, then escalate on failure."""
        excluded_vehicles = {
            p.vehicle_id
            for p in self.store.plans.values()
            if p.status == "awaiting_approval" and p.order_id != order.id and p.vehicle_id
        }
        blocked = active_blocked_edges(list(self.store.hazards.values()))

        for attempt in range(1, 3):
            plan, failed_vehicle = self._attempt_single_plan(
                order=order,
                attempt=attempt,
                excluded_vehicles=excluded_vehicles,
                blocked_edges=blocked,
                previous_route=previous_route,
                use_ai=use_ai,
            )
            if plan is not None:
                return plan
            if failed_vehicle is None:
                break
            excluded_vehicles.add(failed_vehicle)

        order.status = "blocked"
        self.store.save_order(order)
        self.store.add_event(
            agent="Planner",
            action="escalated_to_human",
            detail=f"{order.id} escalated to human coordinator after safety/resource failure.",
        )
        return None

    def _attempt_single_plan(
        self,
        order: Order,
        attempt: int,
        excluded_vehicles: set[str],
        blocked_edges: set[str],
        previous_route: list[str] | None,
        use_ai: bool,
    ) -> tuple[Plan | None, str | None]:
        """Build one candidate plan and pass it through the deterministic safety gate."""
        available_vehicles = [
            v for v in self.store.vehicles.values() if v.id not in excluded_vehicles
        ]
        alloc = allocate_resources(
            order=order,
            suppliers=list(self.store.suppliers.values()),
            vehicles=available_vehicles,
            nodes=self.store.nodes,
            edges=self.store.edges,
            blocked_edges=blocked_edges,
        )
        if not alloc.found:
            self.store.add_event(
                agent="Resource",
                action="allocation_failed",
                detail=f"Attempt {attempt} for {order.id}: {alloc.reason}",
            )
            return None, None

        reserved = reserve_stock(self.store.suppliers, alloc.reserved_by_supplier)
        plan = self._build_proposed_plan(order, alloc, previous_route, use_ai)
        safety = verify_plan(
            plan=plan,
            order=order,
            suppliers=self.store.suppliers,
            vehicles=self.store.vehicles,
            edges=self.store.edges,
            hazards=list(self.store.hazards.values()),
            stock_reserved=reserved,
            human_approved=False,
            require_human_approval=False,
        )
        if safety.approved:
            self._activate_pending_plan(order, plan, alloc.reserved_by_supplier)
            return plan, None

        if reserved:
            release_stock(self.store.suppliers, alloc.reserved_by_supplier)
        plan.status = "rejected"
        plan.rejection_reason = safety.reason
        self.store.save_plan(plan)
        self.store.add_event(
            agent="SafetyGate",
            action="rejected",
            detail=safety.reason or f"{plan.id} rejected",
        )
        return None, alloc.vehicle_id

    def _build_proposed_plan(
        self,
        order: Order,
        alloc: AllocationResult,
        previous_route: list[str] | None,
        use_ai: bool,
    ) -> Plan:
        """Construct a candidate Plan with trade-off explanation."""
        waiting = self._waiting_orders(
            excluding_order_id=order.id,
            max_score=order.priority_score,
        )
        explanation, _ = explain_plan(
            order=order,
            allocation=alloc,
            suppliers=self.store.suppliers,
            waiting_orders=waiting,
            previous_route=previous_route,
            gemini=self.gemini,
            ai_disabled=self.ai_disabled or not use_ai,
        )
        return Plan(
            id=self.store.next_id("plan"),
            order_id=order.id,
            supplier_ids=alloc.supplier_ids,
            vehicle_id=alloc.vehicle_id,
            route=alloc.route,
            eta_minutes=alloc.eta_minutes,
            explanation=explanation,
            status="proposed",
            previous_route=previous_route or [],
        )

    def _activate_pending_plan(
        self,
        order: Order,
        plan: Plan,
        reserved_by_supplier: dict[str, dict[str, int]],
    ) -> None:
        """Persist a verified plan awaiting human approval and log router/safety events."""
        plan.status = "awaiting_approval"
        self.store.plan_reservations[plan.id] = reserved_by_supplier
        self.store.save_plan(plan)
        order.status = "awaiting_approval"
        self.store.save_order(order)
        for sup_id in plan.supplier_ids:
            self.store.save_supplier(self.store.suppliers[sup_id])
        self.store.add_event(
            agent="Router",
            action="route_computed",
            detail=f"{plan.id} for {order.id}: {' -> '.join(plan.route)} ({plan.eta_minutes} min).",
        )
        self.store.add_event(
            agent="SafetyGate",
            action="verified_for_approval",
            detail=f"{plan.id} passed safety checks; awaiting human approval.",
        )

    def add_hazard(
        self,
        zone: str,
        severity: HazardSeverity = "high",
        label: str = "Simulated Musi flood",
    ) -> tuple[Hazard, list[str]]:
        """Add a simulated flood hazard and selectively re-plan affected orders only."""
        hazard = create_simulated_flood(
            hazard_id=self.store.next_id("hazard"),
            zone=zone,
            nodes=self.store.nodes,
            edges=self.store.edges,
            severity=severity,
            label=label,
        )
        self.store.save_hazard(hazard)
        self.store.add_event(
            agent="Hazard",
            action="flood_reported",
            detail=(
                f"{hazard.id} in zone {zone} ({severity}): "
                f"blocked {len(hazard.blocked_edges)} segment(s)."
            ),
        )
        affected_orders = self._replan_affected_orders(
            newly_blocked=set(hazard.blocked_edges),
            cut_supplier_id=None,
        )
        return hazard, affected_orders

    def toggle_supplier_cutoff(self, supplier_id: str) -> tuple[Supplier, list[str]]:
        """Cut off or restore a simulated supplier and re-plan affected orders."""
        if supplier_id not in self.store.suppliers:
            raise KeyError(f"Supplier {supplier_id} not found")

        supplier = self.store.suppliers[supplier_id]
        supplier.active = not supplier.active
        self.store.save_supplier(supplier)

        state_label = "restored" if supplier.active else "cut off"
        self.store.add_event(
            agent="Resource",
            action="supplier_status_changed",
            detail=f"{supplier.name} ({supplier.id}) {state_label}.",
        )
        affected = (
            self._replan_affected_orders(newly_blocked=set(), cut_supplier_id=supplier.id)
            if not supplier.active
            else []
        )
        return supplier, affected

    def _release_plan_resources(self, plan: Plan) -> None:
        """Release stock reservations and reset dispatched vehicle on superseded/rejected plans."""
        old_res = self.store.plan_reservations.pop(plan.id, None)
        if old_res:
            release_stock(self.store.suppliers, old_res)
            for sup_id in old_res:
                self.store.save_supplier(self.store.suppliers[sup_id])

        vehicle = self.store.vehicles.get(plan.vehicle_id)
        if vehicle is not None and plan.status == "approved":
            vehicle.status = "idle"
            vehicle.route = []
            vehicle.departed_at = None
            self.store.save_vehicle(vehicle)

    def _replan_affected_orders(
        self,
        newly_blocked: set[str],
        cut_supplier_id: str | None,
    ) -> list[str]:
        """Reject and selectively re-plan only orders impacted by a new flood or cut supplier."""
        affected_order_ids: list[str] = []
        for plan in list(self.store.plans.values()):
            if plan.status not in {"awaiting_approval", "proposed", "approved"}:
                continue
            blocked_edge = (
                route_blocked_edge(plan.route, self.store.edges, newly_blocked)
                if newly_blocked
                else None
            )
            supplier_cut = cut_supplier_id is not None and cut_supplier_id in plan.supplier_ids
            if blocked_edge is None and not supplier_cut:
                continue

            reason = (
                f"plan {plan.id} rejected, segment {blocked_edge.label} "
                f"crosses flood zone {blocked_edge.zone}"
                if blocked_edge is not None
                else f"plan {plan.id} rejected, supplier {cut_supplier_id} is cut off"
            )
            self.store.add_event(agent="SafetyGate", action="rejected", detail=reason)
            self._release_plan_resources(plan)

            plan.status = "superseded"
            plan.rejection_reason = reason
            self.store.save_plan(plan)

            order = self.store.orders.get(plan.order_id)
            if order is not None:
                affected_order_ids.append(order.id)
                self._plan_order(order, previous_route=plan.route)

        return affected_order_ids

    def approve_plan(self, plan_id: str) -> Plan:
        """Verify safety gate with human approval and dispatch vehicle + messages."""
        if plan_id not in self.store.plans:
            raise KeyError(f"Plan {plan_id} not found")
        plan = self.store.plans[plan_id]
        if plan.status != "awaiting_approval":
            raise ValueError(f"Plan {plan_id} is in status '{plan.status}' and cannot be approved")

        order = self.store.orders[plan.order_id]
        safety = verify_plan(
            plan=plan,
            order=order,
            suppliers=self.store.suppliers,
            vehicles=self.store.vehicles,
            edges=self.store.edges,
            hazards=list(self.store.hazards.values()),
            stock_reserved=plan.id in self.store.plan_reservations,
            human_approved=True,
            require_human_approval=True,
        )
        if not safety.approved:
            plan.status = "rejected"
            plan.rejection_reason = safety.reason
            self.store.save_plan(plan)
            self.store.add_event(
                agent="SafetyGate",
                action="rejected",
                detail=safety.reason or f"Plan {plan.id} failed safety check on approval",
            )
            raise ValueError(safety.reason or "Plan failed safety gate")

        return self._dispatch_approved_plan(plan, order)

    def _dispatch_approved_plan(self, plan: Plan, order: Order) -> Plan:
        """Mark vehicle en route, generate multilingual messages, and persist dispatch."""
        vehicle = self.store.vehicles[plan.vehicle_id]
        vehicle.status = "en_route"
        vehicle.route = list(plan.route)
        vehicle.departed_at = utc_now_iso()
        self.store.save_vehicle(vehicle)

        driver_msg, req_msg, used_ai = generate_messages(
            plan=plan,
            order=order,
            gemini=self.gemini,
            ai_disabled=self.ai_disabled,
        )
        plan.status = "approved"
        plan.driver_message = driver_msg
        plan.requester_message = req_msg
        self.store.save_plan(plan)

        order.status = "dispatched"
        self.store.save_order(order)

        mode_tag = "Gemini" if used_ai else "fallback"
        self.store.add_event(
            agent="Human",
            action="plan_approved",
            detail=f"Coordinator approved {plan.id} for {order.id}; dispatched {vehicle.id}.",
        )
        self.store.add_event(
            agent="Communicator",
            action="messages_sent",
            detail=(
                f"Prepared driver dispatch and {order.language.upper()} "
                f"requester update ({mode_tag}) for {order.id}."
            ),
        )
        return plan

    def reject_plan(self, plan_id: str, reason: str = "Rejected by human coordinator") -> Plan:
        """Reject a proposed plan, release reserved stock, and mark order blocked."""
        if plan_id not in self.store.plans:
            raise KeyError(f"Plan {plan_id} not found")
        plan = self.store.plans[plan_id]
        if plan.status not in {"awaiting_approval", "proposed"}:
            raise ValueError(f"Plan {plan_id} cannot be rejected from status '{plan.status}'")

        self._release_plan_resources(plan)
        plan.status = "rejected"
        plan.rejection_reason = reason
        self.store.save_plan(plan)

        order = self.store.orders[plan.order_id]
        order.status = "blocked"
        self.store.save_order(order)

        self.store.add_event(
            agent="Human",
            action="plan_rejected",
            detail=f"Coordinator rejected {plan.id} for {order.id}: {reason}.",
        )
        return plan

    def _waiting_orders(self, excluding_order_id: str, max_score: int) -> list[Order]:
        """Return lower-or-equal priority queued orders for trade-off explanations."""
        others = [
            o
            for o in self.store.orders.values()
            if o.id != excluding_order_id
            and o.status in {"new", "awaiting_approval"}
            and o.priority_score <= max_score
        ]
        others.sort(key=lambda o: o.priority_score, reverse=True)
        return others

    def _refresh_order_priorities(self, now: datetime) -> list[Order]:
        """Recompute order priority scores including elapsed wait time."""
        refreshed: list[Order] = []
        for order in self.store.orders.values():
            created = datetime.fromisoformat(order.created_at.replace("Z", "+00:00"))
            if created.tzinfo is None:
                created = created.replace(tzinfo=UTC)
            wait_min = max(0, int((now - created).total_seconds() // 60))
            updated = order.model_copy(
                update={"priority_score": priority_score(order, wait_minutes=wait_min)}
            )
            refreshed.append(updated)
        refreshed.sort(key=lambda o: (-o.priority_score, o.created_at))
        return refreshed

    def _refresh_vehicles(self, now: datetime) -> list[Vehicle]:
        """Calculate live vehicle node and progress percentage from departure time."""
        result: list[Vehicle] = []
        for vehicle in self.store.vehicles.values():
            curr_node, pct = compute_vehicle_position(vehicle, self.store.edges, now=now)
            result.append(
                vehicle.model_copy(update={"current_node": curr_node, "progress_pct": pct})
            )
        return result

    def get_events(self) -> list[Event]:
        """Return agent activity log ordered newest first."""
        return list(reversed(self.store.events))

    def get_state(self) -> dict[str, object]:
        """Return complete dashboard state snapshot."""
        now = datetime.now(UTC)
        return {
            "orders": [o.model_dump() for o in self._refresh_order_priorities(now)],
            "vehicles": [v.model_dump() for v in self._refresh_vehicles(now)],
            "suppliers": [s.model_dump() for s in self.store.suppliers.values()],
            "hazards": [h.model_dump() for h in self.store.hazards.values()],
            "plans": [p.model_dump() for p in self.store.plans.values()],
            "events": [e.model_dump() for e in self.get_events()],
            "graph": {
                "nodes": [n.model_dump() for n in self.store.nodes.values()],
                "edges": [e.model_dump(by_alias=True) for e in self.store.edges],
            },
            "ai_disabled": self.ai_disabled,
        }
