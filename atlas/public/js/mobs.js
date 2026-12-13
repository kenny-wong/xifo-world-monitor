// The monster library and the hunting suggestions, free of the DOM.
// Data: game/mobs.json (tools/extract_mobs.py): { sp: {species: [family, ecosystem]}, exp: {min, rows},
// zones: {zone: {ext: [x0, z0, x1, z1], m: [[name, lo, hi, species, flags, count, respawn], ...]}},
// keys: [["hnm" | "pop", zone, species, name, x, z, grid, [lo, hi], hp, window] | ["tp", zone, kind, name, x, z, grid]] }.

export const FLAG = {
  aggro: 1, link: 2, nm: 4, sight: 8, sound: 16, magic: 32, blood: 64, scent: 128, truesight: 256, ability: 512,
  night: 1024, weather: 2048,
};
export const DETECTS = ["sight", "sound", "magic", "blood", "scent", "truesight", "ability"];

// Ecosystems (data/ecosystems.yaml), in the order the filter lists them, with their names.
export const ECOSYSTEMS = [
  { key: "amorph", en: "Amorph", ja: "アモルフ" },
  { key: "aquan", en: "Aquan", ja: "水棲類" },
  { key: "arcana", en: "Arcana", ja: "アルカナ" },
  { key: "archaic_machine", en: "Archaic Machine", ja: "古代機械" },
  { key: "beast", en: "Beast", ja: "獣類" },
  { key: "beastmen", en: "Beastmen", ja: "獣人" },
  { key: "bird", en: "Bird", ja: "鳥類" },
  { key: "demon", en: "Demon", ja: "デーモン" },
  { key: "dragon", en: "Dragon", ja: "ドラゴン" },
  { key: "elemental", en: "Elemental", ja: "エレメンタル" },
  { key: "empty", en: "Empty", ja: "エンプティ" },
  { key: "humanoid", en: "Humanoid", ja: "人間型" },
  { key: "lizard", en: "Lizard", ja: "爬虫類" },
  { key: "luminian", en: "Luminian", ja: "ルミニアン" },
  { key: "luminion", en: "Luminion", ja: "ルミニオン" },
  { key: "plantoid", en: "Plantoid", ja: "植物類" },
  { key: "undead", en: "Undead", ja: "アンデッド" },
  { key: "vermin", en: "Vermin", ja: "虫類" },
  { key: "voragean", en: "Voragean", ja: "ヴォラジアン" },
  { key: "other", en: "Other", ja: "その他" },
];
const ECO_KEYS = new Set(ECOSYSTEMS.map((e) => e.key));
export const ecoName = (key, lang) => {
  const e = ECOSYSTEMS.find((x) => x.key === key) || ECOSYSTEMS[ECOSYSTEMS.length - 1];
  return e[lang] || e.en;
};
export const ecoOf = (eco) => (ECO_KEYS.has(eco) ? eco : "other");

// Pictures: a few families have their own, the rest show their ecosystem's (img/icons.svg).
const FAMILY_ICONS = new Set(["behemoth", "adamantoise", "crab", "scorpion", "wyrm"]);
export function iconOf(family, eco) {
  if (FAMILY_ICONS.has(family)) return `f-${family}`;
  return `e-${ecoOf(eco)}`;
}

// Key places on the world map (the layers that switch them on and off), in the order the switches list them.
// ("aby": the pop NMs of the Abyssea areas, with their own switch)
export const KEY_KINDS = ["hnm", "pop", "aby", "void", "home", "guide", "crag", "maw", "waypoint"];
// the kinds drawn as picture cards with a name
export const BIG_KINDS = new Set(["hnm", "pop", "aby", "void"]);

// game/mobs.json -> rows with their area and family: [{ zone, i, name, lo, hi, sp, fam, eco, flags, n, respawn }].
export function expandMobs(raw) {
  const rows = [];
  if (!raw?.zones) return rows;
  for (const [zone, z] of Object.entries(raw.zones)) {
    (z.m || []).forEach((r, i) => {
      const [fam, eco] = raw.sp?.[r[3]] || ["", "other"];
      rows.push({ zone: Number(zone), i, name: r[0], lo: r[1], hi: r[2], sp: r[3], fam, eco: ecoOf(eco), flags: r[4], n: r[5], respawn: r[6] });
    });
  }
  return rows;
}

