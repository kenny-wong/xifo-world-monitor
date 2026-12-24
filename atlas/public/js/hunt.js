// Where to hunt for a level: how much experience a monster gives, how it checks against you, and the areas ranked by
// both. Free of the DOM (hunt-ui.js draws it). exp: { min, rows } of game/mobs.json.
import { isAggro, isNm } from "./mobs.js";

// ---- experience and how a monster checks ----

// Base experience for one kill at a player level (the server's GetBaseExp: row = monster - player level, column =
// the player's 5-level bracket).
export function baseExp(table, player, mob) {
  if (!table?.rows?.length || !player) return 0;
  const p = Math.min(99, player);
  const row = Math.max(0, Math.min(table.rows.length - 1, mob - p - table.min));
  return table.rows[row][Math.min(19, Math.floor((p - 1) / 5))] || 0;
}

// How a monster checks against the player (approximately, by the level difference): too weak (no experience), easy
// prey, decent challenge, even match, tough, very tough, incredibly tough.
export const CONS = ["tw", "ep", "dc", "em", "t", "vt", "it"];
export function conOf(table, player, mob) {
  const d = mob - player;
  if (d >= 5) return "it";
  if (d >= 3) return "vt";
  if (d >= 1) return "t";
  if (d === 0) return "em";
  if (table && baseExp(table, player, mob) === 0) return "tw";
  return d >= -3 ? "dc" : "ep";
}

// How much each level difference is worth to hunt, alone or with a party (multiplies the experience per kill).
const WEIGHTS = {
  solo: (d) => (d <= -9 ? 0 : d <= -6 ? 0.35 : d <= 0 ? 1 : d === 1 ? 0.6 : d === 2 ? 0.25 : 0),
  party: (d) => (d <= -3 ? 0 : d <= -1 ? 0.2 : d <= 1 ? 0.6 : d <= 4 ? 1 : d === 5 ? 0.55 : d === 6 ? 0.25 : 0),
};
// Aggressive monsters this far above you or more are trouble.
const DANGER = { solo: 3, party: 7 };
export const HUNT_MODES = Object.keys(WEIGHTS);

// One area for one player level: { score, prey: [{ name, lo, hi, n, exp, con, aggro }], danger: [names] }.
// Notorious monsters and those that don't respawn by themselves don't count.
export function huntArea(rows, table, player, mode = "solo") {
  const w = WEIGHTS[mode] || WEIGHTS.solo;
  const prey = new Map();
  const danger = new Set();
  let score = 0;
  for (const r of rows) {
    if (isNm(r) || !r.respawn || r.lo > 99) continue;
    let sum = 0, exp = 0;
    for (let lv = r.lo; lv <= r.hi; lv++) {
      const e = baseExp(table, player, lv);
      sum += w(lv - player) * e;
      exp += e;
    }
    const span = r.hi - r.lo + 1;
    if (isAggro(r) && r.lo - player >= DANGER[mode]) danger.add(r.name);
    if (sum <= 0) continue;
    score += (r.n * sum) / span;
    const p = prey.get(r.name) || { name: r.name, eco: r.eco, lo: r.lo, hi: r.hi, n: 0, exp: 0, aggro: false, weight: 0 };
    p.lo = Math.min(p.lo, r.lo);
    p.hi = Math.max(p.hi, r.hi);
    p.n += r.n;
    p.weight += (r.n * sum) / span;
    p.exp = Math.max(p.exp, Math.round(exp / span));
    p.aggro ||= isAggro(r);
    prey.set(r.name, p);
  }
  const list = [...prey.values()].sort((a, b) => b.weight - a.weight)
    .map((p) => ({ ...p, con: conOf(table, player, Math.round((p.lo + p.hi) / 2)) }));
  return { score, prey: list, danger: [...danger] };
}

// The areas to hunt in for a range of player levels, best first: [{ zone, score, prey, danger, best: [lo, hi] }].
// byZone: Map zone -> rows; ok(zone) says whether an area may be suggested (shown, a field or dungeon...).
export function rankHunting(byZone, table, lo, hi, mode = "solo", ok = () => true) {
  const a = Math.max(1, Math.min(lo, hi)), b = Math.min(99, Math.max(lo, hi));
  const out = [];
  for (const [zone, rows] of byZone) {
    if (!ok(zone)) continue;
    const per = [];
    for (let p = a; p <= b; p++) per.push(huntArea(rows, table, p, mode));
    const total = per.reduce((s, x) => s + x.score, 0) / per.length;
    if (total <= 0) continue;
    const top = Math.max(...per.map((x) => x.score));
    const good = per.map((x, i) => (x.score >= top * 0.5 ? a + i : null)).filter((v) => v != null);
    const mid = per[Math.floor(per.length / 2)].score > 0 ? per[Math.floor(per.length / 2)] : per.find((x) => x.score === top);
    const danger = per[per.length - 1].danger; // aggressive ones well above the top of the range
    out.push({ zone, score: total, prey: mid.prey, danger, best: [good[0], good[good.length - 1]] });
  }
  return out.sort((x, y) => y.score - x.score);
}

// Bands for colouring the map by hunting: 4 best ... 1 some, 0 none (relative to the best area).
export function huntBand(score, best) {
  if (!score || !best) return 0;
  const r = score / best;
  return r >= 0.6 ? 4 : r >= 0.35 ? 3 : r >= 0.15 ? 2 : 1;
}
export const HUNT_COLORS = ["#64748b", "#38bdf8", "#22c55e", "#facc15", "#f97316"];
