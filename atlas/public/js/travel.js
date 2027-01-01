// Ways to a spot on the map from where you are, with the teleports you have unlocked: walking through zone lines,
// ships and airships, home points, survival guides, waypoints, crag teleports, outposts, Runic Portals and Warp.
// Teleporters, portals, ladders and doors on the way count as well (rides.js, q.rides).
// Only the game's own ways. DOM-free. What the character has comes from the monitor: points (your unlocked ones, each
// { zone, kind, name, x, z, grid }) and can: { keys, mount, crags, warp, links, off }, every part of it optional.
// Places are { zone, x, z } in game coordinates (x east, z north); x null = somewhere in that area. Where you start and
// where you go may also tell their height y and map number, which pick the floor.
// Times are estimates in seconds. A walk follows the area's walkable ground (walk.js, q.walk); without that data it is
// a straight line made a little longer.

export const WALK_SPEED = 5; // yalms a second on foot
export const MOUNT_SPEED = 10; // on a mount (field areas only)
export const DETOUR = 1.35; // a path against the straight line
export const ACROSS = 120; // a walk whose ends are not known
const GUESS = 7200; // what a walk the ground has no way for counts for when ways are compared: as few of them as can be
export const TIMES = {
  zone: 8, tp: 15, airship: 600, boat: 1200, maw: 20, door: 20, device: 20, portal: 20, vortex: 20, waypoint: 20,
  entry: 30, spell: 35, ring: 45, scroll: 25, outpost: 20, outpost_home: 20, runic: 20,
};
export const NETWORKS = ["home", "guide", "waypoint"]; // from any point of one you can go to any other you unlocked
export const METHODS = [...NETWORKS, "crag", "warp", "outpost", "runic"];
const METHOD_OF = { outpost: "outpost", outpost_home: "outpost", runic: "runic" };

const WHITEGATE = 50, KAZHAM = 250;
const OTHER_TIMES = new Set(["wotg", "abyssea"]); // reached by Cavernous Maws

// A spot on the world map (wx, wy) as a place in the area under it, or null when the area's drawing can't tell
// (a marker): the reverse of live.js worldSpot.
export function gamePoint(zone, wx, wy, ext) {
  const fit = zone?.fit || zone?.layoutFit || zone?.twinFit;
  if (Array.isArray(fit) && fit.length === 4 && fit[0] && fit[2]) return [(wx - fit[1]) / fit[0], (wy - fit[3]) / fit[2]];
  if (!zone?.shape || !ext) return null;
  const xs = zone.shape.flat().map((p) => p[0]), ys = zone.shape.flat().map((p) => p[1]);
  const left = Math.min(...xs), top = Math.min(...ys);
  const w = Math.max(...xs) - left, h = Math.max(...ys) - top;
  if (!(w > 0 && h > 0)) return null;
  const clamp = (v) => Math.max(0, Math.min(1, v));
  const [x0, z0, x1, z1] = ext;
  return [x0 + clamp((wx - left) / w) * (x1 - x0), z1 - clamp((wy - top) / h) * (z1 - z0)];
}

// An area map's picture (px, py on 512 x 512) <-> the game, by the map table's scale and offsets.
export const fromPicture = (m, px, py) => [((px + m.offX) * 5) / m.scale, (-(py + m.offY) * 5) / m.scale];
export const toPicture = (m, x, z) => [(x * m.scale) / 5 - m.offX, (-z * m.scale) / 5 - m.offY];
// map_table.json -> { zone: [{ map, scale, offX, offY }] }
export function mapTable(raw) {
  const out = {};
  for (const [zone, map, , , scale, , offX, offY] of raw?.maps || []) {
    if (scale) (out[zone] ||= []).push({ map, scale, offX, offY });
  }
  return out;
}

// why you can't take a way, or null. can.keys = { airship, kazham, boarding, adoulin }
function needs(way, a, b, can) {
  const has = can?.keys || {};
  if (way === "airship") {
    if (a === KAZHAM || b === KAZHAM) return has.kazham ? null : "kazham";
    return has.airship ? null : "airship";
  }
  if (way === "boat" && (a === WHITEGATE || b === WHITEGATE)) return has.boarding ? null : "boarding";
  if (way === "waypoint") return has.adoulin ? null : "adoulin";
  return null;
}