const has = (flags, f) => (flags & FLAG[f]) !== 0;
export const isAggro = (r) => has(r.flags, "aggro");
export const isNm = (r) => has(r.flags, "nm");
export const detectsOf = (flags) => DETECTS.filter((d) => has(flags, d));

const fold = (s) => String(s || "").toLowerCase().normalize("NFKD").replace(/[̀-ͯ]/g, "").replace(/[_\s'-]+/g, " ").trim();

// The library: rows that pass the filters, merged by monster name. Each entry has every area it lives in.
// filter: { query, lo, hi, eco, aggro, nm ("only" | "hide" | anything else = both), zones: Set of shown areas }.
export function library(rows, filter = {}) {
  const q = fold(filter.query);
  const out = new Map();
  for (const r of rows) {
    if (filter.zones && !filter.zones.has(r.zone)) continue;
    if (filter.eco && r.eco !== filter.eco) continue;
    if (filter.aggro && !isAggro(r)) continue;
    if (filter.nm === "only" && !isNm(r)) continue;
    if (filter.nm === "hide" && isNm(r)) continue;
    if (filter.lo && r.hi < filter.lo) continue;
    if (filter.hi && r.lo > filter.hi) continue;
    if (q && !fold(r.name).includes(q) && !fold(r.fam).includes(q) && !fold(r.sp).includes(q)) continue;
    let e = out.get(r.name);
    if (!e) {
      e = { name: r.name, eco: r.eco, fam: r.fam, sp: r.sp, lo: r.lo, hi: r.hi, n: 0, flags: 0, areas: new Map() };
      out.set(r.name, e);
    }
    e.lo = Math.min(e.lo, r.lo);
    e.hi = Math.max(e.hi, r.hi);
    e.n += r.n;
    e.flags |= r.flags;
    let a = e.areas.get(r.zone);
    if (!a) {
      a = { zone: r.zone, lo: r.lo, hi: r.hi, n: 0, rows: [] };
      e.areas.set(r.zone, a);
    }
    a.lo = Math.min(a.lo, r.lo);
    a.hi = Math.max(a.hi, r.hi);
    a.n += r.n;
    a.rows.push(r.i);
  }
  const list = [...out.values()].map((e) => ({ ...e, areas: [...e.areas.values()].sort((a, b) => a.lo - b.lo || b.n - a.n) }));
  // a name that starts with the query first, then by level, then by name
  const starts = (e) => (q && fold(e.name).startsWith(q) ? 0 : 1);
  return list.sort((a, b) => starts(a) - starts(b) || a.lo - b.lo || a.name.localeCompare(b.name));
}

// (monitor 2.48.0, user: "add a group by its sub type") library entries grouped by family: [{ fam, lo, list }], the
// families in order of their lowest level (then name), each family's entries in the order given (by level).
export function groupByFamily(list) {
  const out = new Map();
  for (const e of list) {
    const k = e.fam || "other";
    if (!out.has(k)) out.set(k, { fam: k, lo: e.lo, list: [] });
    const g = out.get(k);
    g.lo = Math.min(g.lo, e.lo);
    g.list.push(e);
  }
  return [...out.values()].sort((a, b) => a.lo - b.lo || a.fam.localeCompare(b.fam));
}

// A family's name for a heading: "flock_bat" -> "Flock Bat" (the server spells Cactuar "cactaur").
const FAMILY_NAMES = { cactaur: "Cactuar", opo_opo: "Opo-opo", mamool_ja: "Mamool Ja" };
export const familyName = (fam) => FAMILY_NAMES[fam] || String(fam || "other").split("_").map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join(" ");

// One area's monsters merged by name: [{ name, eco, fam, lo, hi, n, flags, rows: [index], respawn, levels: [[lo, hi]] }].
export function areaMonsters(rows) {
  const out = new Map();
  for (const r of rows) {
    let e = out.get(r.name);
    if (!e) {
      e = { name: r.name, eco: r.eco, fam: r.fam, sp: r.sp, lo: r.lo, hi: r.hi, n: 0, flags: 0, rows: [], respawn: r.respawn, levels: [] };
      out.set(r.name, e);
    }
    e.lo = Math.min(e.lo, r.lo);
    e.hi = Math.max(e.hi, r.hi);
    e.n += r.n;
    e.flags |= r.flags;
    e.rows.push(r.i);
    if (!e.levels.some(([a, b]) => a === r.lo && b === r.hi)) e.levels.push([r.lo, r.hi]);
    if (r.respawn) e.respawn = e.respawn ? Math.min(e.respawn, r.respawn) : r.respawn;
  }
  for (const e of out.values()) e.levels.sort((a, b) => a[0] - b[0]);
  return [...out.values()].sort((a, b) => isNm(a) - isNm(b) || a.lo - b.lo || a.name.localeCompare(b.name));
}

// Level ranges as text: [[1, 1], [2, 3], [5, 6]] -> "1-3, 5-6" (touching ranges join).
export function levelText(levels) {
  const out = [];
  for (const [a, b] of [...levels].sort((x, y) => x[0] - y[0])) {
    const last = out[out.length - 1];
    if (last && a <= last[1] + 1) last[1] = Math.max(last[1], b);
    else out.push([a, b]);
  }
  return out.map(([a, b]) => (a === b ? `${a}` : `${a}-${b}`)).join(", ");
}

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

// ---- key places on the world map ----

// Is (x, y) inside the rings (even-odd rule)?
export function inRings(rings, x, y) {
  let inside = false;
  for (const ring of rings) {
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i], [xj, yj] = ring[j];
      if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
    }
  }
  return inside;
}

