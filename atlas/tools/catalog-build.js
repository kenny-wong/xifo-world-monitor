// Merge the area list, the hand-placed points and the traced shapes into one catalogue.
import { centroid } from "../public/js/catalog.js";

// Spread n markers around an anchor so they don't sit on one another.
export function ringPositions(anchor, n, first = 46, step = 30) {
  const out = [];
  let ring = 0, placed = 0;
  while (placed < n) {
    const r = first + ring * step;
    const slots = Math.max(6, Math.floor((2 * Math.PI * r) / 34));
    const take = Math.min(slots, n - placed);
    for (let i = 0; i < take; i++) {
      const a = -Math.PI / 2 + (2 * Math.PI * i) / slots + ring * 0.4;
      out.push([Math.round(anchor[0] + r * Math.cos(a)), Math.round(anchor[1] + r * Math.sin(a))]);
    }
    placed += take;
    ring++;
  }
  return out;
}

// Distance from point p to segment a-b.
function segDist([px, py], [ax, ay], [bx, by]) {
  const dx = bx - ax, dy = by - ay;
  const t = dx || dy ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy))) : 0;
  return Math.hypot(px - (ax + t * dx), py - (ay + t * dy));
}
const edgeDist = (p, rings) => {
  let best = Infinity;
  for (const r of rings) for (let i = 0; i < r.length; i++) best = Math.min(best, segDist(p, r[i], r[(i + 1) % r.length]));
  return best;
};

// Where two drawn areas meet: the middle of their shared border (the vertices of each lying within `touch` px of the
// other's outline, the one nearest their average), else the midpoint of the closest vertices when they are less
// than `near` px apart, else null (they don't touch on the map).
export function borderPoint(a, b, touch = 10, near = 80) {
  const shared = [];
  for (const [mine, theirs] of [[a, b], [b, a]]) for (const r of mine) for (const p of r) if (edgeDist(p, theirs) <= touch) shared.push(p);
  if (shared.length) {
    const mx = shared.reduce((s, p) => s + p[0], 0) / shared.length, my = shared.reduce((s, p) => s + p[1], 0) / shared.length;
    let best = shared[0];
    for (const p of shared) if (Math.hypot(p[0] - mx, p[1] - my) < Math.hypot(best[0] - mx, best[1] - my)) best = p;
    return [Math.round(best[0]), Math.round(best[1])];
  }
  let best = null, bd = Infinity;
  for (const ra of a) for (const p of ra) for (const rb of b) for (const q of rb) {
    const d = Math.hypot(p[0] - q[0], p[1] - q[1]);
    if (d < bd) [bd, best] = [d, [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2]];
  }
  return bd <= near ? [Math.round(best[0]), Math.round(best[1])] : null;
}

// tools/map-fits.json -> Map(zone id -> [ax, bx, az, bz]): the hand-made fits, else the tool's unless rejected.
export function fitsByZone(fits) {
  const out = new Map();
  if (!fits) return out;
  const reject = new Set((fits.reject || []).map(Number));
  const ok = (f) => Array.isArray(f) && f.length >= 4 && f.slice(0, 4).every(Number.isFinite);
  for (const [id, f] of Object.entries(fits.fits || {})) if (!reject.has(Number(id)) && ok(f)) out.set(Number(id), f.slice(0, 4));
  for (const [id, f] of Object.entries(fits.manual || {})) if (ok(f)) out.set(Number(id), f.slice(0, 4));
  return out;
}