class Heap {
  constructor() {
    this.a = [];
  }
  push(d, v) {
    const a = this.a;
    a.push([d, v]);
    for (let i = a.length - 1; i > 0; ) {
      const p = (i - 1) >> 1;
      if (a[p][0] <= a[i][0]) break;
      [a[p], a[i]] = [a[i], a[p]];
      i = p;
    }
  }
  pop() {
    const a = this.a;
    const top = a[0], last = a.pop();
    if (a.length) {
      a[0] = last;
      for (let i = 0; ; ) {
        let c = 2 * i + 1;
        if (c >= a.length) break;
        if (c + 1 < a.length && a[c + 1][0] < a[c][0]) c++;
        if (a[i][0] <= a[c][0]) break;
        [a[i], a[c]] = [a[c], a[i]];
        i = c;
      }
    }
    return top;
  }
}

// The whole world as nodes and timed steps for one question.
// { zones: Map id -> area, graph: routes.js buildGraph, points: can.points, can, from, to,
//   allow: Set of METHODS, ban: Set "kind:zone" of arrivals left out, open: ignore missing passes,
//   shown: Set of the expansions the map shows (none given: all), walk: walk.js readWalk, rides: rides.js readRides,
//   blind: walk where the ground has no way (a straight-line guess, marked on the leg) }
function build({ zones, graph, points, can, from, to, allow, ban, open, shown, walk, blind, rides }) {
  const nodes = [];
  const inZone = new Map();
  const add = (zone, x, z, extra) => {
    const n = { zone, x: x ?? null, z: z ?? null, out: [], ...extra };
    nodes.push(n);
    if (zone != null) (inZone.get(zone) || inZone.set(zone, []).get(zone)).push(n);
    return n;
  };
  const step = (a, b, time, leg) => a.out.push({ to: b, time, leg });

  const start = add(from.zone, from.x, from.z, { role: "start", y: from.y, map: from.map });
  const end = add(to.zone, to.x, to.z, { role: "end", y: to.y, map: to.map });

  // zone lines, ships and the other ways between areas
  const pastOk = [from.zone, to.zone].some((id) => OTHER_TIMES.has(zones.get(id)?.exp));
  // a battlefield or instance is gone into or left, never passed through: "entry" only for where you are or are going
  const inside = new Set();
  for (const end of [from.zone, to.zone]) {
    for (let id = end; id != null && !inside.has(id); id = zones.get(id)?.parent) inside.add(id);
  }
  const off = new Set(can?.off || []); // expansions that are switched off
  const shut = (id) => id !== from.zone && id !== to.zone && off.has(zones.get(id)?.exp);
  // Adoulin's waypoints only while the map shows Seekers of Adoulin and it is not switched off
  const adoulin = (!shown || shown.has("soa")) && !off.has("soa");
  const attuned = points.some((p) => p.kind === "waypoint" && p.wp);
  for (const [a, ways] of graph) {
    for (const way of ways) {
      const b = way.to, kind = way.kind;
      if (shut(a) || shut(b)) continue;
      if (kind === "maw" && !pastOk) continue;
      // with your own waypoints and their kinds (wp) known, they say where Jeuno's can take you
      if (kind === "waypoint" && (!adoulin || (attuned && zones.get(b)?.exp === "soa"))) continue;
      if (kind === "entry" && b === from.zone) continue; // you are there: going out and in again only guesses at a place
      if (kind === "entry" && (zones.get(a)?.parent === b ? rides?.known.has(a) : rides?.known.has(b))) continue; // a teleporter really goes there
      if (kind === "entry" && !(zones.get(a)?.parent === b ? inside.has(a) : inside.has(b))) continue;
      const need = needs(kind, a, b, can);
      if (need && !open) continue;
      const gates = (zones.get(a)?.gates || []).filter((g) => g[0] === b && g[3] === kind);
      const back = (zones.get(b)?.gates || []).find((g) => g[0] === a);
      if (!gates.length && rides?.direct.has(`${a}>${b}`)) continue; // the teleporter says where
      for (const g of gates.length ? gates : [null]) {
        const exit = add(a, g?.[1], g?.[2], { role: "exit", toward: b });
        const lands = g && g[4] != null ? [g[4], g[5]] : back ? [back[1], back[2]] : [null, null];
        const into = add(b, lands[0], lands[1], { role: "arrive", came: a });
        step(exit, into, TIMES[kind === "walk" ? "zone" : kind] ?? TIMES.door, { type: kind === "walk" ? "zone" : "way", way: kind, need, note: way.note });
      }
    }
  }

  // teleporters, portals, ladders and doors: several rides may share a spot
  const spots = new Map();
  const spotNode = (p, extra) => {
    const key = `${extra.role}:${p.zone}:${p.x}:${p.y}:${p.z}`;
    return spots.get(key) || spots.set(key, add(p.zone, p.x, p.z, { ...extra, y: p.y ?? undefined, map: p.map ?? undefined, grid: p.grid })).get(key);
  };
  for (const r of rides?.list || []) {
    if (shut(r.from.zone) || shut(r.to.zone)) continue;
    const need = r.need && !can?.keys?.[r.need] ? r.need : null;
    if (need && !open) continue;
    step(spotNode(r.from, { role: "exit", toward: -1 }), spotNode(r.to, { role: "arrive", came: -2 }), r.time, { type: "ride", way: r.kind, need, note: r.note });
  }

  // your teleports
  const hubs = new Map();
  const hub = (kind) => hubs.get(kind) || hubs.set(kind, add(null, null, null, { role: "hub" })).get(kind);
  // who may go where, when a waypoint says what kind it is (wp): Adoulin's city to every waypoint, Lower Jeuno and the warp
  // runes' towns; its field areas to all of those but not to another field waypoint; Lower Jeuno to the city only
  const waypoint = (p) => {
    const node = add(p.zone, p.x, p.z, { role: "point", point: p });
    if (p.wp === "city") step(node, hub("wp-field"), 0, null);
    if (p.wp === "city" || p.wp === "field") step(node, hub("wp-adoulin"), 0, null);
    if (p.wp === "jeuno") step(node, hub("wp-jeuno"), 0, null);
    if (ban.has(`${p.kind}:${p.zone}`)) return;
    const reached = p.wp === "field" ? ["wp-field"] : p.wp === "city" ? ["wp-adoulin", "wp-jeuno"] : ["wp-adoulin"];
    for (const h of reached) step(hub(h), node, TIMES.tp, { type: "tp", way: "waypoint" });
  };
  for (const p of points) {
    if (p.kind === "rune" || (p.kind === "waypoint" && (p.wp || !adoulin))) {
      if (adoulin && allow.has("waypoint")) waypoint(p);
      continue;
    }
    const crag = p.kind === "crag" ? can?.crags?.[p.zone] : null;
    const net = NETWORKS.includes(p.kind) && allow.has(p.kind);
    if (!net && !(crag && allow.has("crag"))) continue;
    const node = add(p.zone, p.x, p.z, { role: "point", point: p });
    const banned = ban.has(`${p.kind}:${p.zone}`);
    if (net) {
      step(node, hub(p.kind), 0, null);
      if (!banned) step(hub(p.kind), node, TIMES.tp, { type: "tp", way: p.kind });
    } else if (!banned) {
      step(start, node, crag.by === "spell" ? TIMES.spell : TIMES.ring, { type: "crag", way: "crag", name: crag.name, by: crag.by, ...(crag.learned == null ? {} : { learned: crag.learned }) });
    }
  }
  // one-way rides from one place (null: from where you are) to another
  const ride = (from_, to_, time, leg) => {
    if (ban.has(`${leg.way}:${to_.zone}`)) return;
    const exit = from_ ? add(from_.zone, from_.x, from_.z, { role: "exit", toward: -1 }) : start;
    const into = add(to_.zone, to_.x, to_.z, { role: "arrive", came: -2 });
    step(exit, into, time, leg);
  };
  for (const l of can?.links || []) {
    if (!allow.has(METHOD_OF[l.way])) continue;
    ride(l.from, l.to, TIMES[l.way], { type: "link", way: l.way, name: l.name });
  }
  // Warp takes you to the home point you set in the game: to its spot (warp.to), or, when only its area is known
  // (warp.home), to the one crystal you unlocked there or to one of several, and from it any home point follows
  const warp = can?.warp;
  if (warp && allow.has("warp")) {
    const time = TIMES[warp.by === "spell" || warp.by === "scroll" ? warp.by : "ring"];
    const leg = { type: "warp", way: "warp", name: warp.name, by: warp.by };
    if (warp.to) ride(null, warp.to, time, leg);
    else if (warp.home && !ban.has(`warp:${warp.home}`)) {
      const there = points.filter((p) => p.kind === "home" && p.zone === warp.home);
      const one = there.length === 1 ? there[0] : null;
      const home = add(warp.home, one?.x, one?.z, { role: "arrive", came: -2 });
      step(start, home, time, leg);
      for (const n of inZone.get(warp.home)) {
        if (n.role === "point" && n.point.kind === "home") step(home, n, 0, null);
      }
    }
  }

  // walking from a place to everything else in its area, asked for when a way gets there: most areas never are
  const walks = (a) => {
    const zone = a.zone, out = [];
    if (zone == null || a.role === "exit" || a.role === "end") return out; // you walk to these, never from them
    const speed = can?.mount && zones.get(zone)?.kind === "field" ? MOUNT_SPEED : WALK_SPEED;
    const go = (b, time, leg, more = 0) => out.push({ to: b, time, leg, cost: time + more });
    for (const b of inZone.get(zone)) {
      if (a === b || b.role === "start" || b.role === "arrive") continue;
      // straight back the way you came, at a place not known, would pass for a short cut across the area
      if (a.role === "arrive" && b.role === "exit" && b.toward === a.came && (a.x == null || b.x == null)) continue;
      // "somewhere in the area" is reached on getting there; another unknown end is a walk across
      if ((b === end && b.x == null) || a.x == null || b.x == null) {
        go(b, b === end && b.x == null ? 0 : ACROSS, { type: "walk" });
        continue;
      }
      const way = walk?.yalms(zone, a, b) ?? null; // null: no data, Infinity: the ground does not join them
      if (way === Infinity && !blind) continue;
      const far = way == null || way === Infinity ? Math.hypot(a.x - b.x, a.z - b.z) * DETOUR : way;
      if (way === Infinity) go(b, far / speed, { type: "walk", blind: true }, GUESS);
      else go(b, far / speed, { type: "walk" });
    }
    return out;
  };
  return { start, end, walks };
}

