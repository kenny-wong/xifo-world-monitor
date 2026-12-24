// The World map's live layers when the atlas is opened from the World monitor (/atlas/), free of the DOM so they can
// be tested: where a game position goes on the world map, NM timers in words, trails and the heatmap on the world
// map and on an area's map, and the replay of a session. The data comes from the monitor's /api/atlas/ routes.
import { bbox } from "./catalog.js";
import { fitPoint, placeOnShape } from "./mobs.js";

export const API = "/api/atlas";

// The atlas talks to the monitor only when the monitor serves it (the public site has no /api/atlas/).
export const servedByMonitor = (path) => typeof path === "string" && path.startsWith("/atlas/");

// The key of an NM in both the monitor's list and the atlas's key places: "<area id>:<name>".
export const nmKey = (zone, name) => `${zone}:${name}`;

// Where a game position (x, z) in an area goes on the world map: { at, exact } (exact when the area's drawing is
// fitted to the game; an Abyssea area uses its field's fit, a past [S] area its present-day twin's), else a spot
// within the drawn area's outline (rough), else the area's marker (marker: true), else null.
export function worldSpot(zone, x, z, ext) {
  if (!zone) return null;
  const fit = fitPoint(zone.fit || zone.layoutFit || zone.twinFit, x, z);
  if (fit) return { at: fit, exact: true };
  if (zone.shape && x != null && z != null) {
    const p = placeOnShape(ext, bbox(zone.shape), zone.shape, zone.at, x, z);
    if (p) return { at: p, exact: false };
  }
  return zone.at ? { at: zone.at, exact: false, marker: true } : null;
}

// Which player is "me": the one saved before when it is logged in, else the one the travel history saw last
// (recent: names, the latest first), else the first by name.
export function pickMe(players, saved, recent = []) {
  const list = (players || []).filter((p) => p && p.name);
  if (!list.length) return null;
  const known = (recent || []).map((n) => list.find((p) => p.name === n)).find(Boolean);
  return list.find((p) => p.name === saved) || known || [...list].sort((a, b) => a.name.localeCompare(b.name))[0];
}

// (monitor 2.83.0, user 2026-12-21: "If I am logged out, show me the last on location") where "me" was last seen
// while nobody is logged in: the monitor's "last" rows (newest first), the same pick as pickMe, with "seen" = when.
// Null while someone is in the game or the history has nobody.
export function lastSeen(players, last, saved, recent = []) {
  if ((players || []).length) return null;
  const p = pickMe(last, saved, recent);
  return p && p.zone != null ? { ...p, seen: p.t } : null;
}

// Which way someone is heading (degrees, 0 = north, clockwise) from two game positions, or null when they stood still.
export function heading(prev, cur) {
  if (!prev || !cur || prev.zone !== cur.zone) return null;
  const dx = cur.x - prev.x, dz = cur.z - prev.z;
  if (dx * dx + dz * dz < 1) return null;
  return Math.round((Math.atan2(dx, dz) * 180) / Math.PI + 360) % 360;
}

// Seconds as a short duration: "45 s", "12 m", "2 h 14 m", "3 d 4 h".
export function shortTime(s, lang = "en") {
  const ja = lang === "ja";
  s = Math.max(0, Math.round(s));
  if (s < 60) return ja ? `${s}秒` : `${s} s`;
  const m = Math.floor(s / 60);
  if (m < 60) return ja ? `${m}分` : `${m} m`;
  const h = Math.floor(m / 60);
  if (h < 48) return ja ? `${h}時間${m % 60 ? `${m % 60}分` : ""}` : `${h} h${m % 60 ? ` ${m % 60} m` : ""}`;
  const d = Math.floor(h / 24);
  return ja ? `${d}日${h % 24 ? `${h % 24}時間` : ""}` : `${d} d${h % 24 ? ` ${h % 24} h` : ""}`;
}

