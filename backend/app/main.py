"""FastAPI entrypoint serving API endpoints, security middleware, and frontend assets."""

import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi import Path as ApiPath
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.config import get_settings
from app.models import HazardInput, RequestInput
from app.orchestrator import IncidentOrchestrator
from app.storage import MemoryStore

settings = get_settings()
store = MemoryStore(
    use_firestore=settings.storage_backend.lower() == "firestore",
    collection_prefix=settings.firestore_collection_prefix,
    project_id=settings.google_cloud_project,
)
orchestrator = IncidentOrchestrator(store=store, settings=settings)

app = FastAPI(title=settings.app_name, version="0.4.0")

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
EntityId = Annotated[str, ApiPath(pattern=r"^[a-zA-Z0-9_-]{1,64}$")]


class SlidingWindowRateLimiter:
    """Simple per-IP sliding-window rate limiter for public API protection."""

    def __init__(self, max_requests: int, window_seconds: int = 60) -> None:
        """Configure maximum request quota per sliding window."""
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, client_key: str, now: float | None = None) -> bool:
        """Return True if client_key is within rate quota, False otherwise."""
        ts = now if now is not None else time.monotonic()
        cutoff = ts - self.window_seconds
        bucket = self._hits[client_key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            return False
        bucket.append(ts)
        return True

    def reset(self) -> None:
        """Clear recorded request timestamps."""
        self._hits.clear()


rate_limiter = SlidingWindowRateLimiter(max_requests=settings.rate_limit_per_minute)


@app.middleware("http")
async def security_and_rate_limit_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Apply IP rate limiting on /api/* and attach HTTP security headers."""
    if request.url.path.startswith("/api/"):
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        client_ip = forwarded or (request.client.host if request.client else "unknown")
        if not rate_limiter.allow(client_ip):
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Please wait before retrying."},
                headers={"Retry-After": "60"},
            )

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["X-Permitted-Cross-Domain-Policies"] = "none"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "img-src 'self' data:; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "script-src 'self'; "
        "connect-src 'self'; "
        "frame-ancestors 'none'"
    )
    return response


class AiToggleInput(BaseModel):
    """Toggle payload for enabling or disabling Gemini AI calls."""

    disabled: bool


class RejectPlanInput(BaseModel):
    """Optional rejection reason supplied by human coordinator."""

    reason: str = Field(default="Rejected by human coordinator", min_length=3, max_length=300)


@app.get("/health")
def health_check() -> dict[str, str]:
    """Return Cloud Run health status."""
    return {"status": "ok", "service": "reroute"}


@app.get("/api/config")
def get_public_config() -> dict[str, object]:
    """Return public front-end runtime settings."""
    return {
        "appName": settings.app_name,
        "aiDisabled": orchestrator.ai_disabled,
        "mapProvider": "svg",
        "maxRequestChars": settings.max_request_chars,
    }


@app.post("/api/config/ai")
def toggle_ai_mode(payload: AiToggleInput) -> dict[str, bool]:
    """Enable or disable AI calls at runtime to demonstrate rule-based fallback."""
    disabled = orchestrator.set_ai_disabled(payload.disabled)
    return {"aiDisabled": disabled}


@app.get("/api/state")
def get_state() -> dict[str, object]:
    """Return orders, vehicles, suppliers, hazards, plans, and graph snapshot."""
    return orchestrator.get_state()


@app.get("/api/events")
def get_events() -> dict[str, list[dict[str, object]]]:
    """Return shared agent activity log."""
    return {"events": [e.model_dump() for e in orchestrator.get_events()]}


@app.get("/api/weather")
def get_weather(refresh: bool = False) -> dict[str, object]:
    """Return cached Open-Meteo weather and river discharge summary."""
    return orchestrator.get_weather(force_refresh=refresh).model_dump()


@app.post("/api/requests")
def submit_request(payload: RequestInput) -> dict[str, object]:
    """Submit a new relief request message through the agent pipeline."""
    if len(payload.message) > settings.max_request_chars:
        raise HTTPException(
            status_code=422,
            detail=f"Message exceeds {settings.max_request_chars} character limit",
        )
    if payload.node and payload.node not in store.nodes:
        raise HTTPException(status_code=422, detail=f"Unknown location node: {payload.node}")

    order, plan = orchestrator.submit_request(
        message=payload.message,
        explicit_node=payload.node,
    )
    return {
        "order": order.model_dump(),
        "plan": plan.model_dump() if plan else None,
        "state": orchestrator.get_state(),
    }


@app.post("/api/hazards")
def add_hazard(payload: HazardInput) -> dict[str, object]:
    """Add a simulated flood hazard and re-plan only affected orders."""
    hazard, affected_orders = orchestrator.add_hazard(
        zone=payload.zone,
        severity=payload.severity,
        label=payload.label.strip(),
    )
    return {
        "hazard": hazard.model_dump(),
        "affectedOrders": affected_orders,
        "state": orchestrator.get_state(),
    }


@app.post("/api/suppliers/{supplier_id}/cutoff")
def toggle_supplier_cutoff(supplier_id: EntityId) -> dict[str, object]:
    """Cut off or restore a simulated regional supplier and re-plan affected orders."""
    try:
        supplier, affected_orders = orchestrator.toggle_supplier_cutoff(supplier_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "supplier": supplier.model_dump(),
        "affectedOrders": affected_orders,
        "state": orchestrator.get_state(),
    }


@app.post("/api/plans/{plan_id}/approve")
def approve_plan(plan_id: EntityId) -> dict[str, object]:
    """Approve a pending plan and dispatch the assigned vehicle."""
    try:
        plan = orchestrator.approve_plan(plan_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"plan": plan.model_dump(), "state": orchestrator.get_state()}


@app.post("/api/plans/{plan_id}/reject")
def reject_plan(plan_id: EntityId, payload: RejectPlanInput | None = None) -> dict[str, object]:
    """Reject a pending plan and release reserved stock."""
    reason = payload.reason.strip() if payload else "Rejected by human coordinator"
    try:
        plan = orchestrator.reject_plan(plan_id, reason=reason)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"plan": plan.model_dump(), "state": orchestrator.get_state()}


@app.post("/api/reset")
def reset_demo() -> dict[str, object]:
    """Restore initial demo data."""
    return {"state": orchestrator.reset_demo()}


if FRONTEND_DIST.exists() and (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")


@app.get("/favicon.svg")
def serve_favicon() -> FileResponse:
    """Serve application SVG favicon when built."""
    fav = FRONTEND_DIST / "favicon.svg"
    if fav.exists():
        return FileResponse(fav, media_type="image/svg+xml")
    local_fav = Path(__file__).resolve().parents[2] / "frontend" / "public" / "favicon.svg"
    if local_fav.exists():
        return FileResponse(local_fav, media_type="image/svg+xml")
    raise HTTPException(status_code=404, detail="Favicon not found")


@app.get("/")
def serve_root() -> Response:
    """Serve built React index.html when present, or a clean fallback page."""
    index_file = FRONTEND_DIST / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return HTMLResponse(
        content=(
            "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<link rel='icon' type='image/svg+xml' href='/favicon.svg'>"
            "<title>Flood Disaster Management</title></head>"
            "<body style='font-family:system-ui,sans-serif;background:#f5efe6;color:#0A0F14;"
            "padding:2rem;'><h1>Flood Disaster Management</h1>"
            "<p>Backend API is active. Build frontend/dist to serve the React UI.</p>"
            "</body></html>"
        )
    )
