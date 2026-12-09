// Grouping areas other than by expansion: by land (continent), by region, by type. Free of the DOM.
import { EXP_BY_KEY, EXP_KEYS, KINDS } from "./catalog.js";
import { HUNT_COLORS } from "./mobs.js";

// "hunt" colours by how good an area is to hunt in (the monster library sets zone.hunt to "hb0" ... "hb4")
export const GROUP_MODES = ["exp", "land", "region", "kind", "hunt"];
export const HUNT_KEYS = ["hb4", "hb3", "hb2", "hb1", "hb0"];

// Lands: BG Wiki's continents (Quon, Mindartia, Elshimo), with Jeuno and the islands it reaches, Tavnazia,
// the lands of Aht Urhgan and Adoulin, and everything reached by other means (instances, other worlds, ships).
export const LANDS = [
  { key: "quon", color: "#2563eb", en: "Quon (San d'Oria, Bastok)", ja: "クォン大陸（サンドリア・バストゥーク）" },
  { key: "mindartia", color: "#16a34a", en: "Mindartia (Windurst)", ja: "ミンダルシア大陸（ウィンダス）" },
  { key: "jeuno", color: "#d97706", en: "Jeuno, Qufim and Tu'Lia", ja: "ジュノ・クフィム・トゥー・リア" },
  { key: "elshimo", color: "#65a30d", en: "Elshimo", ja: "エルシモ島" },
  { key: "tavnazia", color: "#7c3aed", en: "Tavnazia", ja: "タブナジア" },
  { key: "aradjiah", color: "#dc2626", en: "Aht Urhgan", ja: "アトルガン" },
  { key: "ulbuka", color: "#0d9488", en: "Ulbuka (Adoulin)", ja: "ウルブカ（アドゥリン）" },
  { key: "elsewhere", color: "#64748b", en: "Other worlds, ships and routes", ja: "異界・船・その他" },
];
export const LAND_BY_KEY = Object.fromEntries(LANDS.map((l) => [l.key, l]));

// Region (as in the area list) -> land. Past regions ("The Ronfaure Front") go with their present-day land.
export const REGION_LAND = {
  "San d'Oria": "quon", Bastok: "quon", Ronfaure: "quon", Zulkheim: "quon", Norvallen: "quon", Gustaberg: "quon",
  Derfland: "quon", Fauregandi: "quon", Valdeaunia: "quon", Movalpolos: "quon", Vollbow: "quon", Kuzotz: "quon",
  "The Ronfaure Front": "quon", "The Norvallen Front": "quon", "The Derfland Front": "quon", "The Gustaberg Front": "quon",
  "The Fauregandi Front": "quon", "The Valdeaunia Front": "quon",
  Windurst: "mindartia", Sarutabaruta: "mindartia", Kolshushu: "mindartia", Aragoneu: "mindartia", "Li'Telor": "mindartia",
  "The Sarutabaruta Front": "mindartia", "The Aragoneu Front": "mindartia",
  Jeuno: "jeuno", Qufim: "jeuno", "Tu'Lia": "jeuno",
  "Elshimo Lowlands": "elshimo", "Elshimo Uplands": "elshimo",
  "Tavnazian Archipelago": "tavnazia",
  "West Aht Urhgan": "aradjiah", "Mamool Ja Savagelands": "aradjiah", "Arrapago Islands": "aradjiah",
  "Halvung Territory": "aradjiah", "Ruins of Alzadaal": "aradjiah",
  "East Ulbuka Territory": "ulbuka", "The Adoulin Islands": "ulbuka",
};

export const landOf = (zone) => REGION_LAND[zone.region] || "elsewhere";

export const KIND_COLORS = {
  field: "#16a34a", city: "#f59e0b", dungeon: "#7c3aed", battlefield: "#dc2626",
  instance: "#0891b2", transport: "#2563eb", other: "#64748b",
};
export const KIND_KEYS = Object.keys(KINDS);

