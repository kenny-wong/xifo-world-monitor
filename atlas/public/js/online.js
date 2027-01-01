// The Live Players tab (monitor 2.91.0), free of the DOM so it can be tested: which players still show and how, the list's
// filter and order, and the "Online now" counts. A player is a row of the monitor's /api/online:
// { id, name (null = anonymous), job, sub, lvl, slvl, zone, x, y, z, doing, every, t, map?, c?, grid? }.
// Those who logged out come as rows too, in a list of their own ("offline"): where they were last, t = last active.
import { declutter, edgePointer } from "./labels.js";

export const JOBS = ["WAR", "MNK", "WHM", "BLM", "RDM", "THF", "PLD", "DRK", "BST", "BRD", "RNG", "SAM", "NIN", "DRG", "SMN", "BLU", "COR", "PUP", "DNC", "SCH", "GEO", "RUN"];
export const DOING = ["fighting", "resting", "travelling", "town", "crafting", "fishing", "away"];
export const BANDS = [[1, 29], [30, 49], [50, 64], [65, 74], [75, 99]];

// zoomed out past FAR_S with COUNT_FROM players or more: a count for each region in place of its players
export const FAR_S = 0.07;
export const COUNT_FROM = 25;

// How soon the page asks the monitor again: soon while sharing is on and the first list is on its way (just after the
// monitor started), else every POLL_MS. Only this PC's monitor is asked; its own syncs keep their pace.
export const POLL_MS = 5000, SOON_MS = 500, OUT_MS = 2000; // (OUT_MS: not logged in to the game yet)
export const askAgainMs = (d) => (d?.share && d.state === "wait" ? SOON_MS : d?.share && d.state === "out" ? OUT_MS : POLL_MS);

// The bots of your own world: small zoomed out, where hundreds share the map, growing as you zoom in (px at map scale
// s). Always smaller than a player's icon. In full colour with an edge of their own since 2.97.1 (bot-icons.js).
const BOT_FROM = { s: 0.21, px: 12 }, BOT_TO = { s: 0.5, px: 20 };
export function botLook(s) {
  const k = Math.min(1, Math.max(0, (s - BOT_FROM.s) / (BOT_TO.s - BOT_FROM.s)));
  return Math.round((BOT_FROM.px + k * (BOT_TO.px - BOT_FROM.px)) * 10) / 10;
}

// A player goes when two syncs were missed.
export const ageOf = (r, now) => Math.max(0, now - r.t);
export const isGone = (r, now) => ageOf(r, now) > r.every * 2.5 + 5;
// (2.104.1) Whether someone missed them is judged at the time our list was fetched (d.last), not now: the list is
// renewed only at our own sync, and who syncs more often than we do is not gone meanwhile. Once our own list is that
// old too (our syncs fail), it is judged now.
export const listAt = (d, now) => (d?.last != null && !isGone({ t: d.last, every: Math.max(d.every, d.pace || 0) }, now) ? d.last : now);
export const present = (rows, at) => (rows || []).filter((r) => !isGone(r, at));

// Who logged out or went quiet within the last day, the latest first. Someone the monitor's last answer still had as
// playing (rows) counts once their news is too old, but only while our own syncs work (ok): with no news of anybody
// nobody is known to be offline.
export const OFFLINE_S = 86400;
export const offlineNow = (rows, offline, now, ok = true, at = now) => [...(ok ? (rows || []).filter((r) => r.keep && isGone(r, at)) : []), ...(offline || [])]
  .filter((r) => ageOf(r, now) < OFFLINE_S).sort((a, b) => b.t - a.t);

// Is t (seconds) on the same day as now, on this PC's calendar?
export const isToday = (t, now) => new Date(t * 1000).toDateString() === new Date(now * 1000).toDateString();

export const doingOf = (r) => (DOING.includes(r.doing) ? r.doing : "travelling");
export const codeOf = (r) => String(r.id || "").slice(0, 4).toUpperCase(); // tells anonymous players apart
export const jobText = (r) => `${r.job}${r.lvl}${r.sub ? `/${r.sub}${r.slvl || ""}` : ""}`;

// The list: rows whose name or area holds the words, of one job (or all), in the order asked for.
export function listPlayers(rows, { q = "", job = "", sort = "lv" } = {}, nameOf, areaOf) {
  const words = q.trim().toLowerCase();
  const by = {
    lv: (a, b) => b.lvl - a.lvl,
    name: () => 0,
    area: (a, b) => areaOf(a).localeCompare(areaOf(b)) || b.lvl - a.lvl,
    age: (a, b) => b.t - a.t,
  };
  return rows
    .filter((r) => (!job || r.job === job) && (!words || nameOf(r).toLowerCase().includes(words) || areaOf(r).toLowerCase().includes(words)))
    .sort((a, b) => (by[sort] || by.lv)(a, b) || nameOf(a).localeCompare(nameOf(b)));
}

