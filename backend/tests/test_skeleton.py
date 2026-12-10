"""Step 1 skeleton tests: data integrity, Pydantic models, and health endpoints."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.models import GraphEdge, GraphNode, Supplier, Vehicle

DATA_DIR = Path(__file__).resolve().parents[1] / "app" / "data"


def test_graph_data_integrity() -> None:
    """Verify the hand-built Musi road graph has valid nodes and connected edges."""
    raw = json.loads((DATA_DIR / "graph.json").read_text(encoding="utf-8"))
    nodes = [GraphNode(**item) for item in raw["nodes"]]
    edges = [GraphEdge(**item) for item in raw["edges"]]

    assert 45 <= len(nodes) <= 60
    assert len(edges) >= 60

    node_ids = {node.id for node in nodes}
    assert len(node_ids) == len(nodes)
    assert len({edge.id for edge in edges}) == len(edges)

    for edge in edges:
        assert edge.from_node in node_ids
        assert edge.to_node in node_ids
        assert edge.from_node != edge.to_node


def test_suppliers_and_vehicles_reference_valid_nodes() -> None:
    """Verify simulated suppliers and vehicles map to valid graph nodes."""
    raw_graph = json.loads((DATA_DIR / "graph.json").read_text(encoding="utf-8"))
    node_ids = {item["id"] for item in raw_graph["nodes"]}

    raw_suppliers = json.loads((DATA_DIR / "suppliers.json").read_text(encoding="utf-8"))
    suppliers = [Supplier(**item) for item in raw_suppliers]
    assert len(suppliers) >= 4
    for supplier in suppliers:
        assert supplier.node in node_ids
        assert supplier.simulated is True

    raw_vehicles = json.loads((DATA_DIR / "vehicles.json").read_text(encoding="utf-8"))
    vehicles = [Vehicle(**item) for item in raw_vehicles]
    assert len(vehicles) >= 3
    for vehicle in vehicles:
        assert vehicle.node in node_ids
        assert vehicle.simulated is True


def test_health_and_root_endpoints() -> None:
    """Verify FastAPI health check, config endpoint, and root HTML page."""
    client = TestClient(app)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    config = client.get("/api/config")
    assert config.status_code == 200
    assert config.json()["mapProvider"] == "svg"

    root = client.get("/")
    assert root.status_code == 200
    assert "Flood Disaster Management" in root.text
