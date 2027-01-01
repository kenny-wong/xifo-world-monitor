// One frame around each region on the world map. Free of the DOM. The areas of a region are drawn apart
// (zones.json shapes) and often do not touch, so their own outlines make no frame: here a region is its areas with the
// gaps between them closed. Where two regions meet, both frames take the same line, half way between their areas.
// Worked out on a grid of CELL map pixels, when it is first shown and when the expansions shown change.
export const CELL = 8;
export const JOIN = 66; // half the widest gap closed between two areas of one region, in map pixels
const SMALL = 9000; // a hole smaller than this (map pixels squared) is filled
const FLAT = 1.2; // points this near to a straight line (map pixels) are left out
const FAR = 1e9;

// The region whose frame an area stands in: the past regions ("The Derfland Front") lie inside today's. None: null.
export const frameRegion = (zone) => (zone.region ? zone.region.replace(/^The (.+) Front$/, "$1") : null);

// region -> its drawn areas among these
export function framedAreas(zones) {
  const out = new Map();
  for (const z of zones) {
    const r = z.shape ? frameRegion(z) : null;
    if (r) (out.get(r) || out.set(r, []).get(r)).push(z);
  }
  return out;
}

const boxOf = (shapes) => {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const rings of shapes) for (const ring of rings) for (const [x, y] of ring) {
    if (x < x0) x0 = x;
    if (x > x1) x1 = x;
    if (y < y0) y0 = y;
    if (y > y1) y1 = y;
  }
  return [x0, y0, x1, y1];
};

// 1 in every grid cell whose middle lies inside one of the shapes (each: rings, even-odd)
function fill(shapes, g) {
  const on = new Uint8Array(g.w * g.h);
  for (const rings of shapes) {
    for (let j = 0; j < g.h; j++) {
      const y = g.y + j * CELL + 0.01, xs = [];
      for (const ring of rings) {
        for (let i = 0, k = ring.length - 1; i < ring.length; k = i++) {
          const [ax, ay] = ring[k], [bx, by] = ring[i];
          if (ay > y !== by > y) xs.push(ax + ((y - ay) / (by - ay)) * (bx - ax));
        }
      }
      xs.sort((a, b) => a - b);
      for (let i = 0; i + 1 < xs.length; i += 2) {
        const from = Math.max(0, Math.ceil((xs[i] - g.x) / CELL)), to = Math.min(g.w - 1, Math.floor((xs[i + 1] - g.x) / CELL));
        for (let c = from; c <= to; c++) on[j * g.w + c] = 1;
      }
    }
  }
  return on;
}

// How far each cell is from the nearest cell where want(i), in map pixels (Felzenszwalb and Huttenlocher's way)
function distances(g, want) {
  const { w, h } = g, n = Math.max(w, h);
  const d = new Float64Array(w * h), f = new Float64Array(n), v = new Int32Array(n), z = new Float64Array(n + 1);
  for (let i = 0; i < d.length; i++) d[i] = want(i) ? 0 : FAR;
  const line = (start, step, len) => {
    for (let q = 0; q < len; q++) f[q] = d[start + q * step];
    let k = 0;
    v[0] = 0;
    z[0] = -Infinity;
    z[1] = Infinity;
    for (let q = 1; q < len; q++) {
      let s;
      do {
        const p = v[k];
        s = (f[q] + q * q - f[p] - p * p) / (2 * (q - p));
      } while (s <= z[k] && --k >= 0);
      k++;
      v[k] = q;
      z[k] = s;
      z[k + 1] = Infinity;
    }
    k = 0;
    for (let q = 0; q < len; q++) {
      while (z[k + 1] < q) k++;
      d[start + q * step] = (q - v[k]) ** 2 + f[v[k]];
    }
  };
  for (let x = 0; x < w; x++) line(x, w, h);
  for (let y = 0; y < h; y++) line(y * w, 1, w);
  for (let i = 0; i < d.length; i++) d[i] = Math.sqrt(d[i]) * CELL;
  return d;
}

// Each cell as the mean of itself and its neighbours, twice: takes the grid's steps out of the line
function soften(a, { w, h }) {
  for (let n = 0; n < 2; n++) {
    const b = a.slice();
    for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) {
      const i = y * w + x;
      a[i] = (4 * b[i] + 2 * (b[i - 1] + b[i + 1] + b[i - w] + b[i + w]) + b[i - w - 1] + b[i - w + 1] + b[i + w - 1] + b[i + w + 1]) / 16;
    }
  }
  return a;
}

// The closed lines where the field passes zero (marching squares), as rings in map pixels
function contours(a, g) {
  const { w, h } = g, next = new Map(), at = new Map();
  const cross = (i, j) => { // the point between two neighbouring cells, one inside and one outside
    const key = i < j ? i * 2 + (j - i === 1 ? 0 : 1) : j * 2 + (i - j === 1 ? 0 : 1);
    if (!at.has(key)) {
      const t = a[i] / (a[i] - a[j]);
      at.set(key, [g.x + CELL * ((i % w) + t * ((j % w) - (i % w))), g.y + CELL * (Math.floor(i / w) + t * (Math.floor(j / w) - Math.floor(i / w)))]);
    }
    return key;
  };
  for (let y = 0; y < h - 1; y++) for (let x = 0; x < w - 1; x++) {
    const c = [y * w + x, y * w + x + 1, (y + 1) * w + x + 1, (y + 1) * w + x]; // clockwise
    const on = c.map((i) => a[i] > 0), ins = [], outs = [];
    for (let e = 0; e < 4; e++) {
      const f = (e + 1) % 4;
      if (on[e] !== on[f]) (on[e] ? outs : ins).push([e, cross(c[e], c[f])]);
    }
    // each line enters where the outline goes from in to out, and leaves at the next side that goes back in
    for (const [e, key] of outs) next.set(key, ins.reduce((best, s) => ((s[0] - e + 4) % 4 < (best[0] - e + 4) % 4 ? s : best))[1]);
  }
  const rings = [];
  while (next.size) {
    const ring = [];
    let key = next.keys().next().value;
    while (next.has(key)) {
      ring.push(at.get(key));
      const to = next.get(key);
      next.delete(key);
      key = to;
    }
    rings.push(ring);
  }
  return rings;
}

