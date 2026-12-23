// The Live Players tab (monitor 2.91.0), free of the DOM so it can be tested: which players still show and how, the list's
// filter and order, and the "Online now" counts. A player is a row of the monitor's /api/online:
// { id, name (null = anonymous), job, sub, lvl, slvl, zone, x, y, z, doing, every, t, map?, c?, grid? }.
// Those who logged out come as rows too, in a list of their own ("offline"): where they were last, t = last active.
export const JOBS = ["WAR", "MNK", "WHM", "BLM", "RDM", "THF", "PLD", "DRK", "BST", "BRD", "RNG", "SAM", "NIN", "DRG", "SMN", "BLU", "COR", "PUP", "DNC", "SCH", "GEO", "RUN"];
export const DOING = ["fighting", "resting", "travelling", "town", "crafting", "fishing", "away"];
export const BANDS = [[1, 29], [30, 49], [50, 64], [65, 74], [75, 99]];

// zoomed out past FAR_S with COUNT_FROM players or more: a count for each region in place of its players
export const FAR_S = 0.07;
export const COUNT_FROM = 25;

// How soon the page asks the monitor again: soon while sharing is on and the first list is on its way (just after the
// monitor started), else every POLL_MS. Only this PC's monitor is asked; its own syncs keep their pace.
export const POLL_MS = 5000, SOON_MS = 500;
export const askAgainMs = (d) => (d?.share && d.state === "wait" ? SOON_MS : POLL_MS);

// The bots of your own world: small and faint zoomed out, where hundreds share the map, growing as you zoom in
// (px and opacity at map scale s). Always smaller than a player's icon, and without its white outline.
const BOT_FROM = { s: 0.21, px: 12, o: 0.6 }, BOT_TO = { s: 0.5, px: 20, o: 0.75 };
export function botLook(s) {
  const k = Math.min(1, Math.max(0, (s - BOT_FROM.s) / (BOT_TO.s - BOT_FROM.s)));
  return { px: Math.round((BOT_FROM.px + k * (BOT_TO.px - BOT_FROM.px)) * 10) / 10, o: Math.round((BOT_FROM.o + k * (BOT_TO.o - BOT_FROM.o)) * 100) / 100 };
}

// A player fades when a sync is late and goes when two were missed.
export const ageOf = (r, now) => Math.max(0, now - r.t);
export const isStale = (r, now) => ageOf(r, now) > r.every * 1.5 + 5;
export const isGone = (r, now) => ageOf(r, now) > r.every * 2.5 + 5;
export const present = (rows, now) => (rows || []).filter((r) => !isGone(r, now));

// Who logged out or went quiet within the last day, the latest first. Someone the monitor's last answer still had as
// playing (rows) counts once their news is too old, but only while our own syncs work (ok): with no news of anybody
// nobody is known to be offline.
export const OFFLINE_S = 86400;
export const offlineNow = (rows, offline, now, ok = true) => [...(ok ? (rows || []).filter((r) => r.keep && isGone(r, now)) : []), ...(offline || [])]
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
