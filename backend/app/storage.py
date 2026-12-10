"""Incident state storage with in-memory store and optional Firestore persistence."""

import json
import logging
from pathlib import Path

from app.models import Event, GraphEdge, GraphNode, Hazard, Order, Plan, Supplier, Vehicle

DATA_DIR = Path(__file__).resolve().parent / "data"
logger = logging.getLogger(__name__)


def load_static_graph() -> tuple[dict[str, GraphNode], list[GraphEdge]]:
    """Load the hand-built Hyderabad Musi road graph from disk."""
    raw = json.loads((DATA_DIR / "graph.json").read_text(encoding="utf-8"))
    nodes = {item["id"]: GraphNode(**item) for item in raw["nodes"]}
    edges = [GraphEdge(**item) for item in raw["edges"]]
    return nodes, edges


def load_seed_suppliers() -> dict[str, Supplier]:
    """Load simulated regional suppliers from disk."""
    raw = json.loads((DATA_DIR / "suppliers.json").read_text(encoding="utf-8"))
    return {item["id"]: Supplier(**item) for item in raw}


def load_seed_vehicles() -> dict[str, Vehicle]:
    """Load simulated relief vehicles from disk."""
    raw = json.loads((DATA_DIR / "vehicles.json").read_text(encoding="utf-8"))
    return {item["id"]: Vehicle(**item) for item in raw}


class MemoryStore:
    """In-memory incident state store with optional Firestore snapshot sync."""

    def __init__(
        self,
        use_firestore: bool = False,
        collection_prefix: str = "reroute",
        project_id: str = "",
    ) -> None:
        """Initialize incident state store and load seed Musi graph/resources."""
        self.nodes, self.edges = load_static_graph()
        self.orders: dict[str, Order] = {}
        self.suppliers: dict[str, Supplier] = {}
        self.vehicles: dict[str, Vehicle] = {}
        self.hazards: dict[str, Hazard] = {}
        self.plans: dict[str, Plan] = {}
        self.plan_reservations: dict[str, dict[str, dict[str, int]]] = {}
        self.events: list[Event] = []
        self._counters: dict[str, int] = {"order": 0, "plan": 0, "hazard": 0}
        self.collection_prefix = collection_prefix
        self._firestore_client = self._init_firestore(use_firestore, project_id)
        self.reset_seed_state()

    def _init_firestore(self, use_firestore: bool, project_id: str) -> object | None:
        """Initialize Firestore client if enabled; fall back gracefully on error."""
        if not use_firestore:
            return None
        try:
            from google.cloud import firestore

            return firestore.Client(project=project_id or None)
        except Exception as exc:  # pragma: no cover - depends on cloud credentials
            logger.warning("Firestore unavailable, using in-memory store: %s", exc)
            return None

    def next_id(self, prefix: str) -> str:
        """Generate sequential readable IDs such as ord_01, plan_01, haz_01."""
        key = prefix.lower()
        self._counters[key] = self._counters.get(key, 0) + 1
        short = {"order": "ord", "plan": "plan", "hazard": "haz"}.get(key, key)
        return f"{short}_{self._counters[key]:02d}"

    def reset_seed_state(self) -> None:
        """Restore clean initial simulated suppliers, vehicles, and demo baseline."""
        self.orders = {}
        self.suppliers = load_seed_suppliers()
        self.vehicles = load_seed_vehicles()
        self.hazards = {}
        self.plans = {}
        self.plan_reservations = {}
        self.events = []
        self._counters = {"order": 0, "plan": 0, "hazard": 0}

    def add_event(self, agent: str, action: str, detail: str) -> Event:
        """Append an agent action to the shared event log."""
        event = Event(agent=agent, action=action, detail=detail)
        self.events.append(event)
        if len(self.events) > 200:
            self.events = self.events[-200:]
        self._sync_collection("events", f"evt_{len(self.events)}", event.model_dump())
        return event

    def save_order(self, order: Order) -> None:
        """Persist an order in memory and Firestore if configured."""
        self.orders[order.id] = order
        self._sync_collection("orders", order.id, order.model_dump())

    def save_plan(self, plan: Plan) -> None:
        """Persist a plan in memory and Firestore if configured."""
        self.plans[plan.id] = plan
        self._sync_collection("plans", plan.id, plan.model_dump())

    def save_hazard(self, hazard: Hazard) -> None:
        """Persist a hazard in memory and Firestore if configured."""
        self.hazards[hazard.id] = hazard
        self._sync_collection("hazards", hazard.id, hazard.model_dump())

    def save_supplier(self, supplier: Supplier) -> None:
        """Persist a supplier update in memory and Firestore if configured."""
        self.suppliers[supplier.id] = supplier
        self._sync_collection("suppliers", supplier.id, supplier.model_dump())

    def save_vehicle(self, vehicle: Vehicle) -> None:
        """Persist a vehicle update in memory and Firestore if configured."""
        self.vehicles[vehicle.id] = vehicle
        self._sync_collection("vehicles", vehicle.id, vehicle.model_dump())

    def _sync_collection(self, kind: str, doc_id: str, payload: dict[str, object]) -> None:
        """Best-effort write-through to Firestore when enabled."""
        if self._firestore_client is None:
            return
        try:  # pragma: no cover - exercised only with live GCP Firestore
            collection = f"{self.collection_prefix}_{kind}"
            self._firestore_client.collection(collection).document(doc_id).set(payload)
        except Exception as exc:
            logger.warning("Firestore write skipped for %s/%s: %s", kind, doc_id, exc)
