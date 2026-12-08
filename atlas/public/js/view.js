// View maths for the map, free of the DOM so it can be tested.
// A view is { x, y, s }: screen = world * s + (x, y). World units are source-image pixels.

export const MAX_SCALE = 3; // how far past the source resolution one may zoom

export function minScale(world, screen) {
  return Math.min(screen.w / world.w, screen.h / world.h) * 0.5;
}

export function fitView(world, screen, pad = 0.96) {
  const s = Math.min(screen.w / world.w, screen.h / world.h) * pad;
  return { s, x: (screen.w - world.w * s) / 2, y: (screen.h - world.h * s) / 2 };
}

// Keep the scale in range and at least part of the map on screen.
export function clampView(v, world, screen) {
  const s = Math.min(MAX_SCALE, Math.max(minScale(world, screen), v.s));
  const mw = world.w * s, mh = world.h * s;
  // smaller than the screen: keep it all on screen; larger: an edge may come in to mid-screen
  const clampAxis = (pos, size, room) =>
    size <= room ? Math.min(Math.max(pos, 0), room - size) : Math.min(room * 0.5, Math.max(room * 0.5 - size, pos));
  return { s, x: clampAxis(v.x, mw, screen.w), y: clampAxis(v.y, mh, screen.h) };
}

// Zoom by factor k, keeping the world point under screen point (px, py) fixed.
export function zoomAt(v, k, px, py) {
  const s = v.s * k;
  return { s, x: px - (px - v.x) * (s / v.s), y: py - (py - v.y) * (s / v.s) };
}

// zoomAt, but the scale stops at its limits first, so the point under the cursor stays put there too
// (clamping the scale afterwards would leave the offset of the unclamped zoom: the map jumped at max zoom).
export function zoomWithin(v, k, px, py, world, screen) {
  const s = Math.min(MAX_SCALE, Math.max(minScale(world, screen), v.s * k));
  return zoomAt(v, s / v.s, px, py);
}

export function screenToWorld(v, px, py) {
  return { x: (px - v.x) / v.s, y: (py - v.y) / v.s };
}

export function worldToScreen(v, wx, wy) {
  return { x: wx * v.s + v.x, y: wy * v.s + v.y };
}

// The view that centres world point (wx, wy) at scale s.
export function centreOn(wx, wy, s, screen) {
  return { s, x: screen.w / 2 - wx * s, y: screen.h / 2 - wy * s };
}

// The view that shows a world box with some margin.
export function viewForBox(box, screen, pad = 0.7, maxS = 1) {
  const s = Math.min(maxS, (screen.w * pad) / Math.max(box.w, 1), (screen.h * pad) / Math.max(box.h, 1));
  return centreOn(box.x + box.w / 2, box.y + box.h / 2, s, screen);
}

// Pyramid level whose pixels are at least as fine as the screen's.
export function levelFor(s, dpr, maxLevel) {
  const need = s * dpr; // source pixels per screen pixel, inverted
  const level = maxLevel + Math.ceil(Math.log2(Math.max(need, 1e-6)));
  return Math.max(0, Math.min(maxLevel, level));
}

// Tiles of a level that touch the screen (with a margin of `extra` tiles).
export function visibleTiles(v, screen, info, level, extra = 1) {
  const f = 2 ** (info.maxLevel - level);
  const span = info.tile * f; // world pixels per tile
  const cols = Math.ceil(info.width / span), rows = Math.ceil(info.height / span);
  const tl = screenToWorld(v, 0, 0), br = screenToWorld(v, screen.w, screen.h);
  const c0 = Math.max(0, Math.floor(tl.x / span) - extra), c1 = Math.min(cols - 1, Math.floor(br.x / span) + extra);
  const r0 = Math.max(0, Math.floor(tl.y / span) - extra), r1 = Math.min(rows - 1, Math.floor(br.y / span) + extra);
  const out = [];
  for (let r = r0; r <= r1; r++) {
    for (let c = c0; c <= c1; c++) {
      const w = Math.min(span, info.width - c * span), h = Math.min(span, info.height - r * span);
      out.push({ key: `${level}/${c}_${r}`, level, col: c, row: r, x: c * span, y: r * span, w, h, f });
    }
  }
  return out;
}

// Address bar state: #@x,y,zoom&a=<area id>&r=<route destination id>&e=<expansion keys>
export function formatHash({ cx, cy, s, area, route, exps }) {
  let h = `#@${Math.round(cx)},${Math.round(cy)},${+s.toFixed(4)}`;
  if (area != null) h += `&a=${area}`;
  if (area != null && route != null) h += `&r=${route}`;
  if (exps) h += `&e=${exps.join(".")}`;
  return h;
}

export function parseHash(hash) {
  const out = {};
  const parts = String(hash || "").replace(/^#/, "").split("&");
  for (const p of parts) {
    let m;
    if ((m = /^@(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?),(\d+(?:\.\d+)?)$/.exec(p))) {
      const s = Number(m[3]);
      if (s > 0) Object.assign(out, { cx: Number(m[1]), cy: Number(m[2]), s });
    } else if ((m = /^a=(\d{1,4})$/.exec(p))) {
      out.area = Number(m[1]);
    } else if ((m = /^r=(\d{1,4})$/.exec(p))) {
      out.route = Number(m[1]);
    } else if ((m = /^e=([a-z.]*)$/.exec(p))) {
      out.exps = m[1] ? m[1].split(".") : [];
    }
  }
  return out;
}

// A dragged side box's width: between min and max, always leaving 160 px of map; junk gives the default.
function sideWidth(w, screenW, def, min, max) {
  const top = Math.max(min, Math.min(max, screenW - 160));
  return Math.round(Math.min(top, Math.max(min, Number(w) || def)));
}
// the controls panel (left): 280-720 px (the default is the user's chosen layout, 2026-12-08)
export const PANEL_WIDTH = 460;
export const panelWidth = (w, screenW) => sideWidth(w, screenW, PANEL_WIDTH, 280, 720);
// the area's info card (right), wide enough for its map by default: 300-900 px
export const INFO_WIDTH = 555;
// The world box the map opens on (the user's chosen view, 2026-12-08): the lands from Tavnazia to Aht Urhgan,
// centred in the space the panel leaves free at the screenshot's zoom, whatever the window's size; only a screen
// much smaller than the user's (a phone) zooms out to fit. "Whole world" (0) still shows all of the base map.
export const START_BOX = { x: 5578, y: 237, w: 8511, h: 5136 };
export const START_SCALE = 0.2418;
export function startView(screen, left) {
  const room = { w: Math.max(1, screen.w - left), h: screen.h };
  const s = Math.min(START_SCALE, 1.25 * Math.min(room.w / START_BOX.w, room.h / START_BOX.h));
  const v = centreOn(START_BOX.x + START_BOX.w / 2, START_BOX.y + START_BOX.h / 2, s, room);
  return { ...v, x: v.x + left };
}
export const infoWidth = (w, screenW) => sideWidth(w, screenW, INFO_WIDTH, 300, 900);

// Zoom band for what the map shows: "far" (whole world), "mid", or "near".
export function zoomBand(s) {
  return s < 0.17 ? "far" : s < 0.3 ? "mid" : "near";
}
