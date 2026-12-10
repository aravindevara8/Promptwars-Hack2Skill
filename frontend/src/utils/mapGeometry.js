export const MAP_WIDTH = 760;
export const MAP_HEIGHT = 400;
export const MIN_ZOOM = 1;
export const MAX_ZOOM = 3;
export const ZOOM_STEP = 0.25;

const LAT_MIN = 17.32;
const LAT_MAX = 17.455;
const LNG_MIN = 78.32;
const LNG_MAX = 78.57;
const PAD = 28;

export const MUSI_RIVER_COORDS = [
  [17.386, 78.329],
  [17.377, 78.414],
  [17.367, 78.458],
  [17.371, 78.477],
  [17.374, 78.493],
  [17.373, 78.517],
  [17.377, 78.557],
];

/** Project WGS84 coordinates onto the SVG map canvas. */
export function projectCoord(lat, lng) {
  const x = PAD + ((lng - LNG_MIN) / (LNG_MAX - LNG_MIN)) * (MAP_WIDTH - PAD * 2);
  const y = MAP_HEIGHT - PAD - ((lat - LAT_MIN) / (LAT_MAX - LAT_MIN)) * (MAP_HEIGHT - PAD * 2);
  return { x: Math.round(x * 10) / 10, y: Math.round(y * 10) / 10 };
}

/** Build a lookup set of undirected node-pair keys for a route path. */
export function buildRoutePairs(route) {
  const pairs = new Set();
  for (let i = 0; i < route.length - 1; i += 1) {
    pairs.add(`${route[i]}|${route[i + 1]}`);
    pairs.add(`${route[i + 1]}|${route[i]}`);
  }
  return pairs;
}

/** Clamp pan offsets so the SVG viewBox stays within map boundaries. */
export function clampPan(pan, nextZoom) {
  const vw = MAP_WIDTH / nextZoom;
  const vh = MAP_HEIGHT / nextZoom;
  const maxX = Math.max(0, MAP_WIDTH - vw);
  const maxY = Math.max(0, MAP_HEIGHT - vh);
  return {
    x: Math.min(maxX, Math.max(0, pan.x)),
    y: Math.min(maxY, Math.max(0, pan.y)),
  };
}
