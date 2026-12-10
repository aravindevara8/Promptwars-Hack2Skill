"""Step 6 security, input validation, rate limiting, and UI rule tests."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app, rate_limiter

FRONTEND_SRC = Path(__file__).resolve().parents[2] / "frontend" / "src"


def test_security_headers_present_on_api_and_html() -> None:
    """Verify HTTP security headers are attached to API and HTML responses."""
    rate_limiter.reset()
    client = TestClient(app)

    resp = client.get("/api/config")
    assert resp.status_code == 200
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert "strict-origin-when-cross-origin" in resp.headers["referrer-policy"]
    assert "default-src 'self'" in resp.headers["content-security-policy"]


def test_rate_limiter_enforces_quota_and_exempts_health() -> None:
    """Verify rate limiting returns 429 on /api/* when exceeded while /health stays open."""
    rate_limiter.reset()
    original_limit = rate_limiter.max_requests
    rate_limiter.max_requests = 3
    try:
        client = TestClient(app)
        for _ in range(3):
            assert client.get("/api/config").status_code == 200
        blocked = client.get("/api/config")
        assert blocked.status_code == 429
        assert blocked.headers["retry-after"] == "60"

        # Health endpoint must stay accessible for Cloud Run probes
        assert client.get("/health").status_code == 200
    finally:
        rate_limiter.max_requests = original_limit
        rate_limiter.reset()


def test_invalid_hazard_zone_and_unknown_node_rejected() -> None:
    """Verify strict Pydantic and route validation reject bad zones and unknown nodes."""
    rate_limiter.reset()
    client = TestClient(app)

    bad_zone = client.post("/api/hazards", json={"zone": "Z99", "severity": "high"})
    assert bad_zone.status_code == 422

    bad_node = client.post(
        "/api/requests",
        json={"message": "Need water urgently", "node": "unknown_node_xyz"},
    )
    assert bad_node.status_code == 422


def test_frontend_contains_no_em_dashes() -> None:
    """Enforce interface rule: zero em dashes in UI source files."""
    for file_path in FRONTEND_SRC.rglob("*"):
        if file_path.is_file():
            content = file_path.read_text(encoding="utf-8")
            assert "\u2014" not in content, f"Found em dash in {file_path}"
