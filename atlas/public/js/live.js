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
//   placeholder may roll it; waiting: after its partner; down: nothing runs. null when nothing is known.
export function nmChip(row, askedAt, now) {
  if (!row) return null;
  const left = timeLeft(row, askedAt, now);
  if (row.s === "up") return { cls: "up", key: "nmUp", left: null };
  if (row.s === "respawn" || row.s === "cooldown") {
    if (left === 0) return { cls: "soon", key: row.s === "respawn" ? "nmDue" : "nmReady", left: 0 };
    return { cls: left <= 1800 ? "soon" : row.s, key: row.s === "respawn" ? "nmRespawn" : "nmCooldown", left };
  }
  if (row.s === "ready") return { cls: "ready", key: "nmReady", left: null };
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

// The heatmap's colours, light to strong (a colour-blind safe ramp, viridis-like, ending in a warm yellow).
export const HEAT_RAMP = ["#3b0f70", "#5c3c9c", "#2c728e", "#27ad81", "#8fd744", "#fde725"];
// A value's colour on the ramp; t is 0..1 (a log scale is applied by heatLevel).
export function heatColor(t) {
  const n = HEAT_RAMP.length - 1;
  const i = Math.max(0, Math.min(n, Math.round(t * n)));
  return HEAT_RAMP[i];
}
// 0..1 for a value against the largest, on a log scale so a few long stays don't wash out the rest.
export const heatLevel = (v, max) => (v > 0 && max > 0 ? Math.log1p(v) / Math.log1p(max) : 0);

// The heatmap on the world map: per area { zone, v, level } (time or visits) and spots of ground in fitted areas as
// small squares { x, y, size, v, level }.
export function heatOnWorld(heat, byId, mode = "time") {
  const k = mode === "visits" ? 1 : 0;
  const areas = Object.entries(heat?.zones || {}).map(([id, v]) => ({ zone: Number(id), v: v[k] })).filter((a) => a.v > 0 && byId.has(a.zone));
  const amax = Math.max(0, ...areas.map((a) => a.v));
  for (const a of areas) a.level = heatLevel(a.v, amax);
  const cells = [];
  const size = heat?.cell_g || 20;
  for (const [id, list] of Object.entries(heat?.g || {})) {
    const z = byId.get(Number(id));
    const fit = z?.fit || z?.layoutFit || z?.twinFit;
    if (!fit) continue;
    for (const c of list) {
      const v = c[2 + k];
      if (!(v > 0)) continue;
      const a = fitPoint(fit, c[0] * size, c[1] * size), b = fitPoint(fit, (c[0] + 1) * size, (c[1] + 1) * size);
      cells.push({ x: Math.min(a[0], b[0]), y: Math.min(a[1], b[1]), w: Math.abs(b[0] - a[0]), h: Math.abs(b[1] - a[1]), v });
    }
  }
  const cmax = Math.max(0, ...cells.map((c) => c.v));
  for (const c of cells) c.level = heatLevel(c.v, cmax);
  return { areas, cells, max: amax };
}

// The heatmap on an area's map, one floor: [{ x, y, size, v, level }] in the 512 x 512 picture's pixels.
export function heatOnMap(heat, zone, floor, mode = "time") {
  const k = mode === "visits" ? 1 : 0;
  const size = heat?.cell_m || 16;
  const list = (heat?.m?.[String(zone)] || []).filter((c) => c[0] === floor && c[3 + k] > 0);
  const max = Math.max(0, ...list.map((c) => c[3 + k]));
  return list.map((c) => ({ x: c[1] * size, y: c[2] * size, size, v: c[3 + k], level: heatLevel(c[3 + k], max) }));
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