// The quickest way in such a world: [{ time, leg, from: node, to: node }] or null.
function quickest({ start, end, walks }) {
  const best = new Map([[start, 0]]), prev = new Map(), done = new Set();
  const heap = new Heap();
  heap.push(0, start);
  while (heap.a.length) {
    const [d, n] = heap.pop();
    if (done.has(n)) continue;
    done.add(n);
    if (n === end) break;
    for (const e of [...n.out, ...walks(n)]) {
      const t = d + (e.cost ?? e.time);
      if (best.has(e.to) && best.get(e.to) <= t) continue;
      best.set(e.to, t);
      prev.set(e.to, { from: n, e });
      heap.push(t, e.to);
    }
  }
  if (!done.has(end)) return null;
  const steps = [];
  for (let n = end; n !== start; n = prev.get(n).from) {
    const { from, e } = prev.get(n);
    steps.unshift({ time: e.time, leg: e.leg, from, to: e.to });
  }
  return steps;
}

const place = (n) => (n.zone == null ? null : { zone: n.zone, x: n.x, z: n.z });
const square = (n) => ({ map: n.map ?? null, grid: n.grid || "" });

// Steps into legs: walking and its zone lines are one leg ({ type: "walk", time, path: [places], hops:
// [{ from, to, x, z }] }); every teleport, ship and Warp is its own ({ type, way, to, time, ... }), and so is a ride
// ({ type: "ride", way: its kind, from, to, spot, land: { map, grid }, note }).
export function toLegs(steps) {
  const legs = [];
  let walk = null, used = null; // used: the crystal or guide you walk to before a teleport
  for (const s of steps) {
    if (!s.leg) { // stepping into a network
      used = s.from.point || used;
      continue;
    }
    if (s.leg.type === "walk" || s.leg.type === "zone") {
      if (!walk) legs.push((walk = { type: "walk", time: 0, path: [place(s.from)], hops: [] }));
      walk.time += s.time;
      if (s.leg.blind) walk.blind = true;
      if (s.leg.type === "zone") walk.hops.push({ from: s.from.zone, to: s.to.zone, x: s.from.x, z: s.from.z });
      walk.path.push(place(s.to));
      continue;
    }
    walk = null;
    const p = s.to.point;
    const at = s.leg.type === "tp" ? used : s.from.point;
    used = null;
    legs.push({
      ...s.leg, time: s.time, from: place(s.from),
      to: place(s.to),
      ...(p ? { point: p } : {}),
      ...(s.leg.type === "ride" ? { spot: square(s.from), land: square(s.to) } : {}),
      ...(at ? { at } : {}),
    });
  }
  // a walk too short to matter (you are at the crystal already) is left out
  return legs.filter((l) => l.type !== "walk" || l.hops.length || l.time >= 3);
}