// Where a place in an area (game x, z) goes on the world map, for an area drawn as a shape: its spot within the area's
// extent (ext, from where its monsters and NPCs stand) put on the shape's box, north up; pulled towards the area's
// anchor until it is inside the outline. null when the area has no extent.
export function placeOnShape(ext, box, rings, anchor, x, z) {
  if (!ext || !box || x == null || z == null) return null;
  const [x0, z0, x1, z1] = ext;
  const clamp = (v) => Math.max(0.04, Math.min(0.96, v));
  const u = clamp(x1 > x0 ? (x - x0) / (x1 - x0) : 0.5);
  const v = clamp(z1 > z0 ? (z1 - z) / (z1 - z0) : 0.5);
  let px = box.x + u * box.w, py = box.y + v * box.h;
  if (rings?.length && anchor && !inRings(rings, px, py)) {
    for (let k = 1; k <= 10; k++) {
      const t = k / 10;
      const qx = px + (anchor[0] - px) * t, qy = py + (anchor[1] - py) * t;
      if (inRings(rings, qx, qy)) {
        px = qx;
        py = qy;
        break;
      }
      if (k === 10) {
        px = anchor[0];
        py = anchor[1];
      }
    }
  }
  return [Math.round(px), Math.round(py)];
}

// Where a place in an area (game x, z) is on the world map when the area's drawing has been fitted to the game's
// coordinates (zone.fit = [ax, bx, az, bz], tools/fit_maps.py): its exact spot. null without a fit or a position.
export function fitPoint(fit, x, z) {
  if (!Array.isArray(fit) || fit.length !== 4 || x == null || z == null) return null;
  const [ax, bx, az, bz] = fit;
  return [Math.round((ax * x + bx) * 10) / 10, Math.round((az * z + bz) * 10) / 10];
}

// Offsets in screen pixels for n marks around one point (an area shown as a marker): a ring from the top, clockwise.
export function ringOffsets(n, radius = 20) {
  if (n <= 0) return [];
  const r = radius + Math.max(0, n - 6) * 3;
  return Array.from({ length: n }, (_, i) => {
    const a = -Math.PI / 2 + (i * 2 * Math.PI) / n;
    return [Math.round(Math.cos(a) * r), Math.round(Math.sin(a) * r)];
  });
}

