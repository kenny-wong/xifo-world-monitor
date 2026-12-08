// The expansions and the area catalogue: filtering, search and geometry, free of the DOM.

export const EXPANSIONS = [
  { key: "original", name: "Original release", short: "Original", year: "2002", color: "#2563eb" },
  { key: "zilart", name: "Rise of the Zilart", short: "Zilart", year: "2003", color: "#d97706" },
  { key: "cop", name: "Chains of Promathia", short: "Promathia", year: "2004", color: "#7c3aed" },
  { key: "toau", name: "Treasures of Aht Urhgan", short: "Aht Urhgan", year: "2006", color: "#dc2626" },
  { key: "wotg", name: "Wings of the Goddess", short: "Goddess", year: "2007", color: "#db2777" },
  { key: "abyssea", name: "Abyssea add-ons", short: "Abyssea", year: "2010", color: "#0d9488" },
  { key: "soa", name: "Seekers of Adoulin", short: "Adoulin", year: "2013", color: "#16a34a" },
  { key: "rov", name: "Rhapsodies of Vana'diel era", short: "Rhapsodies", year: "2015", color: "#0891b2" },
  { key: "tvr", name: "The Voracious Resurgence era", short: "Voracious", year: "2020", color: "#475569" },
];

export const EXP_KEYS = EXPANSIONS.map((e) => e.key);
// the timeline step the map opens on: the world as of Treasures of Aht Urhgan (the user's choice, 2026-12-08)
export const START_STEP = EXP_KEYS.indexOf("toau");
export const EXP_BY_KEY = Object.fromEntries(EXPANSIONS.map((e) => [e.key, e]));

export const KINDS = {
  field: "Field",
  city: "City",
  dungeon: "Dungeon",
  battlefield: "Battlefield",
  instance: "Instanced area",
  transport: "Ship or airship",
  other: "Other",
};

// Expansions up to and including the one at index i (the world as it was then).
export function upTo(i) {
  return new Set(EXP_KEYS.slice(0, Math.max(0, Math.min(EXP_KEYS.length - 1, i)) + 1));
}

// Index of the timeline step that matches a set exactly, or -1.
export function timelineIndex(set) {
  for (let i = 0; i < EXP_KEYS.length; i++) {
    const want = upTo(i);
    if (want.size === set.size && [...want].every((k) => set.has(k))) return i;
  }
  return -1;
}

// Lower case, no accents or apostrophes, single spaces: "Pso'Xja" -> "psoxja". Japanese is kept: full-width
// forms made plain (NFKC), the long-vowel mark and middle dot dropped ("ソ・ジヤ" -> "ソジヤ").
export function fold(s) {
  return String(s || "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "") // Latin accents
    .normalize("NFKC") // put Japanese voiced marks back on their kana
    .toLowerCase()
    .replace(/['\u2019`\-_.\u30fc\u30fb\uff65]/g, "")
    .replace(/[^\p{L}\p{M}\p{N}[\] ]+/gu, " ") // letters of any script: Japanese names are searched too
    .replace(/\s+/g, " ")
    .trim();
}

// Score how well an area matches a query: 0 = no match, higher = better.
export function matchScore(zone, q) {
  const fq = fold(q);
  if (!fq) return 1;
  const name = fold(zone.name);
  if (name === fq) return 100;
  if (name.startsWith(fq)) return 80;
  if (name.split(" ").some((w) => w.startsWith(fq))) return 60;
  if (name.includes(fq)) return 40;
  const extra = fold(`${zone.region || ""} ${(zone.aka || []).join(" ")}`);
  if (extra.includes(fq)) return 20;
  return 0;
}

// Areas that pass the expansion filter and the search, best matches first.
export function filterZones(zones, { exps, query = "" } = {}) {
  const out = [];
  for (const z of zones) {
    if (exps && !exps.has(z.exp)) continue;
    const sc = matchScore(z, query);
    if (sc > 0) out.push([sc, z]);
  }
  out.sort((a, b) => b[0] - a[0] || a[1].name.localeCompare(b[1].name));
  return out.map((p) => p[1]);
}

export function countByExpansion(zones) {
  const c = Object.fromEntries(EXP_KEYS.map((k) => [k, 0]));
  for (const z of zones) if (z.exp in c) c[z.exp]++;
  return c;
}

export function groupByExpansion(zones) {
  const g = new Map(EXP_KEYS.map((k) => [k, []]));
  for (const z of zones) if (g.has(z.exp)) g.get(z.exp).push(z);
  return g;
}

// Bounding box of polygon rings [[x, y], ...].
export function bbox(rings) {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const ring of rings) {
    for (const [x, y] of ring) {
      if (x < x0) x0 = x;
      if (y < y0) y0 = y;
      if (x > x1) x1 = x;
      if (y > y1) y1 = y;
    }
  }
  return { x: x0, y: y0, w: x1 - x0, h: y1 - y0 };
}

// Area-weighted centroid of the largest ring.
export function centroid(rings) {
  let best = null, bestA = -1;
  for (const ring of rings) {
    let a = 0, cx = 0, cy = 0;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [x0, y0] = ring[j], [x1, y1] = ring[i];
      const cr = x0 * y1 - x1 * y0;
      a += cr;
      cx += (x0 + x1) * cr;
      cy += (y0 + y1) * cr;
    }
    if (Math.abs(a) > bestA && a !== 0) {
      bestA = Math.abs(a);
      best = { x: cx / (3 * a), y: cy / (3 * a) };
    }
  }
  return best;
}

// SVG path data for rings.
export function ringsToPath(rings) {
  return rings.map((r) => "M" + r.map(([x, y]) => `${x} ${y}`).join("L") + "Z").join("");
}

// Point-in-polygon test (even-odd over all rings).
export function containsPoint(rings, px, py) {
  let inside = false;
  for (const ring of rings) {
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i], [xj, yj] = ring[j];
      if ((yi > py) !== (yj > py) && px < ((xj - xi) * (py - yi)) / (yj - yi) + xi) inside = !inside;
    }
  }
  return inside;
}
