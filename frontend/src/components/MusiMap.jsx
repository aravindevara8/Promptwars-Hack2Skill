import { useRef, useState } from "react";

const LAT_MIN = 17.32;
const LAT_MAX = 17.455;
const LNG_MIN = 78.32;
const LNG_MAX = 78.57;
const WIDTH = 760;
const HEIGHT = 400;
const PAD = 28;
const MIN_ZOOM = 1;
const MAX_ZOOM = 3;
const ZOOM_STEP = 0.25;

function project(lat, lng) {
  const x = PAD + ((lng - LNG_MIN) / (LNG_MAX - LNG_MIN)) * (WIDTH - PAD * 2);
  const y = HEIGHT - PAD - ((lat - LAT_MIN) / (LAT_MAX - LAT_MIN)) * (HEIGHT - PAD * 2);
  return { x: Math.round(x * 10) / 10, y: Math.round(y * 10) / 10 };
}

function buildRoutePairs(route) {
  const pairs = new Set();
  for (let i = 0; i < route.length - 1; i += 1) {
    pairs.add(`${route[i]}|${route[i + 1]}`);
    pairs.add(`${route[i + 1]}|${route[i]}`);
  }
  return pairs;
}

function clampPan(pan, nextZoom) {
  const vw = WIDTH / nextZoom;
  const vh = HEIGHT / nextZoom;
  const maxX = Math.max(0, WIDTH - vw);
  const maxY = Math.max(0, HEIGHT - vh);
  return {
    x: Math.min(maxX, Math.max(0, pan.x)),
    y: Math.min(maxY, Math.max(0, pan.y)),
  };
}