// Hours of play in words: "12.5 h" / "3,000 h".
export const hoursText = (s, lang = "en") => {
  const h = s / 3600;
  const n = h < 10 ? Math.round(h * 10) / 10 : Math.round(h);
  return lang === "ja" ? `${n.toLocaleString("ja")}時間` : `${n.toLocaleString("en")} h`;
};

// An NM's timer now: the seconds left counted down from when the monitor answered.
export function timeLeft(row, askedAt, now) {
  if (row?.left == null) return null;
  if (row.paused) return row.left;
  return Math.max(0, row.left - Math.max(0, now - askedAt));
}

// The chip an NM gets on the world map: { cls, key, left } (key: the words' i18n key).
//   up: it is up; soon: its timer ends within 30 minutes; respawn / cooldown: a timer runs; ready: a lottery NM whose
//   placeholder may roll it; waiting: after its partner; down: nothing runs; (monitor 2.67.0) hours: outside the game
//   hours it may come out in, left = until they start. null when nothing is known.
export function nmChip(row, askedAt, now) {
  if (!row) return null;
  const left = timeLeft(row, askedAt, now);
  if (row.s === "up") return { cls: "up", key: "nmUp", left: null };
  if (row.s === "respawn" || row.s === "cooldown") {
    if (left === 0) return { cls: "soon", key: row.s === "respawn" ? "nmDue" : "nmReady", left: 0 };
    return { cls: left <= 1800 ? "soon" : row.s, key: row.s === "respawn" ? "nmRespawn" : "nmCooldown", left };
  }
  if (row.s === "ready") return { cls: "ready", key: "nmReady", left: null };
  if (row.s === "hours") return { cls: "waiting", key: "nmHours", left };
  if (row.s === "waiting") return { cls: "waiting", key: "nmWaiting", left: null };
  if (row.s === "down") return { cls: "down", key: "nmDown", left: null };
  return null;
}

// The NMs whose timers end soonest (up ones first), for the "next up" list: [{ row, left }].
export function nextUp(rows, askedAt, now, keep = () => true, most = 8) {
  return (rows || [])
    .filter((r) => keep(r) && (r.s === "up" || ((r.s === "respawn" || r.s === "cooldown") && r.left != null)))
    .map((r) => ({ row: r, left: r.s === "up" ? -1 : timeLeft(r, askedAt, now) }))
    .sort((a, b) => a.left - b.left)
    .slice(0, most);
}

// A trail without the points written mid zone change: the server moves you to where you land in the next area while
// you are still listed in the old one, so travel logs from before monitor 2.60.1 can hold a point tagged with the old
// area at the next area's spot (a long line across the old area). Such a point stands within 2 units of the next
// point, which is in another area. Takes and gives { segs, ... } (the /trail answer); other fields are kept.
export function dropZoningPoints(trail) {
  if (!trail?.segs) return trail;
  const near = (a, b) => Math.abs(a[2] - b[2]) <= 2 && Math.abs(a[3] - b[3]) <= 2;
  const segs = trail.segs.map((seg) => seg.filter((p, i) => !(seg[i + 1] && seg[i + 1][1] !== p[1] && near(p, seg[i + 1]))));
  return { ...trail, segs };
}

