// Where the ways between two areas actually are on the world map (each zone line, ship door, maw...), free of the DOM.
// zone.gates = [[to, x, z, kind]] in game coordinates (zones.json, from the server's zone lines).
import { bbox } from "./catalog.js";
import { fitPoint, placeOnShape } from "./mobs.js";

// One way out on the world map: { at, exact } (exact when the area's drawing is fitted to the game), else null.
// ext: the area's extent in game coordinates (game/mobs.json), for drawn areas without a fit. A past ([S]) area
// shown as a marker is placed on its present-day twin's drawing (zone.twinFit: the same layout and coordinates),
// where the base map draws the past era's connections.
export function gateSpot(zone, x, z, ext) {
  const f = fitPoint(zone?.fit || zone?.twinFit, x, z);
  if (f) return { at: f, exact: true };
  if (zone?.shape) {
    const p = placeOnShape(ext, bbox(zone.shape), zone.shape, zone.at, x, z);
    if (p) return { at: p, exact: false };
  }
  return null;
}

const dist = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]);
const nearest = (list, p) => list.reduce((best, s) => (!best || dist(s.at, p) < dist(best.at, p) ? s : best), null);
const SAME_LINE = 40; // game units: a line back that starts this close to where a line lands you is its other end
const SAME_WAY = 1.5; // base-map px: two ways with both ends this close are one

// Every way out of an area placed once: [spot | null] in the order of zone.gates (cached per area). Roughly placed
// spots (no fit) that fall on one another are set a little apart, so each way out keeps its own dot.
const spotCache = new WeakMap();
function spotsOf(zone, ext) {
  const hit = spotCache.get(zone);
  if (hit && hit.ext === ext) return hit.spots;
  const spots = [];
  let moved = 0;
  for (const [, x, z] of zone.gates || []) {
    const s = gateSpot(zone, x, z, ext);
    if (s && !s.exact && spots.some((o) => o && dist(o.at, s.at) < 5)) {
      const a = (moved++ * 2 * Math.PI) / 5;
      s.at = [Math.round(s.at[0] + Math.cos(a) * 8), Math.round(s.at[1] + Math.sin(a) * 8)];
    }
    spots.push(s);
  }
  spotCache.set(zone, { ext, spots });
  return spots;
}

// The ways from one area to another of the given kinds (a Set, or null for any): [{ x, z, from: spot, land: [x, z] |
// null }], spot from gateSpot (null when the area can't place it), land = where a zone line lands you in the next area.
export function gateLines(zone, to, kinds, ext) {
  const out = [];
  const spots = zone?.gates ? spotsOf(zone, ext) : [];
  (zone?.gates || []).forEach(([t, x, z, kind, ax, az], i) => {
    if (t !== to || (kinds && !kinds.has(kind))) return;
    out.push({ x, z, from: spots[i], land: ax != null && az != null ? [ax, az] : null });
  });
  return out;
}

// The actual ways between areas za and zb: [{ a, b }] with an end in za and one in zb ({ at, exact, anchor?,
// landing? }), or null when there is none to draw. Every way out of either area is the end of exactly one pair, so
// an area drawn on the map shows as many ends as it has ways out. Each zone line goes from where it is to the line
// back that starts where it lands you; with no line back there, to its landing place (`landing`: not a way out, so
// it gets no dot); without a landing place (ship doors, maws), to the nearest way back. An area that can't place its
// ways (a marker, or a drawing without a fit or extent) stands in as its own point (`anchor`).
export function gateLinks(za, zb, kinds, extOf = () => null) {
  const anchorOf = (zone) => (zone.at ? { at: zone.at, exact: false, anchor: true } : null);
  const anchorA = anchorOf(za), anchorB = anchorOf(zb);
  const LA = gateLines(za, zb.id, kinds, extOf(za.id)), LB = gateLines(zb, za.id, kinds, extOf(zb.id));
  if (!LA.length && !LB.length) return null;
  // between an area and its own past twin (the Cavernous Maws) the twin is its marker: both ends would be one spot
  const EA = LA.map((l) => (za.twin === zb.id ? null : l.from) || anchorA);
  const EB = LB.map((l) => (zb.twin === za.id ? null : l.from) || anchorB);
  const pairs = [];
  const usedB = new Set();
  // the far end of a line from one side
  const farEnd = (line, start, other, otherLines, otherEnds, otherExt, anchor, used) => {
    if (line.land) {
      let best = -1, bd = SAME_LINE;
      otherLines.forEach((o, i) => {
        const d = Math.hypot(o.x - line.land[0], o.z - line.land[1]);
        if (d < bd && otherEnds[i]) {
          bd = d;
          best = i;
        }
      });
      if (best >= 0) {
        used?.add(best);
        return otherEnds[best];
      }
      const s = gateSpot(other, line.land[0], line.land[1], otherExt);
      if (s) return { ...s, landing: true };
    }
    const placed = otherEnds.filter((o) => o && !o.anchor);
    if (placed.length) {
      const n = nearest(placed, start.at);
      used?.add(otherEnds.indexOf(n));
      return n;
    }
    return anchor;
  };
  LA.forEach((line, i) => {
    const a = EA[i];
    if (!a) return;
    const b = farEnd(line, a, zb, LB, EB, extOf(zb.id), anchorB, usedB);
    if (b) pairs.push({ a, b });
  });
  LB.forEach((line, i) => {
    const b = EB[i];
    if (!b || usedB.has(i)) return;
    const a = farEnd(line, b, za, LA, EA, extOf(za.id), anchorA, null);
    if (a) pairs.push({ a, b });
  });
  // the same way twice (two lines between two markers) once
  const out = [];
  for (const p of pairs) {
    if (!out.some((o) => dist(o.a.at, p.a.at) < SAME_WAY && dist(o.b.at, p.b.at) < SAME_WAY)) out.push(p);
  }
  return out.length ? out : null;
}

// Ways that follow a line drawn on the base map (data/roads.json, tools/make_roads.py): rows [ax, ay, bx, by, [x, y,
// x, y, ...]] hold a pair's two ends as gateLinks places them and the drawn line. A matching pair gets `road`
// ([[x, y], ...] from its a end to its b end) and its ends moved to the line's ends, where the areas are really left.
export function applyRoads(pairs, rows, tol = 0.6) {
  if (!pairs || !rows?.length) return pairs;
  const near = (p, x, y) => Math.abs(p[0] - x) <= tol && Math.abs(p[1] - y) <= tol;
  return pairs.map((p) => {
    const row = rows.find(([ax, ay, bx, by]) => near(p.a.at, ax, ay) && near(p.b.at, bx, by));
    const flat = row?.[4];
    if (!flat || flat.length < 4) return p;
    const road = [];
    for (let i = 0; i + 1 < flat.length; i += 2) road.push([flat[i], flat[i + 1]]);
    return { a: { ...p.a, at: road[0], exact: true }, b: { ...p.b, at: road[road.length - 1], exact: true }, road };
  });
}

// The middle of a pair (where a route crosses from one area into the next).
export const pairMid = ({ a, b }) => [(a.at[0] + b.at[0]) / 2, (a.at[1] + b.at[1]) / 2];

// The pair a route from `from` to `to` (points) is best taken through: the one that adds the least way.
export function bestPair(pairs, from, to) {
  let best = null, cost = Infinity;
  for (const p of pairs || []) {
    const m = pairMid(p);
    const c = dist(from, m) + dist(m, to);
    if (c < cost) {
      cost = c;
      best = p;
    }
  }
  return best;
}
