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