// The NMs you beat, each with the way you went to it (user, 2026-12-13, monitor 2.61.0): one journey per kill of
// yours ("death" event with mine), oldest first. A journey starts at the latest of: your kill before, the start of the
// session (trail segment) the kill is in, and when you last came into the NM's area; it ends at the kill.
// trail: the /trail answer with events ({ segs, ko, nm }). Gives [{ n (1, 2, ... in time order), t, start, name, zone,
// x, z, by, who, pts (the trail points of the journey, as in segs), spot ([floor, px, py] on the area map, from the
// trail point nearest the kill, or null), dur (s), dist (game units walked within the area), kos (your knockouts on
// the way), drops ([{ item, itemName }]: what it dropped to you within 2 minutes of the kill) }].
export function nmJourneys(trail) {
  const segs = trail?.segs || [], nm = trail?.nm || [], kos = trail?.ko || [];
  const kills = nm.filter((e) => e.e === "death" && e.mine).sort((a, b) => a.t - b.t);
  const out = [];
  let before = -Infinity;
  for (const k of kills) {
    const seg = segs.find((s) => s.length && s[0][0] <= k.t && k.t <= s[s.length - 1][0] + 60);
    let pts = [], start = k.t, spot = null;
    if (seg) {
      let i = -1;
      for (let j = 0; j < seg.length && seg[j][0] <= k.t; j++) i = j;
      let first = i;
      while (first > 0 && seg[first - 1][1] === k.zone) first--;
      const entered = i >= 0 && seg[i][1] === k.zone ? seg[first][0] : k.t;
      start = Math.max(before, seg[0][0], entered);
      pts = seg.filter((p) => p[0] >= start && p[0] <= k.t);
      const near = [...pts].reverse().find((p) => p[1] === k.zone && p[5] != null);
      if (near) spot = [near[4], near[5], near[6]];
    }
    let dist = 0;
    for (let j = 1; j < pts.length; j++) {
      if (pts[j][1] === pts[j - 1][1]) dist += Math.hypot(pts[j][2] - pts[j - 1][2], pts[j][3] - pts[j - 1][3]);
    }
    const drops = nm.filter((e) => e.e === "drop" && e.mine && e.name === k.name && e.zone === k.zone && e.t >= k.t && e.t <= k.t + 120)
      .map((e) => ({ item: e.item, itemName: e.itemName || null }));
    out.push({
      n: out.length + 1, t: k.t, start, name: k.name, zone: k.zone, x: k.x, z: k.z, by: k.by, who: k.who, pts, spot,
      dur: Math.max(0, k.t - start), dist: Math.round(dist), kos: kos.filter((o) => o.t > start && o.t <= k.t).length, drops,
    });
    before = k.t;
  }
  return out;
}

// The journeys (nmJourneys) grouped by NM (area and name), one trophy each (user, 2026-12-13, monitor 2.62.0): [{ key
// "<zone>:<name>", name, zone, kills (its journeys, oldest first), last (the newest: the trophy stands where it was) }],
// in the order of each NM's last kill.
export function beatGroups(journeys) {
  const by = new Map();
  for (const j of journeys || []) {
    const key = `${j.zone}:${j.name}`;
    if (!by.has(key)) by.set(key, { key, name: j.name, zone: j.zone, kills: [] });
    by.get(key).kills.push(j);
  }
  return [...by.values()].map((g) => ({ ...g, last: g.kills[g.kills.length - 1] })).sort((a, b) => a.last.t - b.last.t);
}

// A level range as the badge writes it: [45, 45] -> "Lv45", [25, 27] -> "Lv25-27", none -> "".
export const levelText = (lv) => (Array.isArray(lv) && lv[0] != null ? `Lv${lv[0]}${lv[1] != null && lv[1] !== lv[0] ? `-${lv[1]}` : ""}` : "");

// Trail segments ([[t, zone, x, z, floor, px, py]]) as lines on the world map: { lines: [[[x, y], ...]], jumps:
// [[from, to]] } (a jump joins two areas the trail went between, or a gap the map could not place).
export function trailOnWorld(segs, byId, extOf) {
  const lines = [], jumps = [];
  for (const seg of segs || []) {
    let cur = [], last = null;
    for (const p of seg) {
      const s = worldSpot(byId.get(p[1]), p[2], p[3], extOf?.(p[1]));
      if (!s) continue;
      if (last && last.zone !== p[1]) {
        if (cur.length > 1) lines.push(cur);
        jumps.push([last.at, s.at]);
        cur = [];
      }
      if (!s.marker || !cur.length || cur[cur.length - 1] !== s.at) cur.push(s.at);
      last = { zone: p[1], at: s.at };
    }
    if (cur.length > 1) lines.push(cur);
  }
  return { lines, jumps };
}