// The order the list starts in: the one chosen, else grouped by what people are doing (2.121.1). Until 2.121.0 it was kept
// as `sort` and written with any other setting, so "lv" there does not say that somebody chose it.
export const ORDERS = ["doing", "lv", "name", "area", "age"];
export const startOrder = (saved) => (ORDERS.includes(saved.order) ? saved.order : ["name", "area", "age"].includes(saved.sort) ? saved.sort : "doing");

// The list under a heading for each activity (2.121.0): [[doing, rows]] in DOING's order, only those somebody is in. The
// rows keep the order they come in (listPlayers: by level).
export const byDoing = (rows) => DOING.map((d) => [d, rows.filter((r) => doingOf(r) === d)]).filter(([, of]) => of.length);

const counted = (rows, key) => {
  const n = new Map();
  for (const r of rows) n.set(key(r), (n.get(key(r)) || 0) + 1);
  return [...n].sort((a, b) => b[1] - a[1] || String(a[0]).localeCompare(String(b[0])));
};

// "Online now": how many, the busiest areas, jobs and level bands [[lo, hi], n], the most first (bands in order).
export function countPlayers(rows) {
  return {
    total: rows.length,
    areas: counted(rows, (r) => r.zone),
    jobs: counted(rows, (r) => r.job),
    bands: BANDS.map(([lo, hi]) => [[lo, hi], rows.filter((r) => r.lvl >= lo && r.lvl <= hi).length]),
    doing: Object.fromEntries(DOING.map((d) => [d, rows.filter((r) => doingOf(r) === d).length])),
  };
}

// Names on the map. Boxes {key, x, y, w, h, prio} in screen px; keys "p:..." online, "o:..." offline, "me" you. Every
// online name shows (2.104.3): under its icon when there is room, else above it or a line or more away, clear of the
// other names and of the icons of who is playing (it may cover who is offline). An offline name shows only where it
// covers no icon and no name (a picked one's always). Returns a Map: the key of each name to show -> its shift down.
// 16 lines below the icon and 16 above it, the nearest first: 0, -56, 23, -79, ... (up: the first one above it)
const nameShifts = (up) => Array.from({ length: 16 }, (_, k) => [23 * k, up - 23 * k]).flat();
const over = (a, b, dy = 0) => a.x < b.x + b.w && b.x < a.x + a.w && a.y + dy < b.y + b.h && b.y < a.y + dy + a.h;
export function placeNames(tags, icons, up = -56) {
  const shifts = nameShifts(up);
  const there = icons.filter((i) => i.key[0] !== "o"), taken = [], out = new Map();
  const online = tags.filter((t) => t.key[0] === "p").sort((a, b) => b.prio - a.prio || a.y - b.y || a.x - b.x);
  for (const tag of online) {
    const clear = (boxes, dy) => !boxes.some((b) => over(tag, b, dy));
    // (packed too tight for that: clear of the names at least, and at worst under its icon anyway)
    const dy = shifts.find((d) => clear(taken, d) && clear(there, d)) ?? shifts.find((d) => clear(taken, d)) ?? 0;
    taken.push({ ...tag, y: tag.y + dy });
    out.set(tag.key, dy);
  }
  const rest = tags.filter((t) => t.key[0] === "o" && (t.prio > 1
    || !taken.some((b) => over(t, b)) && !icons.some((i) => i.key !== t.key && over(t, i))));
  for (const key of declutter(rest)) out.set(key, 0);
  return out;
}

// (2.132.0) The level on an icon, "Lv45" on a plate across its lower edge (players.css). plates: whether they are on.
// What an icon takes up on the map, for placeNames: boxes round its middle (x, y), yours with the YOU tag over it.
export function markBoxes(key, x, y, plates) {
  if (key === "me") return [{ key, x: x - 22, y: y - 40, w: 44, h: plates ? 66 : 55 }];
  return [{ key, x: x - 15, y: y - 15, w: 30, h: 30 }, ...(plates ? [{ key, x: x - 18, y: y + (key[0] === "o" ? 3 : 6), w: 36, h: 17 }] : [])];
}
// How far under the middle its name starts, and the first shift that takes it above the icon.
export const nameTop = (key, plates) => (!plates ? 18 : key[0] === "o" ? 20 : 24);
export const nameUp = (plates) => (plates ? -62 : -56);

