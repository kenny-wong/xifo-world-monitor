// Walking distances inside an area, from game/walk.bin.gz (tools/extract_walk.py, which tells the format): points on the
// walkable ground and the ways between them. DOM-free. A place is { x, z } in game coordinates, with its height y or its
// map's number when known.

const REACH = 120;   // yalms: a place further than this from every point is not on the area's ground
const NEAR = 30;     // yalms: a point of the named map or height is looked for this near
const SPOT = 10;     // yalms: a place this near an exit or a crystal stands at its height
const LEVEL = 8;     // yalms of height between two floors
const CLOSE = 15;    // yalms: two places this near at one height are walked in a straight line
const KEPT = 4000;   // distances kept from so many places, and the points near so many
const SMOOTH = 0.88; // a way through the points' middles zigzags: this much of it is the walk

// The file, unpacked and read; null when it can't be had (the routes then walk in straight lines).
export async function loadWalk(url) {
  try {
    const answer = await fetch(url);
    if (!answer.ok) return null;
    const plain = answer.body.pipeThrough(new DecompressionStream("gzip"));
    return readWalk(await new Response(plain).arrayBuffer());
  } catch {
    return null;
  }
}

export function readWalk(buffer) {
  const view = new DataView(buffer);
  if (view.byteLength < 6 || view.getUint32(0, false) !== 0x574c4b31) throw new Error("not a walk file");
  const blocks = new Map(), areas = new Map(), kept = new Map(), near = new Map();
  for (let i = 0, at = 6; i < view.getUint16(4, true); i++) {
    const zone = view.getUint16(at, true), n = view.getUint32(at + 2, true), e = view.getUint32(at + 6, true), s = view.getUint32(at + 10, true);
    blocks.set(zone, { at: at + 14, n, e, s });
    at += 14 + n * 7 + e * 7 + s * 6;
  }

  // one area, unpacked when it is first asked about
  function area(zone) {
    if (areas.has(zone)) return areas.get(zone);
    const b = blocks.get(zone);
    if (!b) return null;
    const { n, e, s } = b;
    let at = b.at;
    // each number is kept as its step from the one before
    const summed = (count, from) => {
      const out = new Int32Array(count);
      for (let i = 0, sum = 0; i < count; i++) out[i] = sum += view.getInt16(from + i * 2, true);
      return out;
    };
    const next = () => {
      const out = summed(n, at);
      at += n * 2;
      return out;
    };
    const x = next(), y = next(), z = next();
    const map = new Uint8Array(buffer, at, n);
    at += n;
    const first = summed(e, at);
    const ways = Array.from({ length: n }, () => []);
    for (let i = 0; i < e; i++) {
      const a = first[i], c = a + view.getInt16(at + e * 2 + i * 2, true), far = view.getUint16(at + e * 4 + i * 2, true);
      ways[a].push([c, far]);
      if (!view.getUint8(at + e * 6 + i)) ways[c].push([a, far]);
    }
    at += e * 7;
    const spots = [];
    for (let i = 0; i < s; i++) spots.push([view.getInt16(at + i * 6, true) / 4, view.getInt16(at + i * 6 + 2, true) / 4, view.getInt16(at + i * 6 + 4, true) / 4]);
    const out = { n, x, y, z, map, ways, spots };
    areas.set(zone, out);
    return out;
  }

  // the points a place may be at: [[point, yalms to it]]. One, unless neither its height nor its map tells the floor:
  // then the nearest of each floor under it
  function snap(a, p) {
    let found = [];
    for (let i = 0; i < a.n; i++) {
      const far = Math.hypot(a.x[i] - p.x, a.z[i] - p.z);
      if (far <= REACH) found.push([i, far]);
    }
    const only = (test) => {
      const some = found.filter((f) => f[1] <= NEAR && test(f[0]));
      if (some.length) found = some;
      return some.length > 0;
    };
    // a height you were told picks first; else the map; else the height of an exit or crystal there
    let y = p.y ?? null, levelled = y != null && only((i) => Math.abs(a.y[i] - y) <= LEVEL);
    const mapped = p.map != null && only((i) => a.map[i] === p.map);
    if (y == null && !mapped) {
      let near = SPOT;
      for (const [sx, sy, sz] of a.spots) {
        const far = Math.hypot(sx - p.x, sz - p.z);
        if (far <= near) [near, y] = [far, sy];
      }
      levelled = y != null && only((i) => Math.abs(a.y[i] - y) <= LEVEL);
    }
    if (!found.length) return [];
    // how near a point is: a step up or down counts double, or a ledge just below would pass for the spot
    const rank = ([i, far]) => (y == null ? far : Math.hypot(far, (a.y[i] - y) * 2));
    found.sort((m, n) => rank(m) - rank(n));
    const best = rank(found[0]);
    const out = [found[0]];
    for (const f of found.slice(1)) {
      // the few as near as that (the spot may lie between them), and each other floor when none is told
      const floor = !mapped && !levelled && out.every((o) => Math.abs(a.y[o[0]] - a.y[f[0]]) > LEVEL);
      if ((out.length < 4 && rank(f) <= best + 5) || (floor && f[1] <= found[0][1] + 6)) out.push(f);
    }
    return out;
  }

  // snap, once for each place: it looks at every point of the area, and one question asks about a place thousands of times
  function snapped(zone, a, p) {
    const key = name(zone, p);
    let found = near.get(key);
    if (!found) {
      found = snap(a, p);
      if (near.size >= KEPT) near.clear();
      near.set(key, found);
    }
    return found;
  }

  // yalms from a place to every point of its area
  function from(a, starts) {
    const far = new Float64Array(a.n).fill(Infinity);
    const heap = [];
    const push = (d, i) => {
      far[i] = d;
      let k = heap.length;
      heap.push([d, i]);
      while (k) {
        const up = (k - 1) >> 1;
        if (heap[up][0] <= d) break;
        heap[k] = heap[up];
        k = up;
      }
      heap[k] = [d, i];
    };
    const pop = () => {
      const top = heap[0], last = heap.pop();
      if (heap.length) {
        let k = 0;
        for (;;) {
          let c = 2 * k + 1;
          if (c >= heap.length) break;
          if (c + 1 < heap.length && heap[c + 1][0] < heap[c][0]) c++;
          if (heap[c][0] >= last[0]) break;
          heap[k] = heap[c];
          k = c;
        }
        heap[k] = last;
      }
      return top;
    };
    for (const [i, d] of starts) if (d < far[i]) push(d, i);
    while (heap.length) {
      const [d, i] = pop();
      if (d > far[i]) continue;
      for (const [j, step] of a.ways[i]) if (d + step < far[j]) push(d + step, j);
    }
    return far;
  }

  const name = (zone, p) => `${zone}:${p.x}:${p.z}:${p.y ?? ""}:${p.map ?? ""}`;

  return {
    has: (zone) => blocks.has(zone),
    // yalms on foot from p to q: null when this file can't tell, Infinity when there is no way on the area's ground
    yalms(zone, p, q) {
      const a = area(zone);
      if (!a || p?.x == null || q?.x == null) return null;
      const straight = Math.hypot(p.x - q.x, p.z - q.z);
      const ends = snapped(zone, a, q);
      let one = kept.get(name(zone, p));
      if (!one) {
        const starts = snapped(zone, a, p);
        one = { starts, far: starts.length ? from(a, starts) : null };
        if (kept.size >= KEPT) kept.clear();
        kept.set(name(zone, p), one);
      }
      if (!one.far || !ends.length) return null;
      if (straight <= CLOSE && one.starts.some(([i]) => ends.some(([j]) => Math.abs(a.y[i] - a.y[j]) <= LEVEL))) return straight;
      let best = Infinity;
      for (const [j, off] of ends) best = Math.min(best, one.far[j] + off);
      return Math.max(best * SMOOTH, straight);
    },
  };
}