// A trail's points in one area on one floor, as lines on its 512 x 512 map (split where the trail left the floor).
export function trailOnMap(segs, zone, floor) {
  const out = [];
  for (const seg of segs || []) {
    let cur = [];
    for (const p of seg) {
      if (p[1] === zone && p[4] === floor && p[5] != null) cur.push([p[5], p[6]]);
      else if (cur.length) {
        out.push(cur);
        cur = [];
      }
    }
    if (cur.length) out.push(cur);
  }
  return out.filter((l) => l.length > 1 || out.length === 1);
}

// A polyline's SVG path.
export const polyPath = (pts) => (pts.length ? `M${pts.map((p) => `${round1(p[0])} ${round1(p[1])}`).join("L")}` : "");
const round1 = (v) => Math.round(v * 10) / 10;

// The heatmap's colours (a glow on a darkened map): from a deep red where you went once through red, orange and
// yellow to white where you stay most. [stop 0..1, r, g, b, alpha]
export const HEAT_STOPS = [
  [0, 90, 0, 0, 0], [0.12, 110, 4, 0, 0.55], [0.3, 170, 10, 0, 0.85], [0.5, 230, 40, 0, 1],
  [0.7, 255, 120, 0, 1], [0.85, 255, 200, 40, 1], [1, 255, 255, 235, 1],
];
// The colours the legend shows, weak to strong.
export const HEAT_RAMP = [0.18, 0.32, 0.5, 0.66, 0.82, 1].map((t) => heatColor(t));
// The colour at t (0..1) as CSS.
export function heatColor(t) {
  const [r, g, b] = heatRgba(t);
  return `rgb(${r}, ${g}, ${b})`;
}
// [r, g, b, alpha 0..1] at t on the stops.
export function heatRgba(t) {
  const v = Math.max(0, Math.min(1, Number(t) || 0));
  let i = 1;
  while (i < HEAT_STOPS.length - 1 && HEAT_STOPS[i][0] < v) i++;
  const a = HEAT_STOPS[i - 1], b = HEAT_STOPS[i];
  const f = b[0] > a[0] ? Math.max(0, Math.min(1, (v - a[0]) / (b[0] - a[0]))) : 1;
  return [0, 1, 2].map((k) => Math.round(a[k + 1] + (b[k + 1] - a[k + 1]) * f)).concat([a[4] + (b[4] - a[4]) * f]);
}
// 256 colours (r, g, b, a bytes) for a drawn strength 0..255: the canvas's grey heat turned into the glow.
export function heatPalette() {
  const out = new Uint8ClampedArray(256 * 4);
  for (let i = 0; i < 256; i++) {
    const [r, g, b, a] = heatRgba(i / 255);
    out.set([r, g, b, Math.round(a * 255)], i * 4);
  }
  return out;
}
// 0..1 for a value against the largest, on a log scale so a few long stays don't wash out the rest.
export const heatLevel = (v, max) => (v > 0 && max > 0 ? Math.min(1, Math.log1p(v) / Math.log1p(max)) : 0);
// How strongly a spot is drawn: every spot you went through shows (a faint red), the most visited is the strongest.
export const heatStrength = (v, max) => (v > 0 ? 0.22 + 0.78 * heatLevel(v, max) : 0);

