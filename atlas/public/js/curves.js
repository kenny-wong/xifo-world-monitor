// Smooth curves for the links between areas and for routes, free of the DOM. Points are [x, y] on the base map.

// The point a curve between a and b bends through when the two areas don't touch: the midpoint pushed sideways
// by k times the distance (always to the left of a -> b, so a there-and-back pair would overlap, not cross).
export function bendPoint(a, b, k = 0.15) {
  const dx = b[0] - a[0], dy = b[1] - a[1];
  return [(a[0] + b[0]) / 2 - dy * k, (a[1] + b[1]) / 2 + dx * k];
}

// Catmull-Rom through the points, as cubic Bezier segments [[p1, c1, c2, p2], ...] (one per gap between points).
// A tension below 1 keeps the curve from looping past sharp turns (0.55: gentle, still smooth).
export function crSegments(points, tension = 0.55) {
  const out = [];
  const n = points.length;
  for (let i = 0; i < n - 1; i++) {
    const p0 = points[Math.max(0, i - 1)], p1 = points[i], p2 = points[i + 1], p3 = points[Math.min(n - 1, i + 2)];
    const c1 = [p1[0] + ((p2[0] - p0[0]) / 6) * tension, p1[1] + ((p2[1] - p0[1]) / 6) * tension];
    const c2 = [p2[0] - ((p3[0] - p1[0]) / 6) * tension, p2[1] - ((p3[1] - p1[1]) / 6) * tension];
    out.push([p1, c1, c2, p2]);
  }
  return out;
}

const r1 = (v) => Math.round(v * 10) / 10;
const pt = (p) => `${r1(p[0])} ${r1(p[1])}`;

// SVG path data for segments from crSegments (joined into one path when they follow on).
export function segmentsPath(segs) {
  let d = "", last = null;
  for (const [p1, c1, c2, p2] of segs) {
    if (!last || last[0] !== p1[0] || last[1] !== p1[1]) d += `M${pt(p1)}`;
    d += `C${pt(c1)} ${pt(c2)} ${pt(p2)}`;
    last = p2;
  }
  return d;
}

// A smooth path through points.
export const smoothPath = (points) => segmentsPath(crSegments(points));

// The curve of one link: through where the two areas meet (via), or bent a little when they don't touch.
export function linkPath(a, b, via, k = 0.15) {
  return smoothPath([a, via || bendPoint(a, b, k), b]);
}

// A route as one smooth chain: [{ step, d }] with the path of each step (how it is reached from the stop before),
// so each can be styled by how it is travelled. stops: [{ at: [x, y], via?: [x, y] | [[x, y], ...], bend?: k }] in
// route order (via: the point or points the way from the stop before passes through, such as both ends of a zone
// line); a stop without `at` is skipped (the chain goes straight on to the next one that has a place).
export function routeChain(stops) {
  const pts = [], owner = [];
  let prev = null;
  stops.forEach((s, i) => {
    if (!s.at) return;
    if (prev) {
      const via = !s.via ? [bendPoint(prev, s.at, s.bend ?? 0.12)] : Array.isArray(s.via[0]) ? s.via : [s.via];
      for (const v of via) {
        pts.push(v);
        owner.push(i);
      }
    }
    pts.push(s.at);
    owner.push(i);
    prev = s.at;
  });
  const segs = crSegments(pts);
  const byStep = new Map();
  segs.forEach((seg, j) => {
    const step = owner[j + 1]; // a segment belongs to the stop it leads to
    if (!byStep.has(step)) byStep.set(step, []);
    byStep.get(step).push(seg);
  });
  return [...byStep].map(([step, list]) => ({ step, d: segmentsPath(list) }));
}

// A route's lines ([[class, path], ...]) as SVG: a dark edge under every one of them first, then the bright lines, so
// the route reads on any background and no line is cut by the next one's edge.
export function routeLines(paths) {
  const all = (cls) => paths.map(([k, d]) => `<path class="${[cls, k].filter(Boolean).join(" ")}" d="${d}"/>`).join("");
  return all("route-case") + all("route-seg");
}