// The radius (screen px) of a ring of n picture cards of the given size, wide enough that neighbours stand clear
// of one another (gap: centre-to-centre distance in card sizes).
// A small ring (two or three) is set wider, so the names under the pictures fit side by side too.
export function ringRadius(n, size, gap = n <= 3 ? 2.3 : 1.7) {
  if (n <= 1) return Math.round(size * 0.75);
  return Math.max(Math.round(size * 0.9), Math.round((size * gap) / (2 * Math.sin(Math.PI / n))));
}

// A ring of cards round a marker can be turned so it stands clear of cards fixed on the map (an HNM at its exact
// spot next door): the turn (radians) with the least overlap, the smallest turn first.
// cards: [{ cx, cy, w, h }] (each card's centre with no offset), offsets: [[dx, dy]] as laid out, fixed: [{ x, y, w, h }].
export const RING_TURNS = [0, 45, -45, 90, -90, 135, -135, 180].map((d) => (d * Math.PI) / 180);
export const turned = ([x, y], a) => [x * Math.cos(a) - y * Math.sin(a), x * Math.sin(a) + y * Math.cos(a)];
export function ringTurn(cards, offsets, fixed, turns = RING_TURNS) {
  let best = turns[0], least = Infinity;
  for (const a of turns) {
    let cost = 0;
    cards.forEach((c, i) => {
      const [ox, oy] = turned(offsets[i], a);
      const x = c.cx + ox - c.w / 2, y = c.cy + oy - c.h / 2;
      for (const f of fixed) {
        const w = Math.min(x + c.w, f.x + f.w) - Math.max(x, f.x), h = Math.min(y + c.h, f.y + f.h) - Math.max(y, f.y);
        if (w > 0 && h > 0) cost += w * h;
      }
    });
    if (cost < least - 1) {
      least = cost;
      best = a;
    }
    if (least === 0) break;
  }
  return best;
}

// The stronger versions of the three Land Kings (they take the King's place now and then).
export const STRONGER_KINGS = new Set(["Nidhogg", "King Behemoth", "Aspidochelone"]);

// The strongest big NM of each group that has two or more (most HP, then the higher level): Map group -> place.
// groupOf(place) names its group: its region (the strongest of the sky is Kirin, wherever in Tu'Lia it stands), or
// its area.
export function strongestByGroup(places, groupOf = (p) => p.zone) {
  const groups = new Map();
  for (const p of places) {
    if ((p.kind !== "hnm" && p.kind !== "pop" && p.kind !== "aby") || p.lesser) continue; // a lesser NM never takes the star
    const key = groupOf(p);
    (groups.get(key) || groups.set(key, []).get(key)).push(p);
  }
  const top = new Map();
  for (const [key, list] of groups) {
    if (list.length < 2) continue;
    // (the server gives a Land King and its stronger version the same figures at times: the stronger version wins)
    const score = (p) => [p.hp || 0, p.lv?.[1] || 0, STRONGER_KINGS.has(p.name) ? 1 : 0];
    top.set(key, list.reduce((a, b) => {
      const sa = score(a), sb = score(b);
      for (let i = 0; i < sa.length; i++) if (sa[i] !== sb[i]) return sb[i] > sa[i] ? b : a;
      return a;
    }));
  }
  return top;
}

// (monitor 2.64.0, user 2026-12-13: "show the stronger one NM here") The slots of a ring round an area's marker:
// list holds one area's ring places in their data order; returns the slot of each (same order). The big NMs share the
// slots they had among themselves, the stronger first (not a lesser one, then most HP, then the higher level), so in
// Qulun Dome Za'Dha Adamantking takes the top slot and Diamond Quadav, the placeholder it replaces, the next one.
// Everything else (teleports, home points) keeps its slot.
export function ringSlots(list, isBig) {
  const slots = list.map((_, i) => i);
  const big = list.map((p, i) => i).filter((i) => isBig(list[i]));
  const strength = (p) => [p.lesser ? 0 : 1, p.hp || 0, p.lv?.[1] || 0, STRONGER_KINGS.has(p.name) ? 1 : 0];
  const order = big.slice().sort((a, b) => {
    const sa = strength(list[a]), sb = strength(list[b]);
    for (let k = 0; k < sa.length; k++) if (sa[k] !== sb[k]) return sb[k] - sa[k];
    return a - b;
  });
  order.forEach((i, k) => { slots[i] = big[k]; });
  return slots;
}

