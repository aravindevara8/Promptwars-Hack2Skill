"""Step 4 integration tests: orchestrator pipeline, API endpoints, and selective re-plan."""

from fastapi.testclient import TestClient

from app.main import app


def test_full_api_workflow_flood_replan_cutoff_and_approval() -> None:
    """Exercise request submission, flood re-planning, supplier cutoff, and approval."""
    client = TestClient(app)
    reset_resp = client.post("/api/reset")
    assert reset_resp.status_code == 200
    initial = reset_resp.json()["state"]
    assert len(initial["orders"]) == 2

    # 1. Submit Telugu request for Moosarambagh
    req_resp = client.post(
        "/api/requests",
        json={
            "message": "అత్యవసరం: మూసారాంబాగ్ లో 20 మంది పిల్లలకు నీరు కావాలి",
            "node": "moosarambagh_south",
        },
    )
    assert req_resp.status_code == 200
    created_order = req_resp.json()["order"]
    created_plan = req_resp.json()["plan"]
    assert created_order["language"] == "te"
    assert created_order["vulnerable"] is True
    assert created_plan is not None
    assert created_plan["status"] == "awaiting_approval"

    # 2. Trigger simulated flood in Z3 -> selectively re-plans affected plans only
    flood_resp = client.post(
        "/api/hazards",
        json={"zone": "Z3", "severity": "high", "label": "Simulated Z3 flood"},
    )
    assert flood_resp.status_code == 200
    flood_data = flood_resp.json()
    assert len(flood_data["affectedOrders"]) >= 1

    events_resp = client.get("/api/events")
    assert events_resp.status_code == 200
    rejected_events = [
        e
        for e in events_resp.json()["events"]
        if e["agent"] == "SafetyGate" and e["action"] == "rejected"
    ]
    assert len(rejected_events) >= 1

    # 3. Cut off Begum Bazaar supplier -> affected order switches supplier
    cutoff_resp = client.post("/api/suppliers/sup_begum/cutoff")
    assert cutoff_resp.status_code == 200
    assert cutoff_resp.json()["supplier"]["active"] is False

    # 4. Approve an awaiting_approval plan -> dispatches vehicle and prepares messages
    state_after = client.get("/api/state").json()
    awaiting = [p for p in state_after["plans"] if p["status"] == "awaiting_approval"]
    assert len(awaiting) >= 1
    target_plan = awaiting[0]

    approve_resp = client.post(f"/api/plans/{target_plan['id']}/approve")
    assert approve_resp.status_code == 200
    approved_plan = approve_resp.json()["plan"]
    assert approved_plan["status"] == "approved"
    assert approved_plan["driver_message"]
    assert approved_plan["requester_message"]

    # 5. Reject another awaiting_approval plan -> restores supplier stock
    remaining = [
        p for p in approve_resp.json()["state"]["plans"] if p["status"] == "awaiting_approval"
    ]
    if remaining:
        reject_resp = client.post(
            f"/api/plans/{remaining[0]['id']}/reject",
            json={"reason": "Holding vehicle for eastern sector"},
        )
        assert reject_resp.status_code == 200
        assert reject_resp.json()["plan"]["status"] == "rejected"


def test_duplicate_detection_ai_toggle_and_input_validation() -> None:
    """Verify duplicate flagging, Disable AI switch, and Pydantic input bounds."""
    client = TestClient(app)
    client.post("/api/reset")

    # Duplicate of seeded charminar order (same node + items)
    dup_resp = client.post(
        "/api/requests",
        json={"message": "Need water and food at Charminar shelter", "node": "charminar"},
    )
    assert dup_resp.status_code == 200
    assert dup_resp.json()["order"]["duplicate_of"] == "ord_02"
    assert dup_resp.json()["plan"] is None

    # Toggle Disable AI switch
    ai_resp = client.post("/api/config/ai", json={"disabled": True})
    assert ai_resp.status_code == 200
    assert ai_resp.json()["aiDisabled"] is True

    # Input too long or too short rejected with 422
    too_short = client.post("/api/requests", json={"message": "hi"})
    assert too_short.status_code == 422
    too_long = client.post("/api/requests", json={"message": "a" * 601})
    assert too_long.status_code == 422
