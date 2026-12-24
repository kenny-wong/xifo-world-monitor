// The people on an area's map: shops with their goods, guilds, services and townspeople, free of the DOM.
// The data is game/people/<zone>.json (tools/extract_people.py): p = [{ n, k, r, c, x, at: [[map, px, py, grid]], s, h,
// g, w, v }], items = { id: [en, ja] }.

// the kinds, in the list's order; each is a kind of mark too (points.js POINT_KINDS)
export const PEOPLE_KINDS = ["shop", "guild", "serv", "folk"];

// what one of them does, by its role
const ROLES = {
  shop: "Shop", hours: "Shop with opening hours", region: "Regional goods", outpost: "Outpost shop", curio: "Curio vendor",
  troupe: "Travelling troupe's shop",
  gshop: "Guild shop", master: "Guild master", points: "Guild points", support: "Synthesis support", crystals: "Crystal storage",
  ah: "Auction house", post: "Delivery box", moogle: "Moogle: change jobs, Mog Safe", guard: "Conquest guard: Signet", warp: "Warps to outposts",
  sigil: "Sigil", chocobo: "Chocobo rental", maps: "Sells maps", store: "Stores your gear", titles: "Changes your title",
  assault: "Assault orders", gobbie: "Mystery box", boat: "Timetable and tickets", raising: "Chocobo raising",
  sparks: "Records of Eminence rewards", linkshell: "Linkshells",
};
// the craft skills (ids 48-56), nations and weekdays: game terms, in the names' language
const CRAFTS = {
  48: ["Fishing", "釣り"], 49: ["Woodworking", "木工"], 50: ["Smithing", "鍛冶"], 51: ["Goldsmithing", "彫金"], 52: ["Clothcraft", "裁縫"],
  53: ["Leathercraft", "革細工"], 54: ["Bonecraft", "骨細工"], 55: ["Alchemy", "錬金術"], 56: ["Cooking", "調理"],
};
const NATIONS = [["San d'Oria", "サンドリア"], ["Bastok", "バストゥーク"], ["Windurst", "ウィンダス"]];
const DAYS = [["Firesday", "火曜日"], ["Earthsday", "土曜日"], ["Watersday", "水曜日"], ["Windsday", "風曜日"], ["Iceday", "氷曜日"],
  ["Lightningday", "雷曜日"], ["Lightsday", "光曜日"], ["Darksday", "闇曜日"]];
const RANKS = ["Amateur", "Recruit", "Initiate", "Novice", "Apprentice", "Journeyman", "Craftsman", "Artisan", "Adept", "Veteran"];
// the regions the regional vendors sell from, by the game's region id: their names in the catalogue
const REGIONS = ["Ronfaure", "Zulkheim", "Norvallen", "Gustaberg", "Derfland", "Sarutabaruta", "Kolshushu", "Aragoneu", "Fauregandi",
  "Valdeaunia", "Qufim", "Li'Telor", "Kuzotz", "Vollbow", "Elshimo Lowlands", "Elshimo Uplands", "Tu'Lia", "Movalpolos",
  "Tavnazian Archipelago"];
const say = (pair, lang) => (pair ? pair[lang === "ja" ? 1 : 0] : "");

// Several guards share one row: they have no name of their own.
export const personName = (p) => p.n || "Conquest guards";

// What a person does, in a few words: "Alchemy: Guild shop", "Auction house"; "" for a townsperson.
export function roleText(p, lang) {
  const role = ROLES[p.r] || "";
  return p.c && CRAFTS[p.c] ? `${say(CRAFTS[p.c], lang)}: ${role}` : role;
}

// More to know about a person, as short lines. regionOf(name) gives a region's name in the names' language.
export function personNotes(p, lang, regionOf = (r) => r) {
  const out = [];
  if (p.g) out.push(`Goods from ${regionOf(REGIONS[p.g[0]] || "")}. Sells only while ${say(NATIONS[p.g[1]], lang)} holds it.`);
  if (p.h) out.push(`Open ${p.h[0]}:00-${p.h[1]}:00${DAYS[p.h[2]] ? `, closed on ${say(DAYS[p.h[2]], lang)}` : ""} (game time)`);
  if (p.r === "troupe") out.push("Only in the town of the nation in first place.");
  else if (p.v) out.push(p.r === "guard" ? "One nation's guards at a time: the one that holds the region." : "Only while a nation holds the region.");
  if (p.w) out.push(p.w.join(" / "));
  return out;
}

// When a shop has an item only at times: "1st place only" (a nation's shop), "Apprentice" (a guild's craft rank), "not always".
export function rankText(p, rank) {
  if (!rank) return "";
  if (p.k === "guild") return RANKS[rank] || "";
  return rank === 1 ? "1st place only" : rank === 2 ? "1st or 2nd place" : "not always";
}

// The goods as rows for the page: [{ name, price: "1,635", when }].
export function goods(p, items, lang) {
  return (p.s || []).map(([id, price, rank]) => ({
    name: (lang === "ja" && items?.[id]?.[1]) || items?.[id]?.[0] || `#${id}`,
    price: price ? price.toLocaleString("en-GB") : "varies",
    when: rankText(p, rank),
  }));
}

// Whether someone is there with the expansions switched on (exps: a Set, or null for all).
export const personShown = (p, exps) => !p.x || !exps || exps.has(p.x);

// Ties the people to the quest / mission NPCs of the same area (by name): p.npc = that NPC's number. A person who is
// both gets one mark, and a townsperson is listed with the quest NPCs only.
export function tieNpcs(people, npcs, plainName) {
  const at = new Map((npcs || []).map((n, i) => [plainName(n.n), i]));
  return (people || []).map((p) => {
    const i = p.n ? at.get(plainName(p.n)) : null;
    return i == null ? p : { ...p, npc: i };
  });
}