// The heatmap on the world map, every spot where it really is: per area { zone, box: {x, y, w, h} (world map pixels),
// r (a spot's radius there), pts: [[x, y, strength]] }, fitted areas exactly and the other drawn areas spread over
// their outline (rough); areas shown as a marker are dots: { zone, at, v, level }. The strengths are against the
// busiest spot anywhere; areas: { zone, v, level } per area.
export function heatOnWorld(heat, byId, mode = "time", extOf = () => null) {
  const k = mode === "visits" ? 1 : 0;
  const areas = Object.entries(heat?.zones || {}).map(([id, v]) => ({ zone: Number(id), v: v[k] })).filter((a) => a.v > 0 && byId.has(a.zone));
  const amax = Math.max(0, ...areas.map((a) => a.v));
  for (const a of areas) a.level = heatLevel(a.v, amax);
  const size = heat?.cell_g || 8;
  let cmax = 0;
  for (const list of Object.values(heat?.g || {})) for (const c of list) if (c[2 + k] > cmax) cmax = c[2 + k];
  const groups = [], dots = [];
  for (const a of areas) {
    const z = byId.get(a.zone);
    const list = (heat?.g?.[String(a.zone)] || []).filter((c) => c[2 + k] > 0);
    const fit = z.fit || z.layoutFit || z.twinFit;
    let spot = null, unit = 0;
    if (Array.isArray(fit) && fit.length === 4) {
      spot = (x, y) => fitPoint(fit, x, y);
      unit = (Math.abs(fit[0]) + Math.abs(fit[2])) / 2;
    } else if (z.shape) {
      const ext = extOf(a.zone), box = bbox(z.shape);
      if (ext && ext[2] > ext[0]) {
        spot = (x, y) => placeOnShape(ext, box, z.shape, z.at, x, y);
        unit = box.w / (ext[2] - ext[0]);
      }
    }
    if (!spot || !list.length) {
      const at = z.at || (z.shape ? (() => { const b = bbox(z.shape); return [b.x + b.w / 2, b.y + b.h / 2]; })() : null);
      if (at) dots.push({ zone: a.zone, at, v: a.v, level: a.level });
      continue;
    }
    const r = Math.max(1.2, size * unit * 0.9);
    const pts = [];
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const c of list) {
      const p = spot((c[0] + 0.5) * size, (c[1] + 0.5) * size);
      if (!p) continue;
      pts.push([p[0], p[1], heatStrength(c[2 + k], cmax)]);
      x0 = Math.min(x0, p[0]); y0 = Math.min(y0, p[1]); x1 = Math.max(x1, p[0]); y1 = Math.max(y1, p[1]);
    }
    if (!pts.length) continue;
    const pad = r * 2.6; // (room for the widest glow, live-history.js paintHeat)
    groups.push({ zone: a.zone, r, pts, box: { x: x0 - pad, y: y0 - pad, w: x1 - x0 + pad * 2, h: y1 - y0 + pad * 2 } });
  }
  return { areas, groups, dots, max: amax, cmax };
}

// The heatmap on an area's map, one floor, in the 512 x 512 picture's pixels: { r, pts: [[x, y, strength]], max }
// (strengths against the busiest spot of that floor, so a quiet area still shows its detail).
export function heatOnMap(heat, zone, floor, mode = "time") {
  const k = mode === "visits" ? 1 : 0;
  const size = heat?.cell_m || 4;
  const list = (heat?.m?.[String(zone)] || []).filter((c) => c[0] === floor && c[3 + k] > 0);
  const max = Math.max(0, ...list.map((c) => c[3 + k]));
  return { r: Math.max(3, size * 1.1), max, pts: list.map((c) => [(c[1] + 0.5) * size, (c[2] + 0.5) * size, heatStrength(c[3 + k], max)]) };
}

// Where a session's player was at time t: the point before it, moved towards the next one when both are in the same
// area and close in time. { zone, x, z, floor, px, py, i } or null before the first point.
export function replayAt(points, t) {
  if (!points?.length || t < points[0][0]) return null;
  let lo = 0, hi = points.length - 1;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (points[mid][0] <= t) lo = mid;
    else hi = mid - 1;
  }
  const a = points[lo], b = points[lo + 1];
  const at = { zone: a[1], x: a[2], z: a[3], floor: a[4], px: a[5], py: a[6], i: lo };
  if (!b || b[1] !== a[1] || b[4] !== a[4] || b[0] - a[0] > 90 || b[0] === a[0]) return at;
  const f = (t - a[0]) / (b[0] - a[0]);
  const mix = (u, v) => (u == null || v == null ? u : u + (v - u) * f);
  return { ...at, x: mix(a[2], b[2]), z: mix(a[3], b[3]), px: mix(a[5], b[5]), py: mix(a[6], b[6]) };
}

