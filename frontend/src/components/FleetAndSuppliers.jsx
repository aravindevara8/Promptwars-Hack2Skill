export default function FleetAndSuppliers({ vehicles, suppliers, weather }) {
  return (
    <section className="panel" aria-labelledby="fleet-heading">
      <h2 id="fleet-heading">Weather, Suppliers &amp; Fleet (Simulated)</h2>
      <div className="stack-gap">
        <div className="weather-box">
          <strong>Musi Basin Weather ({weather?.source || "loading"}):</strong>{" "}
          {weather ? (
            <span>
              Temp {weather.temperature_c ?? "N/A"} C, Rain {weather.precipitation_mm} mm,
              River discharge {weather.river_discharge_m3s ?? "N/A"} m3/s, Risk:{" "}
              <strong>{weather.flood_risk}</strong>
            </span>
          ) : (
            <span>Loading weather summary...</span>
          )}
        </div>

        <div>
          <h3>Simulated Vehicles ({vehicles.length})</h3>
          <ul className="compact-list">
            {vehicles.map((veh) => (
              <li key={veh.id}>
                <strong>{veh.id}</strong> at {veh.current_node || veh.node} (cap {veh.capacity}) |{" "}
                Status: {veh.status}
                {veh.status === "en_route" ? ` (${veh.progress_pct}% progress)` : ""}
              </li>
            ))}
          </ul>
        </div>

        <div>
          <h3>Simulated Regional Suppliers ({suppliers.length})</h3>
          <ul className="compact-list">
            {suppliers.map((sup) => (
              <li key={sup.id} className={!sup.active ? "hazard-text" : ""}>
                <strong>{sup.name}</strong> [{sup.active ? "Active" : "Cut off"}] | Prep:{" "}
                {sup.prep_minutes}m | Stock:{" "}
                {Object.entries(sup.stock || {})
                  .map(([k, v]) => `${k}:${v}`)
                  .join(", ")}
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  );
}