export function buildCatalog(areas, places, shapesFile, links = [], { ships = [], entrances = [], fits = null, exits = null } = {}) {
  const shapes = shapesFile.shapes || {};
  const fitOf = fitsByZone(fits);
  const byId = new Map(areas.map((a) => [String(a.id), a]));
  const byName = new Map(areas.map((a) => [a.name.toLowerCase(), a]));
  const zones = [];
  const anchorOf = new Map();
  for (const a of areas) {
    const id = String(a.id);
    const z = {
      id: a.id,
      name: a.name,
      exp: a.expansion,
      kind: a.kind,
      region: a.region || null,
      released: a.released || null,
      note: a.note || null,
    };
    if (a.aka && a.aka.length) z.aka = a.aka;
    const find = (ref) => byId.get(String(ref)) || byName.get(String(ref).toLowerCase());
    if (a.parent) {
      const p = find(a.parent);
      if (p && p.id !== a.id) z.parent = p.id;
    }
    if (a.near) {
      const n = find(a.near); // placed beside this zone, without being part of it
      if (n && n.id !== a.id) z.besideOf = n.id;
    }
    if (shapes[id]) {
      z.shape = shapes[id];
      const c = centroid(z.shape);
      z.at = [Math.round(c.x), Math.round(c.y)];
    }
    if (places.points && places.points[id]) z.at = places.points[id];
    if (fitOf.has(a.id)) z.fit = fitOf.get(a.id); // game x, z -> world (tools/fit_maps.py)
    if (z.at) anchorOf.set(a.id, z.at);
    zones.push(z);
  }
  // areas with no place of their own go around their parent (following chains of parents)
  const anchor = (z, seen = new Set()) => {
    if (anchorOf.has(z.id)) return anchorOf.get(z.id);
    const up = z.parent ?? z.besideOf;
    if (up == null || seen.has(z.id)) return null;
    seen.add(z.id);
    const p = zones.find((o) => o.id === up);
    return p ? anchor(p, seen) : null;
  };
  const groups = new Map();
  for (const z of zones) {
    if (z.at) continue;
    const at = anchor(z);
    if (!at) continue;
    const key = at.join(",");
    if (!groups.has(key)) groups.set(key, { at, list: [] });
    groups.get(key).list.push(z);
  }
  for (const { at, list } of groups.values()) {
    list.sort((a, b) => a.id - b.id);
    const pos = ringPositions(at, list.length);
    list.forEach((z, i) => {
      z.at = pos[i];
      z.near = true; // placed beside its parent, not at a mapped spot
    });
  }
  zones.sort((a, b) => a.id - b.id);
  // a past ([S]) area placed beside its present-day area shares that area's drawing on the base map (the same
  // layout and game coordinates): twin = the present-day area, twinFit = its fit, used to place the past area's ways
  for (const z of zones) {
    const p = z.besideOf != null ? zones.find((o) => o.id === z.besideOf) : null;
    if (!p || z.fit || z.name !== `${p.name} [S]`) continue;
    z.twin = p.id;
    if (p.fit) z.twinFit = p.fit;
  }
  // an Abyssea area is its field's parallel world, the same layout and game coordinates (Abyssea - Konschtat is
  // Konschtat Highlands): layoutFit = the field's fit, so its NMs stand at their spots on the field's drawing instead
  // of in a ring of 20 cards round its marker (rings that wide crossed over one another across the whole map)
  for (const z of zones) {
    const p = z.region === "Abyssea" && !z.fit && z.parent != null ? zones.find((o) => o.id === z.parent) : null;
    if (p?.fit) z.layoutFit = p.fit;
  }
  // where each way out of an area is, in game coordinates: gates [[to, x, z, kind, ax?, az?]] (tools/links.json exits,
  // ax / az where a zone line lands you in the next area;
  // the page puts them on the world map with zone.fit, else inside the outline by the area's extent)
  const known = new Set(zones.map((z) => z.id));
  for (const z of zones) {
    const rows = (exits?.[z.id] || []).filter((e) => e[0] !== z.id && known.has(e[0]));
    if (rows.length) z.gates = rows.map(([to, x, , gz, kind, ...at]) => [to, x, gz, kind, ...at]);
  }
  // zone-line links between two areas that are both in the catalogue
  const ids = new Set(zones.map((z) => z.id));
  // each link with where the two areas meet on the map, when both are drawn and touch: [a, b] or [a, b, [x, y]]
  const byIdZ = new Map(zones.map((z) => [z.id, z]));
  const kept = links.filter(([a, b]) => a !== b && ids.has(a) && ids.has(b)).map(([a, b]) => {
    const za = byIdZ.get(a), zb = byIdZ.get(b);
    const at = za.shape && zb.shape ? borderPoint(za.shape, zb.shape) : null;
    return at ? [a, b, at] : [a, b];
  });
  // boats and airships between two ports (with the voyage areas between), and hand-written entrances
  const both = ([a, b]) => ids.has(a) && ids.has(b) && a !== b;
  return {
    width: shapesFile.width,
    height: shapesFile.height,
    zones,
    links: kept,
    ships: ships.filter(both).map(([a, b, kind, via]) => [a, b, kind, (via || []).filter((v) => ids.has(v))]),
    entrances: entrances.filter(both),
  };
}
