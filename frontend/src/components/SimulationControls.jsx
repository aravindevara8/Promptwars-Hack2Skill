import { useState } from "react";

const ZONES = ["Z1", "Z2", "Z3", "Z4", "Z5"];

export default function SimulationControls({
  suppliers,
  aiDisabled,
  onAddFlood,
  onToggleSupplier,
  onToggleAi,
  onReset,
  busy,
}) {
  const [zone, setZone] = useState("Z3");
  const [supplierId, setSupplierId] = useState(suppliers?.[0]?.id || "sup_begum");

  const activeSupplierValue =
    suppliers?.some((s) => s.id === supplierId) ? supplierId : suppliers?.[0]?.id || "";
  const chosenSupplier = suppliers?.find((s) => s.id === activeSupplierValue);

  return (
    <section className="panel" aria-labelledby="sim-controls-heading">
      <h2 id="sim-controls-heading">Simulation Controls (Simulated Events)</h2>
      <div className="sim-grid">
        <div className="field-inline">
          <div className="field">
            <label htmlFor="sim-zone">Flood zone</label>
            <select id="sim-zone" value={zone} onChange={(e) => setZone(e.target.value)}>
              {ZONES.map((z) => (
                <option key={z} value={z}>
                  Zone {z} {z === "Z3" ? "(Chaderghat & Moosarambagh)" : ""}
                </option>
              ))}
            </select>
          </div>
          <button
            type="button"
            className="btn-danger"
            disabled={busy}
            onClick={() => onAddFlood(zone)}
          >
            Add Simulated Flood
          </button>
        </div>

        <div className="field-inline">
          <div className="field">
            <label htmlFor="sim-supplier">Supplier depot</label>
            <select
              id="sim-supplier"
              value={activeSupplierValue}
              onChange={(e) => setSupplierId(e.target.value)}
            >
              {(suppliers || []).map((sup) => (
                <option key={sup.id} value={sup.id}>
                  {sup.name} ({sup.active ? "Active" : "Cut off"})
                </option>
              ))}
            </select>
          </div>
          <button
            type="button"
            className="btn-secondary"
            disabled={busy || !activeSupplierValue}
            onClick={() => onToggleSupplier(activeSupplierValue)}
          >
            {chosenSupplier && !chosenSupplier.active ? "Restore Supplier" : "Cut Off Supplier"}
          </button>
        </div>

        <div className="action-row">
          <button
            type="button"
            className="btn-secondary"
            role="switch"
            aria-checked={aiDisabled}
            disabled={busy}
            onClick={() => onToggleAi(!aiDisabled)}
          >
            Disable AI: {aiDisabled ? "ON (Fallback)" : "OFF (Gemini)"}
          </button>
          <button
            type="button"
            className="btn-secondary"
            disabled={busy}
            onClick={onReset}
          >
            Reset Demo
          </button>
        </div>
      </div>
    </section>
  );
}
