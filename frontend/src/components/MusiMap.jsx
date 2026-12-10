import { useRef, useState } from "react";
import MapTextMirror from "./MapTextMirror";
import {
  MAP_HEIGHT,
  MAP_WIDTH,
  MAX_ZOOM,
  MIN_ZOOM,
  MUSI_RIVER_COORDS,
  ZOOM_STEP,
  buildRoutePairs,
  clampPan,
  projectCoord,
} from "../utils/mapGeometry";

function edgeStyle(edge, blockedSet, activeRoutePairs, prevRoutePairs) {
  if (blockedSet.has(edge.id)) {
    return { stroke: "#C6601F", strokeWidth: 2.5, dash: "5 3" };
  }
  const key = `${edge.from}|${edge.to}`;
  if (activeRoutePairs.has(key)) {
    return { stroke: "#0F3D3E", strokeWidth: 3.5, dash: undefined };
  }
  if (prevRoutePairs.has(key)) {
    return { stroke: "#7FB3B8", strokeWidth: 2.2, dash: "4 4" };
  }
  return { stroke: "#c8d0ce", strokeWidth: 1.5, dash: undefined };
}

export default function MusiMap({ graph, hazards, activePlan, vehicles, suppliers }) {
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const dragOriginRef = useRef(null);

  const nodes = graph?.nodes || [];
  const edges = graph?.edges || [];
  const nodeById = Object.fromEntries(nodes.map((n) => [n.id, n]));
  const blockedSet = new Set((hazards || []).flatMap((h) => h.blocked_edges || []));
  const activeRoutePairs = buildRoutePairs(activePlan?.route || []);
  const prevRoutePairs = buildRoutePairs(activePlan?.previous_route || []);
  const riverPoints = MUSI_RIVER_COORDS.map(([lat, lng]) => {
    const p = projectCoord(lat, lng);
    return `${p.x},${p.y}`;
  }).join(" ");

  function applyZoom(targetZoom) {
    const clamped = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, Math.round(targetZoom * 100) / 100));
    const prevW = MAP_WIDTH / zoom;
    const prevH = MAP_HEIGHT / zoom;
    const nextW = MAP_WIDTH / clamped;
    const nextH = MAP_HEIGHT / clamped;
    setZoom(clamped);
    setPan(
      clampPan(
        { x: pan.x + prevW / 2 - nextW / 2, y: pan.y + prevH / 2 - nextH / 2 },
        clamped
      )
    );
  }

  function handlePointerDown(event) {
    if (zoom <= 1) return;
    setDragging(true);
    dragOriginRef.current = {
      clientX: event.clientX,
      clientY: event.clientY,
      startPan: pan,
      rectWidth: event.currentTarget.getBoundingClientRect().width || MAP_WIDTH,
      rectHeight: event.currentTarget.getBoundingClientRect().height || MAP_HEIGHT,
    };
  }

  function handlePointerMove(event) {
    if (!dragging || !dragOriginRef.current) return;
    const { clientX, clientY, startPan, rectWidth, rectHeight } = dragOriginRef.current;
    const dx = ((event.clientX - clientX) / rectWidth) * (MAP_WIDTH / zoom);
    const dy = ((event.clientY - clientY) / rectHeight) * (MAP_HEIGHT / zoom);
    setPan(clampPan({ x: startPan.x - dx, y: startPan.y - dy }, zoom));
  }

  function handlePointerEnd() {
    setDragging(false);
    dragOriginRef.current = null;
  }

  function handleWheel(event) {
    event.preventDefault();
    applyZoom(zoom + (event.deltaY < 0 ? ZOOM_STEP : -ZOOM_STEP));
  }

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
              title="Zoom out map"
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
              title="Zoom in map"
              disabled={zoom >= MAX_ZOOM}
              onClick={() => applyZoom(zoom + ZOOM_STEP)}
            >
              +
            </button>
            <button
              type="button"
              className="btn-secondary btn-compact"
              aria-label="Reset map zoom"
              title="Reset map zoom"
              disabled={zoom === 1 && pan.x === 0 && pan.y === 0}
              onClick={() => {
                setZoom(1);
                setPan({ x: 0, y: 0 });
              }}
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
          viewBox={`${pan.x} ${pan.y} ${MAP_WIDTH / zoom} ${MAP_HEIGHT / zoom}`}
          role="img"
          aria-label="Example network map based on Hyderabad Musi River road geometry with active flood zones, suppliers, vehicles, and safe delivery routes"
          className="musi-svg"
        >
          <title id="map-svg-title">Hyderabad Musi Flood Network Map</title>
          <desc id="map-svg-desc">
            Interactive vector graph of simulated shelters, hospitals, suppliers, vehicles, and
            flooded segments along the Musi River corridor.
          </desc>
          <rect x="0" y="0" width={MAP_WIDTH} height={MAP_HEIGHT} fill="#faf7f2" />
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
                const p = projectCoord(lat, lng);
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
            const p1 = projectCoord(from.lat, from.lng);
            const p2 = projectCoord(to.lat, to.lng);
            const style = edgeStyle(edge, blockedSet, activeRoutePairs, prevRoutePairs);
            return (
              <line
                key={edge.id}
                x1={p1.x}
                y1={p1.y}
                x2={p2.x}
                y2={p2.y}
                stroke={style.stroke}
                strokeWidth={style.strokeWidth}
                strokeDasharray={style.dash}
              />
            );
          })}

          {nodes.map((node) => {
            const p = projectCoord(node.lat, node.lng);
            const isDestination = activePlan?.route?.[activePlan.route.length - 1] === node.id;
            const supObj = suppliers?.find((s) => s.node === node.id);
            const isCut = supObj && !supObj.active;
            return (
              <g key={node.id} transform={`translate(${p.x}, ${p.y})`}>
                {node.kind === "supplier" ? (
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
            const node = nodeById[veh.current_node || veh.node];
            if (!node) return null;
            const p = projectCoord(node.lat, node.lng);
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

      <MapTextMirror
        hazards={hazards}
        activePlan={activePlan}
        nodes={nodes}
        suppliers={suppliers}
        vehicles={vehicles}
      />
    </section>
  );
}
