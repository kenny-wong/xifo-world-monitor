// The warp light of the Live Players tab (monitor 2.97.0), free of the DOM so it can be tested: who arrived, left or
// jumped between two reads of the map. Walking or riding into the next area is not a jump, nor is a boat or an airship;
// turning up anywhere else is (Warp, Teleport, a Home Point). The map cannot see how somebody travelled.

// how long a read stays something to compare with: after longer (the tab was closed) the changes are not news
export const FRESH_MS = 20000;
// more changes than this at once is the game starting or stopping, not somebody arriving
export const MANY_PLAYERS = 12, MANY_BOTS = 40;

// Area id -> the areas next to it: zone lines, the ships' and airships' ports and rides, and an area's parent (where
// it is entered from) unless that way is a warp (data: zones.json).
export function nextAreas(data) {
  const next = new Map();
  const join = (a, b) => {
    for (const [from, to] of [[a, b], [b, a]]) {
      if (!next.has(from)) next.set(from, new Set());
      next.get(from).add(to);
    }
  };
  for (const [a, b] of data.links || []) join(a, b);
  for (const [a, b, , rides] of data.ships || []) {
    join(a, b);
    for (const ride of rides || []) {
      join(a, ride);
      join(b, ride);
    }
  }
  const warps = new Set((data.entrances || []).flatMap(([a, b]) => [`${a} ${b}`, `${b} ${a}`]));
  for (const z of data.zones || []) if (z.parent != null && !warps.has(`${z.id} ${z.parent}`)) join(z.id, z.parent);
  return next;
}

// was, is: Map id -> { zone, off?, ... } (off: shown as offline). -> [{ id, dir: "in" | "out", why, row }], why one of
// "online", "loggedOut", "left" (gone from the map altogether) and "moved" (an "out" at the old spot and an "in" at
// the new one).
export function warpEvents(was, is, next) {
  const events = [];
  for (const [id, row] of is) {
    if (row.off) continue;
    const old = was.get(id);
    if (!old || old.off) events.push({ id, dir: "in", why: "online", row });
    else if (old.zone !== row.zone && !next.get(old.zone)?.has(row.zone)) events.push({ id, dir: "out", why: "moved", row: old }, { id, dir: "in", why: "moved", row });
  }
  for (const [id, old] of was) {
    if (old.off) continue;
    const row = is.get(id);
    if (!row || row.off) events.push({ id, dir: "out", why: row ? "loggedOut" : "left", row: old });
  }
  return events;
}

// when a bot of a whole wave comes in (seconds): scattered over 1.3 s, the same for the same place in the list
export const scatter = (i) => Math.round(((i * 0.6180339) % 1) * 130) / 100;
