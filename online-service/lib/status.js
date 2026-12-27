// The rules of the shared service, free of Cloudflare so they can be tested: what a monitor may send, how often
// everyone may sync, and what the others get to see.

export const JOBS = ["WAR", "MNK", "WHM", "BLM", "RDM", "THF", "PLD", "DRK", "BST", "BRD", "RNG", "SAM", "NIN", "DRG", "SMN", "BLU", "COR", "PUP", "DNC", "SCH", "GEO", "RUN"];
export const DOING = ["fighting", "resting", "travelling", "town", "crafting", "fishing", "away"];
export const EVERY = [60, 300, 900, 1800, 3600]; // the player's choice, seconds
// What the service may ask for. The first is the shortest anyone syncs, whatever their choice: every sync writes a row,
// and the free plan counts them (100,000 a day for the whole account).
export const PACES = [180, 300, 600, 900, 1800, 3600];
export const DAILY_SYNCS = 40000;
export const KEEP_S = 3 * 3600; // a row goes this long after its last sync
export const OFFLINE_S = 86400; // or this long, shown as offline, when its monitor asked for that (keep)
export const MIN_GAP_S = 15; // one player's syncs are at least this far apart
export const COLS = ["id", "name", "job", "sub", "lv", "slv", "zone", "x", "y", "z", "doing", "every", "age", "keep"];

const int = (v, lo, hi) => (Number.isInteger(v) && v >= lo && v <= hi ? v : null);
const round10 = (v) => Math.round(v / 10) * 10 + 0; // (+ 0: no -0)

// What a monitor sent, checked: { install, row } or { error }. The position is rounded again here, so a changed
// monitor cannot store a finer one.
export function readStatus(body) {
  if (!body || typeof body !== "object" || body.v !== 1) return { error: "v must be 1" };
  if (!validInstall(body.install)) return { error: "install must be 32 hex digits" };
  const name = body.name === null || body.name === undefined ? null : body.name;
  if (name !== null && !(typeof name === "string" && /^[A-Za-z]{3,15}$/.test(name))) return { error: "name must be 3 to 15 letters" };
  if (!JOBS.includes(body.job)) return { error: "unknown job" };
  const sub = body.sub || "";
  if (sub && !JOBS.includes(sub)) return { error: "unknown support job" };
  const lv = int(body.lv, 1, 99), slv = int(body.slv ?? 0, 0, 99), zone = int(body.zone, 0, 999);
  if (lv === null || slv === null) return { error: "bad level" };
  if (zone === null) return { error: "bad area" };
  const pos = body.pos;
  if (!Array.isArray(pos) || pos.length !== 3 || !pos.every((v) => typeof v === "number" && Math.abs(v) <= 5000)) return { error: "bad position" };
  if (!DOING.includes(body.doing)) return { error: "unknown activity" };
  if (!EVERY.includes(body.every)) return { error: "bad interval" };
  if (body.keep !== undefined && typeof body.keep !== "boolean") return { error: "bad keep" };
  if (body.stats !== undefined && typeof body.stats !== "boolean") return { error: "bad stats" };
  const [x, y, z] = pos.map(round10);
  return { install: body.install, row: { name: name && name[0].toUpperCase() + name.slice(1).toLowerCase(), job: body.job, sub, lv, slv, zone, x, y, z, doing: body.doing, every: body.every, keep: body.keep ? 1 : 0, stats: body.stats ? 1 : 0 } };
}

export const validInstall = (s) => typeof s === "string" && /^[0-9a-f]{32}$/.test(s);

// The id others see and the table's key: a hash, so nobody can sync or leave in another player's place.
export async function publicId(install) {
  const h = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`xifo-online:${install}`));
  return [...new Uint8Array(h)].slice(0, 8).map((b) => b.toString(16).padStart(2, "0")).join("");
}

// How often everyone may sync: the shortest pace that keeps the players online now within the daily budget if they
// all played around the clock. rows: [{ every, age }]. Who counts as online depends on the pace itself (at a slow pace
// a row is old but not gone), so each pace is judged by the rows that would still be there at it; otherwise a slowed
// down crowd would look small, be sped up, and so on. (Stable because no step is more than 2.5 times the one before.)
export function paceFor(rows, budget = DAILY_SYNCS) {
  for (const pace of PACES) {
    const syncs = rows.reduce((n, r) => (isGone(r.age, r.every, pace) ? n : n + 86400 / Math.max(r.every, pace)), 0);
    if (syncs <= budget) return pace;
  }
  return PACES[PACES.length - 1];
}

// A row is old news after 2.5 of its intervals. pace: the interval the service asked for, when longer.
export const isGone = (age, every, pace = 0) => age > Math.max(every, pace) * 2.5 + 5;

// (monitor 2.101.0) The most players at once as the reply tells it: { day: [n, age], ever: [n, age] }, age in seconds
// before the list was read. day and ever are rows of the peaks table ({ n, at }) or nothing.
export function peakOf(day, ever, nowMs) {
  const one = (r) => (r ? [r.n, Math.max(0, Math.round((nowMs - Date.parse(r.at)) / 1000))] : null);
  return { day: one(day), ever: one(ever) };
}

// The table's rows as the lists everyone gets: arrays in the order of COLS, the newest news first. players: who plays
// now. offline: who logged out or went quiet within the last day, where they were last (only rows with keep; a list
// of its own, so that older monitors do not show them as playing).
export function listOf(rows, nowMs, budget) {
  const aged = rows.map((r) => ({ ...r, age: Math.max(0, Math.round((nowMs - Date.parse(r.seen)) / 1000)) }));
  const on = aged.filter((r) => !r.off);
  const pace = paceFor(on.map((r) => ({ every: r.every_s, age: r.age })), budget);
  const out = (r) => r.off || isGone(r.age, r.every_s, pace);
  const list = (rows2, max) => rows2.sort((a, b) => a.age - b.age).slice(0, max)
    .map((r) => [r.id, r.name, r.job, r.sub, r.lv, r.slv, r.zone, r.x, r.y, r.z, r.doing, Math.max(r.every_s, pace), r.age, r.keep ? 1 : 0]);
  const playing = aged.filter((r) => !out(r));
  return { pace, count: playing.length, players: list(playing, 2000), offline: list(aged.filter((r) => out(r) && r.keep && r.age < OFFLINE_S), 1000) };
}

// Counts requests per key in memory: allow(key) is false after max in a window. Nothing is written down.
export function limiter(max, windowMs, now = Date.now) {
  let start = 0, seen = new Map();
  return (key) => {
    const t = now();
    if (t - start >= windowMs) {
      start = t;
      seen = new Map();
    }
    const n = (seen.get(key) || 0) + 1;
    seen.set(key, n);
    return n <= max;
  };
}

// The address to send monitors to, or null: only a plain https:// host that is not this one.
export function movedTo(value, here) {
  try {
    const u = new URL(String(value || "").trim());
    return u.protocol === "https:" && u.host !== here && u.pathname === "/" && !u.search && !u.username ? u.origin : null;
  } catch {
    return null;
  }
}

export const isoAt = (ms) => new Date(ms).toISOString().replace(/\.\d{3}Z$/, "Z");
