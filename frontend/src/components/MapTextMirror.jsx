export default function MapTextMirror({ hazards, activePlan, nodes, suppliers, vehicles }) {
  return (
    <div className="map-text-mirror" aria-label="Text summary of map state">
      <h3>Map Text Mirror (Accessible Equivalent)</h3>
      <div className="mirror-grid">
        <div>
          <h4>Active Flood Hazards ({hazards?.length || 0})</h4>
          {hazards && hazards.length > 0 ? (
            <ul className="compact-list">
              {hazards.map((h) => (
                <li key={h.id} className="hazard-text">
                  Zone {h.zone} ({h.severity}): {h.blocked_edges.length} blocked edge(s), source:{" "}
                  {h.source} (simulated)
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">No active flood zones. All 70 road segments passable.</p>
          )}
        </div>
        <div>
          <h4>Selected Route</h4>
          {activePlan && activePlan.route.length > 0 ? (
            <p>
              <strong>{activePlan.id}</strong>: {activePlan.route.join(" -> ")} (
              {activePlan.eta_minutes} min)
            </p>
          ) : (
            <p className="muted">Select or submit an order to inspect its safe route.</p>
          )}
          <h4>Map Entities ({nodes.length} nodes)</h4>
          <p className="muted">
            Suppliers active: {(suppliers || []).filter((s) => s.active).length}/
            {(suppliers || []).length}. Vehicles:{" "}
            {(vehicles || [])
              .map((v) => `${v.id} at ${v.current_node || v.node} (${v.status})`)
              .join("; ")}
            .
          </p>
        </div>
      </div>
    </div>
  );
}