// A ring's area: above 0 for an outline, below for a hole in one (as contours() turns them)
export const ringArea = (ring) => ring.reduce((s, [x, y], i) => {
  const [u, v] = ring[(i + 1) % ring.length];
  return s + x * v - u * y;
}, 0) / 2;

// A ring without the points that hardly bend it (Douglas and Peucker's way, from two points far apart)
function simpler(ring) {
  const n = ring.length, keep = new Uint8Array(n + 1), pts = [...ring, ring[0]], half = n >> 1;
  keep[0] = keep[half] = keep[n] = 1;
  const todo = [[0, half], [half, n]];
  while (todo.length) {
    const [a, b] = todo.pop(), [ax, ay] = pts[a], dx = pts[b][0] - ax, dy = pts[b][1] - ay, len = Math.hypot(dx, dy);
    let far = FLAT, at = -1;
    for (let i = a + 1; i < b; i++) {
      const px = pts[i][0] - ax, py = pts[i][1] - ay, d = len ? Math.abs(px * dy - py * dx) / len : Math.hypot(px, py);
      if (d > far) [far, at] = [d, i];
    }
    if (at < 0) continue;
    keep[at] = 1;
    todo.push([a, at], [at, b]);
  }
  return ring.filter((_, i) => keep[i]);
}

// The frame of one region: own = its areas' shapes, others = those of every other region. Rings in map pixels.
export function regionFrame(own, others = []) {
  if (!own.length) return [];
  const m = JOIN * 2 + CELL * 4, [x0, y0, x1, y1] = boxOf(own);
  const g = { x: Math.floor((x0 - m) / CELL) * CELL, y: Math.floor((y0 - m) / CELL) * CELL }; // the same grid for all
  g.w = Math.ceil((x1 + m - g.x) / CELL) + 1;
  g.h = Math.ceil((y1 + m - g.y) / CELL) + 1;
  const near = others.filter((s) => {
    const b = boxOf([s]);
    return b[0] < x1 + m && b[2] > x0 - m && b[1] < y1 + m && b[3] > y0 - m;
  });
  const mine = fill(own, g), theirs = fill(near, g);
  const toMine = distances(g, (i) => mine[i]), toTheirs = distances(g, (i) => theirs[i] && !mine[i]);
  const open = distances(g, (i) => toMine[i] > JOIN); // grown by JOIN, then shrunk by as much: the gaps stay closed
  const field = new Float64Array(mine.length);
  for (let i = 0; i < field.length; i++) {
    const closed = Math.max(open[i] - JOIN, mine[i] ? CELL / 2 : -FAR);
    field[i] = Math.max(-JOIN, Math.min(JOIN, closed || -0.01, toTheirs[i] - toMine[i] || -0.01));
  }
  return contours(soften(field, g), g).filter((r) => ringArea(r) > 0 || ringArea(r) < -SMALL).map(simpler);
}

// Every region's frame, one [region, rings] at a time. zones: the areas shown.
export function* regionFrames(zones) {
  const byRegion = framedAreas(zones);
  for (const [region, own] of byRegion) {
    const others = [...byRegion].filter(([r]) => r !== region).flatMap(([, list]) => list.map((z) => z.shape));
    yield [region, regionFrame(own.map((z) => z.shape), others)];
  }
}

// Draws them into an SVG group: all the dark edges under all the bright lines. toPath: rings -> path data.
// Returns { show(zones): the areas shown, null: none; hot(region): the one pointed at, null: none }.
export function setupRegionFrames(group, toPath) {
  const made = new Map(); // the areas shown -> their frames, worked out once
  let now = null, timer = 0, hotOne = null;
  const draw = (frames) => {
    const all = (cls) => frames.map(([, d], i) => `<path class="${cls}" data-i="${i}" d="${d}"/>`).join("");
    group.innerHTML = all("rf-case") + all("rf-line");
    light();
  };
  const light = () => {
    const i = (made.get(now) || []).findIndex(([r]) => r === hotOne);
    for (const el of group.children) el.classList.toggle("hot", el.dataset.i === String(i));
  };
  return {
    show(zones) {
      const key = zones && zones.filter((z) => z.shape).map((z) => z.id).join();
      if (key === now) return;
      now = key;
      clearTimeout(timer);
      if (!zones || made.has(key)) {
        draw(made.get(key) || []);
        return;
      }
      const todo = regionFrames(zones), frames = [];
      const step = () => { // a region at a time, so that the map never waits for them
        const { value, done } = todo.next();
        if (done) {
          made.set(key, frames);
          draw(frames);
          return;
        }
        frames.push([value[0], toPath(value[1])]);
        timer = setTimeout(step);
      };
      timer = setTimeout(step);
    },
    hot(region) {
      if (region === hotOne) return;
      hotOne = region;
      light();
    },
  };
}