// the areas a route walks through, zone lines and teleporters alike
export const zonesThrough = (legs) => legs.flatMap((l) => (l.hops ? l.hops.map((h) => h.to) : l.type === "ride" && l.to.zone !== l.from.zone ? [l.to.zone] : []));
// a teleporter in an area's own ground is part of the walk: it makes no other route
const onFoot = (l) => l.type === "walk" || l.type === "ride";

// what tells two routes apart: the teleports and ships taken, else the areas walked through
function signature(legs) {
  const acts = legs.filter((l) => !onFoot(l)).map((l) => `${l.type}:${l.way}:${l.point?.zone ?? l.to?.zone ?? ""}`);
  return acts.length ? acts.join("|") : `walk:${zonesThrough(legs).join(",")}`;
}

// a leg that puts you somewhere, rather than a walk, a ship or a door
const arrives = (l) => !!l.point || l.type === "warp" || l.type === "link";

// Every worthwhile way, the quickest and most straightforward first: [{ time, legs, sig, needs: [passes] }].
// q: { zones, graph, points, can, from, to, shown }. [] when there is none.
export function planRoutes(q, most = 5) {
  const run = (allow, ban = new Set(), open = false, blind = false) => {
    const steps = quickest(build({ ...q, allow: new Set(allow), ban, open, blind }));
    if (!steps) return null;
    const legs = toLegs(steps);
    return {
      legs, sig: signature(legs),
      time: steps.reduce((t, s) => t + s.time, 0),
      needs: [...new Set(legs.map((l) => l.need).filter(Boolean))],
    };
  };
  const found = new Map();
  const keep = (r) => {
    if (r && (!found.has(r.sig) || found.get(r.sig).time > r.time)) found.set(r.sig, r);
  };
  // all the ways, on foot only, each way alone and all but each
  const sets = [METHODS, [], ...METHODS.map((m) => [m]), ["warp", "home"], ...METHODS.map((m) => METHODS.filter((x) => x !== m))];
  for (const allow of sets) {
    const r = run(allow);
    keep(r);
    if (!r) continue;
    // another way in: without the area this one teleports to
    const last = [...r.legs].reverse().find(arrives);
    if (last) keep(run(allow, new Set([`${last.point ? last.point.kind : last.way}:${(last.point || last.to).zone}`])));
  }
  if (!found.size) keep(run(METHODS, new Set(), true)); // only with a pass you don't have: say which
  if (!found.size) keep(run(METHODS, new Set(), true, true)); // the ground does not join: a guess, and say so
  const hops = (r) => r.legs.filter((l) => !onFoot(l)).length;
  const score = (r) => r.time + 15 * hops(r);
  const lastPoint = (r) => {
    const l = [...r.legs].reverse().find(arrives);
    const p = l && (l.point || l.to);
    return p ? `${l.point ? l.point.kind : l.way}:${p.zone}:${p.x}:${p.z}` : "";
  };
  const sorted = [...found.values()].sort((a, b) => score(a) - score(b));
  // the same arrival with a teleport more and nothing saved is not another way
  const all = sorted.filter((r) => !sorted.some((s) => s !== r && lastPoint(r) && lastPoint(s) === lastPoint(r) && hops(s) < hops(r) && s.time <= r.time + 60));
  if (!all.length) return [];
  const limit = all[0].time * 2.5 + 180;
  return all.filter((r, i) => i < 3 || r.time <= limit).slice(0, most);
}