// Who is online but outside the part of the map in view (2.105.0): a tag each at the edge, towards them. items:
// [{key, px, py (screen px), w (the tag's width), prio}]; view: {w, h}; blocked: boxes {x, y, w, h} to leave free. The
// higher prio and then the nearer go first; a tag slides along its edge to find room, and one that finds none is
// counted on the nearest tag. Returns [{key, x, y (its middle), angle (degrees, towards them), more: [keys]}].
export const PIN_H = 26;
const SLIDES = [0, ...Array.from({ length: 12 }, (_, k) => [k + 1, -k - 1]).flat()];
const PIN_EDGE = 6, PIN_INSET = 28;
export function edgePins(items, view, blocked = []) {
  if (view.w < 160 || view.h < 100) return []; // (the tab is not on screen)
  const off = [];
  for (const it of items) {
    const e = edgePointer(it.px, it.py, view.w, view.h, { inset: PIN_INSET });
    if (e) off.push({ it, e, far: Math.hypot(it.px - view.w / 2, it.py - view.h / 2) });
  }
  off.sort((a, b) => b.it.prio - a.it.prio || a.far - b.far);
  const taken = [...blocked], pins = [], full = new Set(); // full: places that had no room (hundreds may ask)
  const within = (v, half, size) => Math.min(Math.max(v, PIN_EDGE + half), size - PIN_EDGE - half);
  for (const { it, e } of off) {
    const side = e.x <= PIN_INSET + 0.5 || e.x >= view.w - PIN_INSET - 0.5; // on the left or right edge: slides up and down
    const asked = `${Math.round(e.x / 32)},${Math.round(e.y / 32)},${Math.round(it.w / 32)}`;
    let spot = null;
    for (const k of full.has(asked) ? [] : SLIDES) {
      const x = within(e.x + (side ? 0 : k * 32), it.w / 2, view.w), y = within(e.y + (side ? k * (PIN_H + 4) : 0), PIN_H / 2, view.h);
      const box = { x: x - it.w / 2, y: y - PIN_H / 2, w: it.w, h: PIN_H };
      if (!taken.some((b) => over(box, b))) {
        spot = { x, y, box };
        break;
      }
    }
    if (!spot) full.add(asked);
    if (!spot && pins.length) {
      const gap = (p) => Math.hypot(p.x - e.x, p.y - e.y);
      pins.reduce((a, b) => (gap(b) < gap(a) ? b : a)).more.push(it.key);
      continue;
    }
    const x = spot ? spot.x : within(e.x, it.w / 2, view.w), y = spot ? spot.y : within(e.y, PIN_H / 2, view.h);
    if (spot) taken.push(spot.box);
    pins.push({ key: it.key, x, y, angle: (Math.atan2(it.py - y, it.px - x) * 180) / Math.PI, more: [] });
  }
  return pins;
}

// Zoomed far out: one count per region, in the middle of its players. spots: [{ r, at: [x, y], region }].
export function regionCounts(spots) {
  const by = new Map();
  for (const s of spots) {
    const g = by.get(s.region) || { region: s.region, n: 0, x: 0, y: 0, spots: [] };
    g.n++;
    g.x += s.at[0];
    g.y += s.at[1];
    g.spots.push(s);
    by.set(s.region, g);
  }
  return [...by.values()].map((g) => ({ region: g.region, n: g.n, at: [g.x / g.n, g.y / g.n], spots: g.spots }));
}

// Players at one and the same spot (an area that is only a marker on the map) stand beside each other: screen px
// offsets by id, in a spiral round the spot, the same for the same players.
export function fanOut(spots, step = 15) {
  const groups = new Map();
  for (const s of spots) {
    const key = s.at.map(Math.round).join();
    groups.set(key, [...(groups.get(key) || []), s.r.id]);
  }
  const out = new Map();
  for (const ids of groups.values()) {
    if (ids.length < 2) continue;
    ids.sort().forEach((id, i) => {
      const a = i * 2.39996, d = step * Math.sqrt(i + 0.5);
      out.set(id, [Math.round(Math.cos(a) * d), Math.round(Math.sin(a) * d)]);
    });
  }
  return out;
}

// (2.120.1) "Offline now" under "Online now": open while what it needs (its heading and two rows) is left of the column,
// else folded; chosen (true / false) is what a click asked for. max: how tall it may be (px; null: its usual share).
export function offFold(room, need, chosen = null) {
  const fits = room >= need;
  return { open: chosen ?? fits, fits, max: fits ? Math.floor(room) : null };
}
