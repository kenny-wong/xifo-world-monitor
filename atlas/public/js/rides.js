// The teleporters, portals, ladders, lifts and doors a route may use: what game/rides.json (tools/extract_warps.py, which
// tells the format) means for travel.js. DOM-free.

// seconds for each kind, and what its note adds: clicking the Pincerstone first, getting and trading a Giant Scale, a
// second try where the landing is not always the same, a Memory Receptacle to beat
export const RIDE_TIMES = { warp: 15, door: 15, ladder: 15, lift: 40, boat: 60 };
export const NOTE_TIMES = { pincer: 30, scale: 120, random: 120, plate: 0, stream: 120, cop: 0 };

// raw: rides.json; zones: Map id -> area; graph: routes.js buildGraph.
// { list: [{ from, to, kind, time, need, note }] with from and to { zone, x, y, z, map, grid },
//   known: Set of the areas one really gets to from their parent area and back: the "entry" between them was a guess,
//   direct: Set of "a>b", areas a teleporter joins: a way between them whose place is not known is that one }
export function readRides(raw, zones, graph) {
  const place = (zone, [x, y, z, map, grid]) => ({ zone, x, y, z, map, grid });
  const list = [];
  for (const [id, rows] of Object.entries(raw || {})) {
    for (const r of rows) {
      if (!zones.has(Number(id)) || !zones.has(r.to)) continue;
      const time = (RIDE_TIMES[r.kind] ?? RIDE_TIMES.door) + (NOTE_TIMES[r.note] ?? 0);
      list.push({ from: place(Number(id), r.at), to: place(r.to, r.land), kind: r.kind, time, need: r.need || null, note: r.note || null });
    }
  }
  const free = new Map();
  for (const r of list) {
    if (!r.need && r.from.zone !== r.to.zone) (free.get(r.from.zone) || free.set(r.from.zone, new Set()).get(r.from.zone)).add(r.to.zone);
  }
  // the areas one gets to from an area without a guess
  const reached = (from) => {
    const seen = new Set([from]), todo = [from];
    while (todo.length) {
      const id = todo.pop();
      const ways = (graph.get(id) || []).filter((w) => w.kind !== "entry").map((w) => w.to);
      for (const to of [...ways, ...(free.get(id) || [])]) if (!seen.has(to)) seen.add(to), todo.push(to);
    }
    return seen;
  };
  const known = new Set();
  for (const [id, ways] of graph) {
    const parent = zones.get(id)?.parent;
    if (ways.some((w) => w.to === parent && w.kind === "entry") && reached(parent).has(id) && reached(id).has(parent)) known.add(id);
  }
  return { list, known, direct: new Set([...free].flatMap(([a, all]) => [...all].map((b) => `${a}>${b}`))) };
}