// An item key as words: "seal_of_suzaku" -> "Seal of Suzaku".
export const itemWords = (key) => String(key || "").replace(/_/g, " ").replace(/\b[a-z]/g, (c) => c.toUpperCase()).replace(/\b(Of|The|And)\b/g, (w) => w.toLowerCase());

// Where to read more about a monster: [{ site, url }] (BG Wiki, FFXIclopedia), by its name.
// page: the NM's BG Wiki page title when it is not the server's name (pics.json "pages"). A page that is the same name
// written another way ("No'Mho Crimsonarmor" for "NoMho Crimsonarmor") is used on FFXIclopedia too.
export function studyLinks(name, page) {
  const slug = (s) => encodeURIComponent(String(s).trim().replace(/ /g, "_")).replace(/%27/g, "'");
  const bare = (s) => String(s).toLowerCase().replace(/[^a-z0-9]/g, "");
  const other = page && bare(page) === bare(name) ? page : name;
  return [
    { site: "BG Wiki", url: `https://www.bg-wiki.com/ffxi/${slug(page || name)}` },
    { site: "FFXIclopedia", url: `https://ffxiclopedia.fandom.com/wiki/${slug(other)}` },
  ];
}

// game/mobs.json keys -> [{ kind, zone, name, x, z, grid, sp?, lv?, hp?, window?, lesser? }] (lesser: a long-window NM
// that is not a big one; it gets a smaller mark). isAbyssea(zone): a pop NM there is kind "aby" (its own switch).
export function keyPlaces(raw, isAbyssea = () => false) {
  return (raw?.keys || []).map((k) => (k[0] === "tp"
    ? { kind: k[2], zone: k[1], name: k[3], x: k[4], z: k[5], grid: k[6] || "" }
    : { kind: k[0] === "pop" && isAbyssea(k[1]) ? "aby" : k[0], zone: k[1], sp: k[2], name: k[3], x: k[4], z: k[5], grid: k[6] || "", lv: k[7], hp: k[8], window: k[9], ...(k[10] ? { lesser: true } : {}),
      ...(k[11] ? { tier: k[11][0], ki: k[11][1], spots: k[11][2] } : {}), ...(k[12] ? { exp: k[12] } : {}) }));
}

// The expansion a key place counts under: an NM's own (the World monitor's rule, from tools/extract_mobs.py: the
// content its monster is tagged with, or the newest expansion out when a version update added it, so Vrtra in an
// Original area is Promathia's), else its area's (teleports, and data built before 1.18.0).
export const placeExp = (p, zone) => p.exp || zone?.exp;

// The Voidwalker NMs: called with an abyssite at one of an area's hidden spots (tools/voidwalker.py). Tier 1 with the
// clear abyssite (bought), 2 with the colourful, 3 (the area's own boss) with the path's colour, 4 (Yilbegan, in
// every Voidwalker area) with the black; each kill turns the abyssite into the next 1 time in 10.
// The world map shows each area's boss (tier 3); its card lists the area's whole ladder.
export const VOID_MAP_TIER = 3;
export const VOID_KI = ["clear", "colorful", "blue", "orange", "brown", "yellow", "grey", "purple", "black"];
// the area's Voidwalker NMs, by tier then name
export function voidLadder(places, zone) {
  return places.filter((p) => p.kind === "void" && p.zone === zone)
    .sort((a, b) => (a.tier || 0) - (b.tier || 0) || a.name.localeCompare(b.name));
}
// the abyssite that turns into this one, and the tier of the kill that turns it (null for the clear one, bought)
export function voidSource(ladder, tier) {
  if (tier <= 1) return null;
  const prev = ladder.find((p) => p.tier === tier - 1);
  return prev ? { ki: prev.ki, tier: tier - 1 } : null;
}