// (monitor 2.57.0, user: "inside group sort by type: City, Field, Dungeon ... other") the order of areas inside a
// group of the list: by type in this order, then by name
export const LIST_KIND_ORDER = ["city", "field", "dungeon", "battlefield", "instance", "transport", "other"];
export function byKindThenName(nameOf, lang) {
  const rank = (z) => {
    const i = LIST_KIND_ORDER.indexOf(z.kind);
    return i < 0 ? LIST_KIND_ORDER.length : i;
  };
  return (a, b) => rank(a) - rank(b) || nameOf(a).localeCompare(nameOf(b), lang);
}

// The group an area falls in for a mode ("none" when it has no region).
export function groupKey(zone, mode) {
  if (mode === "land") return landOf(zone);
  if (mode === "region") return zone.region || "none";
  if (mode === "kind") return zone.kind;
  if (mode === "hunt") return zone.hunt || "hb0";
  return zone.exp;
}

// Regions in a steady order: by land, then by name. Used for both the list and the colours.
export function regionOrder(zones) {
  const land = Object.fromEntries(LANDS.map((l, i) => [l.key, i]));
  const regions = [...new Set(zones.map((z) => z.region || "none"))];
  const landOfRegion = (r) => land[REGION_LAND[r] || "elsewhere"];
  return regions.sort((a, b) => (a === "none") - (b === "none") || landOfRegion(a) - landOfRegion(b) || a.localeCompare(b));
}

// One colour per region: hues stepped by the golden angle, so neighbours in the order differ clearly.
export function regionColors(regions) {
  const out = {};
  regions.forEach((r, i) => {
    out[r] = r === "none" ? "#64748b" : hsl((i * 137.508) % 360, 62, i % 2 ? 42 : 52);
  });
  return out;
}

function hsl(h, s, l) {
  // to hex, so the value works in canvas and CSS alike
  s /= 100;
  l /= 100;
  const k = (n) => (n + h / 30) % 12;
  const a = s * Math.min(l, 1 - l);
  const f = (n) => Math.round(255 * (l - a * Math.max(-1, Math.min(k(n) - 3, 9 - k(n), 1))));
  return `#${[f(0), f(8), f(4)].map((v) => v.toString(16).padStart(2, "0")).join("")}`;
}

// Group keys for a mode, in display order.
export function groupOrder(mode, zones) {
  if (mode === "land") return LANDS.map((l) => l.key);
  if (mode === "region") return regionOrder(zones);
  if (mode === "kind") return KIND_KEYS;
  if (mode === "hunt") return HUNT_KEYS;
  return EXP_KEYS;
}

// Colour of a group (expansion colours come from the catalogue).
export function groupColor(mode, key, regionPalette = {}) {
  if (mode === "land") return LAND_BY_KEY[key]?.color;
  if (mode === "region") return regionPalette[key] || "#64748b";
  if (mode === "kind") return KIND_COLORS[key];
  if (mode === "hunt") return HUNT_COLORS[Number(String(key).slice(2)) || 0];
  return EXP_BY_KEY[key]?.color;
}

// Areas split into groups for a mode: Map key -> [zones], keys in display order, empty groups left out.
export function groupZones(zones, mode, order = groupOrder(mode, zones)) {
  const g = new Map(order.map((k) => [k, []]));
  for (const z of zones) {
    const k = groupKey(z, mode);
    if (!g.has(k)) g.set(k, []);
    g.get(k).push(z);
  }
  for (const [k, v] of g) if (!v.length) g.delete(k);
  return g;
}

// Where to write a region's name on the map: the middle of its drawn areas (fields with shapes).
// Past regions ("The Derfland Front") get none: their few drawn areas sit inside the present-day region.
export function regionAnchors(zones) {
  const acc = new Map();
  for (const z of zones) {
    if (!z.shape || !z.at || !z.region || /^The .+ Front$/.test(z.region)) continue;
    const a = acc.get(z.region) || { x: 0, y: 0, n: 0 };
    a.x += z.at[0];
    a.y += z.at[1];
    a.n++;
    acc.set(z.region, a);
  }
  return new Map([...acc].map(([r, a]) => [r, [Math.round(a.x / a.n), Math.round(a.y / a.n)]]));
}