// A session's points in one list, oldest first (the trail's segments joined).
export const flatPoints = (segs) => (segs || []).flat().sort((a, b) => a[0] - b[0]);

// The replay's own clock: the trail's segments played one after the other, each break between them (time out of the
// game, often hours or days) cut to `gap` seconds of replay. {spans: [[t0, t1, p0]], total}: a span runs from game
// time t0 to t1 and starts at p0 seconds into the replay.
export function playAxis(segs, gap = 5) {
  const spans = [];
  let p = 0;
  for (const s of [...(segs || [])].filter((s) => s?.length).sort((a, b) => a[0][0] - b[0][0])) {
    const t0 = s[0][0], t1 = s[s.length - 1][0];
    const last = spans[spans.length - 1];
    if (last && t0 <= last[1]) { // (overlapping segments: one span)
      p += Math.max(0, t1 - last[1]);
      last[1] = Math.max(last[1], t1);
      continue;
    }
    if (last) p += gap;
    spans.push([t0, t1, p]);
    p += t1 - t0;
  }
  return { spans, total: p };
}

// Game time -> seconds into the replay (a time in a break counts as the start of the span after it).
export function toPlay(axis, t) {
  const sp = axis?.spans || [];
  if (!sp.length) return 0;
  for (const [t0, t1, p0] of sp) {
    if (t <= t1) return p0 + Math.max(0, t - t0);
  }
  return axis.total;
}

// Seconds into the replay -> game time (in a cut break: the start of the span after it).
export function toTime(axis, p) {
  const sp = axis?.spans || [];
  if (!sp.length) return 0;
  for (const [t0, t1, p0] of sp) {
    if (p <= p0 + (t1 - t0)) return t0 + Math.max(0, p - p0);
  }
  return sp[sp.length - 1][1];
}

// (monitor 2.68.0) Where the replay stood still, on its own clock: [[p0, p1, t0, t1]] for every run of at least `least`
// seconds in which each next point is in the same area and floor and less than `near` game units away (the add-on
// writes a line every few seconds while you move 4 yalms, one a minute while you stand). Runs closer than 5 s of play are
// joined. Points of different segments are never paired (the time away between them is not standing).
export function stillSpans(segs, axis, { near = 4, least = 60 } = {}) {
  const runs = [];
  for (const s of segs || []) {
    let start = null;
    for (let i = 1; i <= (s?.length || 0); i++) {
      const a = s[i - 1], b = s[i];
      const still = b && b[1] === a[1] && b[4] === a[4] && Math.hypot(b[2] - a[2], b[3] - a[3]) < near;
      if (still && start == null) start = a[0];
      if (!still && start != null) {
        if (a[0] - start >= least) runs.push([start, a[0]]);
        start = null;
      }
    }
  }
  const out = [];
  for (const [t0, t1] of runs.sort((x, y) => x[0] - y[0])) {
    const p0 = toPlay(axis, t0), p1 = toPlay(axis, t1);
    const last = out[out.length - 1];
    if (last && p0 - last[1] < 5) {
      last[1] = p1;
      last[3] = t1;
    } else out.push([p0, p1, t0, t1]);
  }
  return out;
}

