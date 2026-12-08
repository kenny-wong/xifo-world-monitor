// How to get from one area to another: a graph of the ways between areas and the cheapest route, free of the DOM.

// What each way costs: walking through a zone line is cheapest; a ship or a warp counts as a few walks;
// "entry" (an area entered from its parent by an NPC, a battlefield entrance or a warp) is a last resort.
export const WAY_COST = { walk: 1, door: 1, device: 2, maw: 2, vortex: 2, boat: 3, airship: 3, waypoint: 3, portal: 3, entry: 4 };

// Map area id -> [{ to, kind, via?, note? }], both directions for every way.
// data: zones.json ({ zones, links, ships, entrances }); parents link the areas that have no other way in.
export function buildGraph(data) {
  const g = new Map(data.zones.map((z) => [z.id, []]));
  const add = (a, b, way) => {
    if (!g.has(a) || !g.has(b) || a === b) return;
    if (g.get(a).some((w) => w.to === b && w.kind === way.kind)) return;
    g.get(a).push({ to: b, ...way });
    g.get(b).push({ to: a, ...way });
  };
  for (const [a, b] of data.links || []) add(a, b, { kind: "walk" });
  for (const [a, b, kind, via] of data.ships || []) add(a, b, { kind, via });
  for (const [a, b, kind, en, ja] of data.entrances || []) add(a, b, { kind, note: { en, ja } });
  for (const z of data.zones) {
    if (z.parent != null && !g.get(z.id).some((w) => w.to === z.parent)) add(z.id, z.parent, { kind: "entry" });
  }
  return g;
}

// The cheapest route: [{ id, kind?, via?, note? }], the first step the start (no kind), each next step how it is
// reached from the one before. null when there is no way; [{ id }] when from === to.
export function findRoute(graph, from, to) {
  if (!graph.has(from) || !graph.has(to)) return null;
  const dist = new Map([[from, 0]]);
  const prev = new Map();
  const open = new Set([from]);
  const done = new Set();
  while (open.size) {
    let cur = null;
    for (const id of open) if (cur == null || dist.get(id) < dist.get(cur)) cur = id;
    open.delete(cur);
    if (cur === to) break;
    done.add(cur);
    for (const w of graph.get(cur)) {
      if (done.has(w.to)) continue;
      const d = dist.get(cur) + (WAY_COST[w.kind] ?? 2);
      if (!dist.has(w.to) || d < dist.get(w.to)) {
        dist.set(w.to, d);
        prev.set(w.to, { from: cur, way: w });
        open.add(w.to);
      }
    }
  }
  if (!dist.has(to)) return null;
  const steps = [];
  for (let id = to; id !== from; id = prev.get(id).from) {
    const { way } = prev.get(id);
    steps.unshift({ id, kind: way.kind, ...(way.via ? { via: way.via } : {}), ...(way.note ? { note: way.note } : {}) });
  }
  return [{ id: from }, ...steps];
}

// The exits of an area towards another: exits[from] = [[to, map, px, py, grid, kind], ...] -> the matching rows.
export function exitsTowards(exits, from, to) {
  return (exits?.[from] || []).filter((e) => e[0] === to);
}

// The marker areas that matter for getting around, so the zoomed-out map keeps them (and their connections):
// field areas the base map does not draw (Ru'Aun Gardens, the past areas...), and areas that join two or more main
// areas (a tunnel between two fields, the Hall of the Gods between Ro'Maeve and Ru'Aun Gardens). Main = drawn, a
// city or a field. graph from buildGraph; parent "entry" ways don't count (they are not real ways through).
export function throughAreas(zones, graph) {
  const byId = new Map(zones.map((z) => [z.id, z]));
  const main = (z) => !!z && (!!z.shape || z.kind === "city" || z.kind === "field");
  const out = new Set();
  for (const z of zones) {
    if (!z.at || z.shape || z.kind === "city") continue;
    if (z.kind === "field") {
      out.add(z.id);
      continue;
    }
    const mains = new Set((graph.get(z.id) || []).filter((w) => w.kind !== "entry" && main(byId.get(w.to))).map((w) => w.to));
    if (mains.size >= 2) out.add(z.id);
  }
  return out;
}