export default function MusiMap({ graph, hazards, activePlan, vehicles, suppliers }) {
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const dragOriginRef = useRef(null);

  const nodes = graph?.nodes || [];
  const edges = graph?.edges || [];
  const nodeById = Object.fromEntries(nodes.map((n) => [n.id, n]));

  const blockedSet = new Set();
  for (const h of hazards || []) {
    for (const eid of h.blocked_edges || []) {
      blockedSet.add(eid);
    }
  }

  const activeRoutePairs = buildRoutePairs(activePlan?.route || []);
  const prevRoutePairs = buildRoutePairs(activePlan?.previous_route || []);

  // Simplified Musi River path (West Gandipet -> Puranapul -> Nayapul -> Chaderghat -> Nagole)
  const riverCoords = [
    [17.386, 78.329],
    [17.377, 78.414],
    [17.367, 78.458],
    [17.371, 78.477],
    [17.374, 78.493],
    [17.373, 78.517],
    [17.377, 78.557],
  ];
  const riverPoints = riverCoords
    .map(([lat, lng]) => {
      const p = project(lat, lng);
      return `${p.x},${p.y}`;
    })
    .join(" ");

  function applyZoom(targetZoom) {
    const clamped = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, Math.round(targetZoom * 100) / 100));
    const prevW = WIDTH / zoom;
    const prevH = HEIGHT / zoom;
    const nextW = WIDTH / clamped;
    const nextH = HEIGHT / clamped;
    const centerX = pan.x + prevW / 2;
    const centerY = pan.y + prevH / 2;
    setZoom(clamped);
    setPan(clampPan({ x: centerX - nextW / 2, y: centerY - nextH / 2 }, clamped));
  }

  function handleResetZoom() {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  }

  function handlePointerDown(event) {
    if (zoom <= 1) return;
    setDragging(true);
    dragOriginRef.current = {
      clientX: event.clientX,
      clientY: event.clientY,
      startPan: pan,
      rectWidth: event.currentTarget.getBoundingClientRect().width || WIDTH,
      rectHeight: event.currentTarget.getBoundingClientRect().height || HEIGHT,
    };
  }

  function handlePointerMove(event) {
    if (!dragging || !dragOriginRef.current) return;
    const { clientX, clientY, startPan, rectWidth, rectHeight } = dragOriginRef.current;
    const vw = WIDTH / zoom;
    const vh = HEIGHT / zoom;
    const dx = ((event.clientX - clientX) / rectWidth) * vw;
    const dy = ((event.clientY - clientY) / rectHeight) * vh;
    setPan(clampPan({ x: startPan.x - dx, y: startPan.y - dy }, zoom));
  }

  function handlePointerEnd() {
    setDragging(false);
    dragOriginRef.current = null;
  }

  function handleWheel(event) {
    event.preventDefault();
    const delta = event.deltaY < 0 ? ZOOM_STEP : -ZOOM_STEP;
    applyZoom(zoom + delta);
  }

  const vw = WIDTH / zoom;
  const vh = HEIGHT / zoom;

  return (
    <section className="panel" aria-labelledby="map-heading">
      <div className="panel-header">
        <h2 id="map-heading">Example Network Map: Musi River Concept (Simulated)</h2>
        <div className="map-toolbar">
          <div className="zoom-controls" role="group" aria-label="Map zoom controls">
            <button
              type="button"
              className="btn-secondary btn-compact"
              aria-label="Zoom out map"
              disabled={zoom <= MIN_ZOOM}
              onClick={() => applyZoom(zoom - ZOOM_STEP)}
            >
              -
            </button>
            <span className="zoom-readout" aria-live="polite">
              {Math.round(zoom * 100)}%
            </span>
            <button
              type="button"
              className="btn-secondary btn-compact"
              aria-label="Zoom in map"
              disabled={zoom >= MAX_ZOOM}
              onClick={() => applyZoom(zoom + ZOOM_STEP)}
            >
              +
            </button>
            <button
              type="button"
              className="btn-secondary btn-compact"
              aria-label="Reset map zoom"
              disabled={zoom === 1 && pan.x === 0 && pan.y === 0}
              onClick={handleResetZoom}
            >
              Reset
            </button>
          </div>
          <span className="legend-row" aria-label="Map legend">
            <span className="legend-item"><span className="swatch swatch-route" /> Safe route</span>
            <span className="legend-item"><span className="swatch swatch-prev" /> Prior route</span>
            <span className="legend-item"><span className="swatch swatch-hazard" /> Flooded / blocked</span>
          </span>
        </div>
      </div>

      <div
        className={`svg-wrap ${zoom > 1 ? "pannable" : ""} ${dragging ? "dragging" : ""}`}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerEnd}
        onPointerLeave={handlePointerEnd}
        onWheel={handleWheel}
      >
        <svg
          viewBox={`${pan.x} ${pan.y} ${vw} ${vh}`}
          role="img"
          aria-label="Example network map based on Hyderabad Musi River road geometry with active flood zones, suppliers, vehicles, and safe delivery routes"
          className="musi-svg"
        >
          <rect x="0" y="0" width={WIDTH} height={HEIGHT} fill="#faf7f2" />
          <polyline
            points={riverPoints}
            fill="none"
            stroke="#7FB3B8"
            strokeWidth="12"
            strokeLinecap="round"
            strokeLinejoin="round"
          />

          {(hazards || []).map((hazard) => {
            if (!hazard.polygon || hazard.polygon.length < 3) return null;
            const pts = hazard.polygon
              .map(([lat, lng]) => {
                const p = project(lat, lng);
                return `${p.x},${p.y}`;
              })
              .join(" ");
            return (
              <polygon
                key={hazard.id}
                points={pts}
                fill="#C6601F"
                fillOpacity="0.16"
                stroke="#C6601F"
                strokeWidth="1.5"
                strokeDasharray="4 3"
              />
            );
          })}

          {edges.map((edge) => {
            const from = nodeById[edge.from];
            const to = nodeById[edge.to];
            if (!from || !to) return null;
            const p1 = project(from.lat, from.lng);
            const p2 = project(to.lat, to.lng);
            const isBlocked = blockedSet.has(edge.id);
            const key = `${edge.from}|${edge.to}`;
            const isActiveRoute = activeRoutePairs.has(key);
            const isPrevRoute = !isActiveRoute && prevRoutePairs.has(key);

            let stroke = "#c8d0ce";
            let strokeWidth = 1.5;
            let dash;
            if (isBlocked) {
              stroke = "#C6601F";
              strokeWidth = 2.5;
              dash = "5 3";
            } else if (isActiveRoute) {
              stroke = "#0F3D3E";
              strokeWidth = 3.5;
            } else if (isPrevRoute) {
              stroke = "#7FB3B8";
              strokeWidth = 2.2;
              dash = "4 4";
            }

            return (
              <line
                key={edge.id}
                x1={p1.x}
                y1={p1.y}
                x2={p2.x}
                y2={p2.y}
                stroke={stroke}
                strokeWidth={strokeWidth}
                strokeDasharray={dash}
              />
            );
          })}

          {nodes.map((node) => {
            const p = project(node.lat, node.lng);
            const isDestination = activePlan?.route?.[activePlan.route.length - 1] === node.id;
            const isSupplier = node.kind === "supplier";
            const supObj = suppliers?.find((s) => s.node === node.id);
            const isCut = supObj && !supObj.active;

            return (
              <g key={node.id} transform={`translate(${p.x}, ${p.y})`}>
                {isSupplier ? (
                  <polygon
                    points="0,-6 6,5 -6,5"
                    fill={isCut ? "#9ca3af" : "#2E6F73"}
                    stroke="#0A0F14"
                    strokeWidth="1"
                  />
                ) : node.kind === "hospital" ? (
                  <rect
                    x="-4.5"
                    y="-4.5"
                    width="9"
                    height="9"
                    fill="#ffffff"
                    stroke="#0F3D3E"
                    strokeWidth="2"
                  />
                ) : (
                  <circle
                    r={isDestination ? 5.5 : 3.2}
                    fill={isDestination ? "#2E6F73" : "#0F3D3E"}
                    stroke="#ffffff"
                    strokeWidth="1"
                  />
                )}
                {(node.kind !== "junction" || isDestination || zoom >= 1.5) && (
                  <text x="7" y="3" fontSize={zoom >= 1.75 ? "7.5" : "9.5"} fill="#0A0F14">
                    {node.name.replace(" (Simulated)", "")}
                  </text>
                )}
              </g>
            );
          })}

          {(vehicles || []).map((veh) => {
            const currId = veh.current_node || veh.node;
            const node = nodeById[currId];
            if (!node) return null;
            const p = project(node.lat, node.lng);
            return (
              <g key={veh.id} transform={`translate(${p.x}, ${p.y - 11})`}>
                <rect
                  x="-18"
                  y="-9"
                  width="36"
                  height="16"
                  rx="8"
                  fill={veh.status === "en_route" ? "#2E6F73" : "#0A0F14"}
                />
                <text x="0" y="2.5" textAnchor="middle" fontSize="8.5" fill="#ffffff">
                  {veh.id}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      <div className="map-text-mirror" aria-label="Text summary of map state">
        <h3>Map Text Mirror (Accessible Equivalent)</h3>
        <div className="mirror-grid">
          <div>
            <h4>Active Flood Hazards ({hazards?.length || 0})</h4>
            {hazards && hazards.length > 0 ? (
              <ul className="compact-list">
                {hazards.map((h) => (
                  <li key={h.id} className="hazard-text">
                    Zone {h.zone} ({h.severity}): {h.blocked_edges.length} blocked edge(s), source: {h.source} (simulated)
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
                <strong>{activePlan.id}</strong>: {activePlan.route.join(" -> ")} ({activePlan.eta_minutes} min)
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
                .join("; ")}.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