// (monitor 2.68.0) The days a replay holds, for its "Jump to day": [{key, t, p, play}], t the day's first point, p where
// that is on the replay's clock, play the replay seconds until the next day. dayOf(t) -> "YYYY-MM-DD" (local).
export function replayDays(pts, axis, dayOf = localDay) {
  const days = dayStarts(pts, dayOf).map(({ key, pt }) => ({ key, t: pt[0], p: toPlay(axis, pt[0]) }));
  days.forEach((d, i) => { d.play = (i + 1 < days.length ? days[i + 1].p : axis?.total || 0) - d.p; });
  return days;
}
// (monitor 2.68.0) The first point of each day in a list of points (oldest first): [{key, pt}]; the travel line gets
// a date badge there.
export function dayStarts(pts, dayOf = localDay) {
  const out = [];
  for (const pt of pts || []) {
    const key = dayOf(pt[0]);
    if (!out.length || out[out.length - 1].key !== key) out.push({ key, pt });
  }
  return out;
}
// Trail segments cut where the last day starts: { old: before it, last: that day }. The step over midnight belongs to
// the last day, so the line has no gap.
export function splitLastDay(segs, dayOf = localDay) {
  const newest = (segs || []).flat().reduce((t, p) => Math.max(t, p[0]), 0);
  const day = dayOf(newest);
  const old = [], last = [];
  for (const seg of segs || []) {
    const at = seg.findIndex((p) => dayOf(p[0]) === day);
    if (at < 0) old.push(seg);
    else {
      if (at > 1) old.push(seg.slice(0, at));
      last.push(seg.slice(Math.max(0, at - 1)));
    }
  }
  return { old, last };
}
export function localDay(t) {
  const d = new Date(t * 1000);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

// (monitor 2.68.0) The replay's speeds, slowest first; the [ / ] keys and the - / + buttons step through them.
export const RP_SPEEDS = [1, 2, 5, 10, 20, 30, 60, 120, 180, 300, 600, 900, 1200, 1800, 3600];
export function stepSpeed(speed, dir) {
  const i = RP_SPEEDS.findIndex((s) => s >= speed);
  const at = i < 0 ? RP_SPEEDS.length - 1 : i;
  // (a speed between two steps goes to the next one either way)
  const from = RP_SPEEDS[at] === speed ? at : dir > 0 ? at - 1 : at;
  return RP_SPEEDS[Math.max(0, Math.min(RP_SPEEDS.length - 1, from + dir))];
}

// (monitor 2.68.0) How far the arrow keys move the replay: 10 s of watching at the speed it plays (Shift: a minute),
// in replay seconds.
export const skipStep = (speed, big = false) => (big ? 60 : 10) * Math.max(1, speed || 1);

// The time range of a trail choice: "session" (the open or last session), "today", "week", "all".
export function rangeOf(choice, sessions, now) {
  const day = new Date(now * 1000);
  day.setHours(0, 0, 0, 0);
  if (choice === "today") return [Math.floor(day.getTime() / 1000), now + 60];
  if (choice === "week") return [now - 7 * 86400, now + 60];
  if (choice === "all") return [0, now + 60];
  const s = sessions?.[0];
  return s ? [s.start, s.open ? now + 60 : s.end] : [now - 3600, now + 60];
}

// The best places to camp for a level from the hunting ranks (library.js rankHunting), with how many areas away each
// is from where you stand (routes.js findRoute; null when there is no way): the top `most`.
export function campsFrom(ranked, meZone, route, most = 5) {
  return (ranked || []).slice(0, most).map((h, i) => {
    const steps = meZone != null && route ? route(meZone, h.zone) : null;
    return { ...h, n: i + 1, hops: steps ? steps.length - 1 : null };
  });
}

// The NM log's newest event of each kind for each NM: { key: { spawn, death, ... } } (events oldest first).
export function lastEvents(events) {
  const out = {};
  for (const e of events || []) {
    const k = nmKey(e.zone, e.name);
    (out[k] ||= {})[e.e] = e;
  }
  return out;
}

// An event of the NM log as a line for the replay and the live feed: { key, vars } (words in i18n.js).
export function eventLine(e) {
  if (e.e === "spawn") return { key: "evSpawn", vars: { n: e.name } };
  if (e.e === "death") return { key: e.mine ? "evKillMine" : "evKill", vars: { n: e.name, by: e.by || "?" } };
  if (e.e === "despawn") return { key: "evGone", vars: { n: e.name } };
  if (e.e === "drop") return { key: e.mine ? "evDropMine" : "evDrop", vars: { n: e.name, item: e.itemName || e.item || "?" } };
  if (e.e === "slain") return { key: "evSlain", vars: { n: e.name } };
  if (e.e === "ko") return { key: "evKo", vars: { by: e.by || "?" } };
  return null;
}
