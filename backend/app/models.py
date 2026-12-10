"""Typed Pydantic data models for ReRoute entities and API payloads."""

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

OrderStatus = Literal[
    "new",
    "planned",
    "awaiting_approval",
    "dispatched",
    "delivered",
    "blocked",
]
UrgencyLevel = Literal["high", "medium", "low"]
LanguageCode = Literal["en", "hi", "te"]
VehicleStatus = Literal["idle", "en_route", "returning"]
PlanStatus = Literal["proposed", "awaiting_approval", "approved", "rejected", "superseded"]
HazardSeverity = Literal["low", "medium", "high", "critical"]


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(UTC).isoformat()


class Order(BaseModel):
    """Emergency relief request converted into a structured order."""

    id: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=600)
    language: LanguageCode = "en"
    node: str = Field(min_length=1, max_length=64)
    items: dict[str, int] = Field(default_factory=dict)
    people: int = Field(default=1, ge=1, le=5000)
    vulnerable: bool = False
    urgency: UrgencyLevel = "medium"
    status: OrderStatus = "new"
    created_at: str = Field(default_factory=utc_now_iso)
    duplicate_of: str | None = None
    priority_score: int = 0


class Supplier(BaseModel):
    """Regional relief supplier (simulated stock)."""

    id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    node: str = Field(min_length=1, max_length=64)
    stock: dict[str, int] = Field(default_factory=dict)
    prep_minutes: int = Field(ge=0, le=240)
    active: bool = True
    simulated: bool = True


class Vehicle(BaseModel):
    """Simulated relief delivery vehicle."""

    id: str = Field(min_length=1, max_length=64)
    node: str = Field(min_length=1, max_length=64)
    capacity: int = Field(ge=1, le=5000)
    status: VehicleStatus = "idle"
    route: list[str] = Field(default_factory=list)
    departed_at: str | None = None
    simulated: bool = True
    current_node: str | None = None
    progress_pct: int = 0


class Hazard(BaseModel):
    """Flood or road disruption hazard."""

    id: str = Field(min_length=1, max_length=64)
    polygon: list[list[float]] = Field(default_factory=list)
    blocked_edges: list[str] = Field(default_factory=list)
    severity: HazardSeverity = "high"
    source: str = Field(default="simulated", max_length=80)
    simulated: bool = True
    observed_at: str = Field(default_factory=utc_now_iso)
    zone: str = Field(default="", max_length=32)


class Plan(BaseModel):
    """Proposed or approved relief dispatch plan."""

    id: str = Field(min_length=1, max_length=64)
    order_id: str = Field(min_length=1, max_length=64)
    supplier_ids: list[str] = Field(default_factory=list)
    vehicle_id: str = Field(default="", max_length=64)
    route: list[str] = Field(default_factory=list)
    eta_minutes: int = Field(default=0, ge=0)
    explanation: str = Field(default="", max_length=1500)
    status: PlanStatus = "proposed"
    rejection_reason: str | None = Field(default=None, max_length=500)
    driver_message: str = Field(default="", max_length=600)
    requester_message: str = Field(default="", max_length=600)
    previous_route: list[str] = Field(default_factory=list)


class Event(BaseModel):
    """Single entry in the shared agent activity log."""

    time: str = Field(default_factory=utc_now_iso)
    agent: str = Field(min_length=1, max_length=64)
    action: str = Field(min_length=1, max_length=80)
    detail: str = Field(min_length=1, max_length=600)


class GraphNode(BaseModel):
    """Node on the simplified Hyderabad Musi road network."""

    id: str
    name: str
    lat: float
    lng: float
    kind: Literal["shelter", "hospital", "supplier", "depot", "junction"]
    zone: str


class GraphEdge(BaseModel):
    """Undirected road segment between two nodes."""

    id: str
    from_node: str = Field(alias="from")
    to_node: str = Field(alias="to")
    travel_minutes: int = Field(ge=1)
    distance_km: float = Field(gt=0)
    zone: str
    label: str

    model_config = {"populate_by_name": True}


class RequestInput(BaseModel):
    """Incoming relief request payload from coordinator or citizen."""

    message: str = Field(min_length=3, max_length=600)
    node: str | None = Field(default=None, max_length=64)


class HazardInput(BaseModel):
    """Simulated flood hazard trigger payload."""

    zone: Literal["Z1", "Z2", "Z3", "Z4", "Z5"] = "Z3"
    severity: HazardSeverity = "high"
    label: str = Field(default="Simulated Musi overflow", min_length=3, max_length=120)
