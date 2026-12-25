// Which names fit on the map without overlapping, free of the DOM.

// items: { key, x, y, w, h, prio } in screen pixels, (x, y) the top-left corner. The highest priority is placed
// first; a label that would overlap one already placed (with `gap` px to spare) is left out.
// Returns the Set of keys to show.
export function declutter(items, gap = 3) {
  const placed = [];
  const shown = new Set();
  const order = items.slice().sort((a, b) => b.prio - a.prio || a.y - b.y || a.x - b.x);
  for (const it of order) {
    const hit = placed.some((p) => it.x < p.x + p.w + gap && p.x < it.x + it.w + gap && it.y < p.y + p.h + gap && p.y < it.y + it.h + gap);
    if (hit) continue;
    placed.push(it);
    shown.add(it.key);
  }
  return shown;
}

// (monitor 2.44.0) Boxes that must all show (a monster's badge on each of its areas): the one that matters most stays
// where it is, each next one moves up or down by whole box heights to the nearest free place (at most `tries` steps
// each way; past that it stays put). items as for declutter. Returns a Map key -> dy (screen px, 0 when not moved).
export function spreadBoxes(items, gap = 3, tries = 4) {
  const placed = [];
  const out = new Map();
  const hits = (it, dy) => placed.some((p) => it.x < p.x + p.w + gap && p.x < it.x + it.w + gap && it.y + dy < p.y + p.h + gap && p.y < it.y + dy + it.h + gap);
  const order = items.slice().sort((a, b) => b.prio - a.prio || a.y - b.y || a.x - b.x);
  for (const it of order) {
    const step = it.h + gap;
    let dy = 0;
    for (let k = 1; hits(it, dy) && k <= tries * 2; k++) dy = (k % 2 ? -1 : 1) * Math.ceil(k / 2) * step;
    if (hits(it, dy)) dy = 0;
    placed.push({ ...it, y: it.y + dy });
    out.set(it.key, dy);
  }
  return out;
}

// (monitor 2.53.0) Like spreadBoxes, but a box may also move sideways: each goes to the free place nearest its own
// (whole box heights up or down, at most `tries` each way, combined with half or whole box widths left or right),
// the most important first. A box with no free place within reach stays put. items as for declutter.
// Returns a Map key -> [dx, dy] (screen px; [0, 0] when not moved).
export function spreadNear(items, gap = 3, tries = 6) {
  const placed = [];
  const out = new Map();
  const hits = (it, dx, dy) => placed.some((p) => it.x + dx < p.x + p.w + gap && p.x < it.x + dx + it.w + gap && it.y + dy < p.y + p.h + gap && p.y < it.y + dy + it.h + gap);
  const order = items.slice().sort((a, b) => b.prio - a.prio || a.y - b.y || a.x - b.x);
  for (const it of order) {
    const cands = [];
    for (let k = -tries; k <= tries; k++) {
      for (const sx of [0, -0.5, 0.5, -1, 1]) cands.push([sx * (it.w + gap) || 0, k * (it.h + gap) || 0]); // (no -0)
    }
    // nearest first; on a tie up before down, then straight before sideways
    cands.sort((a, b) => Math.hypot(a[0], a[1]) - Math.hypot(b[0], b[1]) || a[1] - b[1] || Math.abs(a[0]) - Math.abs(b[0]));
    const free = cands.find(([dx, dy]) => !hits(it, dx, dy)) || [0, 0];
    placed.push({ ...it, x: it.x + free[0], y: it.y + free[1] });
    out.set(it.key, free);
  }
  return out;
}

// Names written beside their marks (the areas an exit leads to, on an area's big map): each name goes to the side of its
// mark with the most room: right, left, below, above, then the corners. items: { key, x, y (the mark's middle), w, h },
// in order of importance; marks: [{ x, y, w, h }] to keep clear of; room: { x, y, w, h } to stay inside.
// Returns a Map key -> [dx, dy], the name's top-left corner from the middle of its mark. An item marked optional (an
// NM's name) takes only a side where it lies over no name placed before it, and has no entry when there is none.
export function placeBeside(items, marks, room, gap = 9) {
  const placed = [];
  const out = new Map();
  const shared = (a, b) => Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)) * Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));
  for (const it of items) {
    const { w, h } = it, g = gap * 0.75;
    const spots = [[gap, -h / 2], [-gap - w, -h / 2], [-w / 2, gap], [-w / 2, -gap - h], [g, g], [-g - w, g], [g, -g - h], [-g - w, -g - h]];
    let best = null;
    spots.forEach(([dx, dy], k) => {
      const box = { x: it.x + dx, y: it.y + dy, w, h };
      if (it.optional && placed.some((p) => shared(box, p) > 0)) return;
      const cost = 20 * (w * h - shared(box, room)) + 8 * placed.reduce((s, p) => s + shared(box, p), 0)
        + marks.reduce((s, m) => s + shared(box, m), 0) + k;
      if (!best || cost < best.cost) best = { cost, box, at: [dx, dy] };
    });
    if (!best) continue;
    placed.push(best.box);
    out.set(it.key, best.at);
  }
  return out;
}

// (monitor 2.54.0) Marks that share one spot, set out as a small block round it so each one shows: rows of
// ceil(sqrt(n)) from the top left, in the order given, the last row centred. Returns [[dx, dy], ...] in the units of
// `step` (the distance between neighbours); one mark stays on the spot.
export function clusterOffsets(n, step) {
  const cols = Math.ceil(Math.sqrt(n));
  const rows = Math.ceil(n / cols);
  const out = [];
  for (let i = 0; i < n; i++) {
    const r = Math.floor(i / cols);
    const inRow = r === rows - 1 ? n - r * cols : cols;
    out.push([(i - r * cols - (inRow - 1) / 2) * step || 0, (r - (rows - 1) / 2) * step || 0]);
  }
  return out;
}

// How much a label matters at a zoom band ("far", "mid", "near"); 0 = not shown at that zoom.
// kind: "region" for region names, else the area's kind; drawn: the area has a coloured shape.
export function labelPriority(kind, drawn, zoom) {
  if (kind === "region") return zoom === "far" ? 6 : zoom === "mid" ? 1 : 0;
  if (kind === "city") return 5;
  if (drawn) return zoom === "far" ? 2 : 4;
  if (zoom === "far") return 0; // other markers are hidden that far out
  if (kind === "dungeon") return 3;
  return 2;
}

// A point outside the free part of the screen (left: where the panel ends), pulled in to that part's edge, with
// the angle (degrees) pointing at it. Null when it can be seen.
export function edgePointer(px, py, w, h, { left = 0, inset = 28 } = {}) {
  if (px >= left && px <= w && py >= 0 && py <= h) return null;
  const x0 = left + inset, x1 = w - inset, y0 = inset, y1 = h - inset;
  const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
  const dx = px - cx, dy = py - cy;
  const k = Math.min((x1 - x0) / 2 / Math.abs(dx || 1e-9), (y1 - y0) / 2 / Math.abs(dy || 1e-9));
  return { x: cx + dx * k, y: cy + dy * k, angle: (Math.atan2(dy, dx) * 180) / Math.PI };
}
