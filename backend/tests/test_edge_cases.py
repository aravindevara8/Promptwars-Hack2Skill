"""Additional edge-case tests for retry escalation, path validation, and cloud fallbacks."""

from fastapi.testclient import TestClient

from app.config import Settings
from app.gemini import GeminiService
from app.main import app, rate_limiter
from app.models import Order
from app.orchestrator import IncidentOrchestrator
from app.storage import MemoryStore


def test_safety_retry_limit_escalates_order_to_blocked() -> None:
    """When safety gate rejects twice (or no vehicle fits), order escalates to human."""
    settings = Settings(disable_ai=True)
    store = MemoryStore(use_firestore=False)
    orch = IncidentOrchestrator(store=store, settings=settings)

    # Request 999 units (exceeds max vehicle capacity 150) -> fails allocation and escalates
    huge_order = Order(
        id="ord_huge",
        message="Need 999 water bottles at Malakpet",
        node="malakpet",
        items={"water": 999},
        people=999,
        urgency="high",
    )
    store.save_order(huge_order)
    plan = orch._plan_order(huge_order, use_ai=False)

    assert plan is None
    assert store.orders["ord_huge"].status == "blocked"
    assert any(
        e.agent == "Planner" and e.action == "escalated_to_human" for e in store.events
    )


def test_invalid_entity_path_ids_return_422_and_api_cache_headers() -> None:
    """Malformed plan/supplier path IDs are rejected and /api/* responses disable caching."""
    rate_limiter.reset()
    client = TestClient(app)

    bad_plan = client.post("/api/plans/bad!id/approve")
    assert bad_plan.status_code == 422

    bad_supplier = client.post("/api/suppliers/bad$sup/cutoff")
    assert bad_supplier.status_code == 422

    cfg = client.get("/api/config")
    assert cfg.status_code == 200
    assert cfg.headers["cache-control"] == "no-store"
    assert cfg.headers["x-permitted-cross-domain-policies"] == "none"


def test_firestore_init_fallback_and_gemini_api_key_mode(monkeypatch) -> None:
    """Firestore client failure falls back to memory; API key mode configures GeminiService."""
    import google.cloud.firestore as fs_mod

    def _fail_client(*args, **kwargs):
        raise RuntimeError("No local credentials")

    monkeypatch.setattr(fs_mod, "Client", _fail_client)
    store = MemoryStore(use_firestore=True, project_id="")
    assert len(store.nodes) >= 45

    api_key_settings = Settings(use_vertex_ai=False, gemini_api_key="test-key-value")
    gemini = GeminiService(settings=api_key_settings)
    assert gemini.is_configured() is True
