"""Hazard agent: tracks Open-Meteo weather/flood data and blocked road segments."""

import time
from datetime import UTC, datetime

import httpx
from pydantic import BaseModel

from app.models import GraphEdge, GraphNode, Hazard, HazardSeverity, utc_now_iso

OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_FLOOD_URL = "https://api.open-meteo.com/v1/flood"
HYDERABAD_MUSI_LAT = 17.375
HYDERABAD_MUSI_LON = 78.478


class WeatherSummary(BaseModel):
    """Cached weather and river discharge summary for Hyderabad Musi basin."""

    observed_at: str
    temperature_c: float | None = None
    precipitation_mm: float = 0.0
    river_discharge_m3s: float | None = None
    flood_risk: str = "elevated"
    source: str = "open-meteo"
    cached: bool = False


def active_blocked_edges(hazards: list[Hazard]) -> set[str]:
    """Return the set of currently blocked edge IDs across all hazards."""
    blocked: set[str] = set()
    for hazard in hazards:
        blocked.update(hazard.blocked_edges)
    return blocked


def latest_hazard_age_minutes(
    hazards: list[Hazard],
    now: datetime | None = None,
) -> float | None:
    """Return age in minutes of the most recent hazard observation, or None if empty."""
    if not hazards:
        return None
    ref_time = now or datetime.now(UTC)
    newest: datetime | None = None
    for hazard in hazards:
        parsed = datetime.fromisoformat(hazard.observed_at.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        if newest is None or parsed > newest:
            newest = parsed
    if newest is None:
        return None
    return max(0.0, (ref_time - newest).total_seconds() / 60.0)


def create_simulated_flood(
    hazard_id: str,
    zone: str,
    nodes: dict[str, GraphNode],
    edges: list[GraphEdge],
    severity: HazardSeverity = "high",
    blocked_edges: list[str] | None = None,
    label: str = "Simulated Musi flood",
) -> Hazard:
    """Create a simulated flood hazard blocking all road edges in the target zone."""
    target_edges = (
        list(blocked_edges)
        if blocked_edges is not None
        else [edge.id for edge in edges if edge.zone == zone]
    )
    affected_node_ids = {
        node_id
        for edge in edges
        if edge.id in target_edges
        for node_id in (edge.from_node, edge.to_node)
    }
    if not affected_node_ids:
        affected_node_ids = {node.id for node in nodes.values() if node.zone == zone}

    polygon = _bounding_polygon(nodes, affected_node_ids)
    return Hazard(
        id=hazard_id,
        polygon=polygon,
        blocked_edges=target_edges,
        severity=severity,
        source=label,
        simulated=True,
        observed_at=utc_now_iso(),
        zone=zone,
    )


def _bounding_polygon(
    nodes: dict[str, GraphNode],
    node_ids: set[str],
    pad: float = 0.004,
) -> list[list[float]]:
    """Compute a rectangular lat/lng polygon around affected nodes for map display."""
    coords = [nodes[nid] for nid in node_ids if nid in nodes]
    if not coords:
        return []
    min_lat = min(n.lat for n in coords) - pad
    max_lat = max(n.lat for n in coords) + pad
    min_lng = min(n.lng for n in coords) - pad
    max_lng = max(n.lng for n in coords) + pad
    return [
        [round(min_lat, 5), round(min_lng, 5)],
        [round(min_lat, 5), round(max_lng, 5)],
        [round(max_lat, 5), round(max_lng, 5)],
        [round(max_lat, 5), round(min_lng, 5)],
    ]


def _classify_flood_risk(precipitation_mm: float, discharge_m3s: float | None) -> str:
    """Derive qualitative flood risk tier from rainfall and river discharge."""
    if (discharge_m3s is not None and discharge_m3s >= 250.0) or precipitation_mm >= 25.0:
        return "high"
    if (discharge_m3s is not None and discharge_m3s >= 80.0) or precipitation_mm >= 5.0:
        return "elevated"
    return "low"


class WeatherCache:
    """TTL-cached Open-Meteo weather and river discharge fetcher."""

    def __init__(self, ttl_seconds: int = 600, timeout_seconds: float = 4.0) -> None:
        """Initialize weather cache with TTL and HTTP timeout bounds."""
        self.ttl_seconds = ttl_seconds
        self.timeout_seconds = timeout_seconds
        self._cached_summary: WeatherSummary | None = None
        self._cached_at_monotonic: float = 0.0

    def get_weather(
        self,
        client: httpx.Client | None = None,
        force_refresh: bool = False,
    ) -> WeatherSummary:
        """Return cached Open-Meteo summary or fetch fresh data within timeout."""
        now_mono = time.monotonic()
        if (
            not force_refresh
            and self._cached_summary is not None
            and (now_mono - self._cached_at_monotonic) < self.ttl_seconds
        ):
            return self._cached_summary.model_copy(update={"cached": True})

        summary = self._fetch_open_meteo(client)
        self._cached_summary = summary
        self._cached_at_monotonic = now_mono
        return summary

    def _fetch_river_discharge(self, http: httpx.Client) -> float | None:
        """Fetch latest GloFAS river discharge estimate for the Musi basin."""
        try:
            flood_resp = http.get(
                OPEN_METEO_FLOOD_URL,
                params={
                    "latitude": HYDERABAD_MUSI_LAT,
                    "longitude": HYDERABAD_MUSI_LON,
                    "daily": "river_discharge",
                    "forecast_days": 3,
                },
            )
            flood_resp.raise_for_status()
            discharges = flood_resp.json().get("daily", {}).get("river_discharge", [])
            if discharges and discharges[0] is not None:
                return float(discharges[0])
        except (httpx.HTTPError, ValueError, TypeError):
            return None
        return None

    def _fetch_open_meteo(self, client: httpx.Client | None) -> WeatherSummary:
        """Query Open-Meteo forecast and flood endpoints with safe fallback."""
        owns_client = client is None
        http = client or httpx.Client(timeout=self.timeout_seconds)
        try:
            forecast_resp = http.get(
                OPEN_METEO_FORECAST_URL,
                params={
                    "latitude": HYDERABAD_MUSI_LAT,
                    "longitude": HYDERABAD_MUSI_LON,
                    "current": "temperature_2m,precipitation",
                    "timezone": "Asia/Kolkata",
                },
            )
            forecast_resp.raise_for_status()
            forecast_data = forecast_resp.json().get("current", {})
            temp_c = forecast_data.get("temperature_2m")
            precip_mm = float(forecast_data.get("precipitation") or 0.0)
            discharge = self._fetch_river_discharge(http)

            return WeatherSummary(
                observed_at=utc_now_iso(),
                temperature_c=float(temp_c) if temp_c is not None else None,
                precipitation_mm=precip_mm,
                river_discharge_m3s=discharge,
                flood_risk=_classify_flood_risk(precip_mm, discharge),
                source="open-meteo",
                cached=False,
            )
        except (httpx.HTTPError, ValueError, TypeError):
            if self._cached_summary is not None:
                return self._cached_summary.model_copy(update={"cached": True})
            return WeatherSummary(
                observed_at=utc_now_iso(),
                temperature_c=27.0,
                precipitation_mm=12.0,
                river_discharge_m3s=110.0,
                flood_risk="elevated",
                source="cached_fallback",
                cached=False,
            )
        finally:
            if owns_client:
                http.close()
