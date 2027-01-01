// The Items page's logic (monitor 2.82.0, user: "picking an item and it'll highlight which enemies + areas have it",
// "the items could be more organized"): which shelf and section each item goes on (by what a player wants it for,
// the auction house's categories inside), the item list's filters and the "where it drops" rows. DOM-free.
// Data: game/drops.json (tools/extract_drops.py) {items: {key: [en, ja, details]}, drops: {key: [[zone, monster,
// rate in 1/1000]]}}, details as items.js reads them (c auction category, t type, w weapon skill, f flags, lv, j jobs,
// s slot, u uses). Shelf and section names are item kinds, so they follow the language choice.
import { dropChance, RARE, EX } from "./items.js";

// Shelves, by what a player wants the item for; each shelf's sections in the order shown.
export const SHELVES = [
  { key: "weapon", en: "Weapons", ja: "武器", subs: [
    ["h2h", "Hand-to-Hand", "格闘"], ["dagger", "Dagger", "短剣"], ["sword", "Sword", "片手剣"], ["gsword", "Great Sword", "両手剣"],
    ["axe", "Axe", "片手斧"], ["gaxe", "Great Axe", "両手斧"], ["scythe", "Scythe", "両手鎌"], ["polearm", "Polearm", "両手槍"],
    ["katana", "Katana", "片手刀"], ["gkatana", "Great Katana", "両手刀"], ["club", "Club", "片手棍"], ["staff", "Staff", "両手棍"],
    ["ranged", "Bow & gun", "弓術・射撃"], ["throw", "Throwing & ammo", "投てき・矢弾"], ["instrument", "Instrument", "楽器"],
    ["shield", "Shield", "盾"], ["grip", "Grip", "グリップ"]] },
  { key: "armour", en: "Armour", ja: "防具", subs: [
    ["head", "Head", "頭"], ["body", "Body", "胴"], ["hands", "Hands", "両手"], ["legs", "Legs", "両脚"], ["feet", "Feet", "両足"]] },
  { key: "acc", en: "Accessories", ja: "アクセサリー", subs: [
    ["neck", "Neck", "首"], ["waist", "Waist", "腰"], ["ear", "Earring", "耳"], ["ring", "Ring", "指"], ["back", "Back", "背"]] },
  { key: "craft", en: "Crafting materials", ja: "合成素材", subs: [
    ["smith", "Smithing", "鍛冶"], ["gold", "Goldsmithing", "彫金"], ["cloth", "Clothcraft", "裁縫"], ["leather", "Leathercraft", "革細工"],
    ["bone", "Bonecraft", "骨細工"], ["wood", "Woodworking", "木工"], ["alchemy", "Alchemy", "錬金術"], ["cook", "Cooking", "調理"],
    ["fish", "Fish", "魚介類"], ["crystal", "Crystals & clusters", "クリスタル・塊"], ["seed", "Seeds & cuttings", "種・挿し木"]] },
  { key: "food", en: "Food & medicine", ja: "食事・薬品", subs: [["meal", "Meals & drinks", "料理・飲み物"], ["medicine", "Medicine", "薬品"]] },
  { key: "magic", en: "Scrolls & tools", ja: "魔法・忍具", subs: [
    ["white", "White magic", "白魔法"], ["black", "Black magic", "黒魔法"], ["summon", "Summoning", "召喚魔法"], ["ninjutsu", "Ninjutsu", "忍術"],
    ["song", "Songs", "歌"], ["geo", "Geomancy", "風水魔法"], ["ninjatool", "Ninja tools", "忍具"], ["dice", "Dice", "ダイス"]] },
  { key: "pop", en: "Pops, keys & quests", ja: "トリガー・カギ・クエスト", subs: [
    ["pop", "Pops an NM", "NMのトリガー"], ["key", "Chest & coffer keys", "箱・宝のカギ"], ["quest", "Quest & trade items", "クエスト・トレード"]] },
  { key: "token", en: "Seals & tokens", ja: "型紙・免罪符・証", subs: [
    ["aseal", "Armour seals", "型紙"], ["abj", "Abjurations", "免罪符"], ["proof", "Attestations & testimonies", "証"],
    ["af1", "Artifact -1", "AF -1"], ["cell", "Cells", "真輝管"], ["coin", "Coins & currencies", "通貨"]] },
  { key: "other", en: "Furnishings & other", ja: "調度品・その他", subs: [
    ["furn", "Furnishings", "調度品"], ["card", "Cards", "カード"], ["beast", "Beast-made", "獣人製品"], ["pet", "Pet items", "ペット用品"],
    ["fishgear", "Fishing gear", "釣り具"], ["auto", "Automaton", "からくり"], ["cursed", "Cursed items", "呪物"], ["misc", "Other", "その他"]] },
];
export const SHELF = new Map(SHELVES.map((s) => [s.key, s]));

// auction house category -> [shelf, section] (item_basic.sql aH)
const BY_AH = {
  1: ["weapon", "h2h"], 2: ["weapon", "dagger"], 3: ["weapon", "sword"], 4: ["weapon", "gsword"], 5: ["weapon", "axe"],
  6: ["weapon", "gaxe"], 7: ["weapon", "scythe"], 8: ["weapon", "polearm"], 9: ["weapon", "katana"], 10: ["weapon", "gkatana"],
  11: ["weapon", "club"], 12: ["weapon", "staff"], 13: ["weapon", "ranged"], 14: ["weapon", "instrument"], 15: ["weapon", "throw"],
  16: ["weapon", "shield"], 62: ["weapon", "grip"],
  17: ["armour", "head"], 18: ["armour", "body"], 19: ["armour", "hands"], 20: ["armour", "legs"], 21: ["armour", "feet"],
  22: ["acc", "neck"], 23: ["acc", "waist"], 24: ["acc", "ear"], 25: ["acc", "ring"], 26: ["acc", "back"],
  38: ["craft", "smith"], 39: ["craft", "gold"], 40: ["craft", "cloth"], 41: ["craft", "leather"], 42: ["craft", "bone"],
  43: ["craft", "wood"], 44: ["craft", "alchemy"], 63: ["craft", "alchemy"], 59: ["craft", "cook"], 51: ["craft", "fish"],
  52: ["food", "meal"], 53: ["food", "meal"], 54: ["food", "meal"], 55: ["food", "meal"], 56: ["food", "meal"], 57: ["food", "meal"],
  58: ["food", "meal"], 33: ["food", "medicine"],
  28: ["magic", "white"], 29: ["magic", "black"], 30: ["magic", "summon"], 31: ["magic", "ninjutsu"], 32: ["magic", "song"],
  45: ["magic", "geo"], 49: ["magic", "ninjatool"], 60: ["magic", "dice"],
  34: ["other", "furn"], 36: ["other", "card"], 50: ["other", "beast"], 48: ["other", "pet"], 47: ["other", "fishgear"],
  61: ["other", "auto"], 37: ["other", "cursed"],
};
// weapon skill -> section (gear that is not sold at the auction house has no category)
const BY_SKILL = { 1: "h2h", 2: "dagger", 3: "sword", 4: "gsword", 5: "axe", 6: "gaxe", 7: "scythe", 8: "polearm", 9: "katana",
  10: "gkatana", 11: "club", 12: "staff", 25: "ranged", 26: "ranged", 27: "throw", 41: "instrument", 42: "instrument" };
// slot bits -> [shelf, section]
const BY_SLOT = [[16, "armour", "head"], [32, "armour", "body"], [64, "armour", "hands"], [128, "armour", "legs"], [256, "armour", "feet"],
  [512, "acc", "neck"], [1024, "acc", "waist"], [6144, "acc", "ear"], [24576, "acc", "ring"], [32768, "acc", "back"],
  [2, "weapon", "shield"], [4, "weapon", "ranged"], [8, "weapon", "throw"]];
// items with no category, by their name (the server's item key)
const BY_NAME = [
  [/_seal_(head|body|hands|legs|feet)$/, "token", "aseal"], [/abjuration/, "token", "abj"], [/^attestation_|_testimony$/, "token", "proof"],
  [/_-1$/, "token", "af1"], [/_cell$/, "token", "cell"], [/beastcoin|bronzepiece|silverpiece|whiteshell|jadeshell|byne_bill|_coin$/, "token", "coin"],
  [/_key$/, "pop", "key"], [/_organ$|_tissue$/, "pop", "pop"], [/_chip$/, "pop", "quest"],
  [/_cluster$|_crystal$/, "craft", "crystal"], [/_seeds$|_cuttings$/, "craft", "seed"],
  // crafting materials the server has no auction house category for, by their name
  [/_lumber$|_log$|_bark$|_branch$/, "craft", "wood"], [/_ingot$|_ore$|_sheet$|_nugget$|_chain$/, "craft", "smith"],
  [/_meat$|_garlic$|_liver$|_egg$|ginseng|_flesh$|_fillet$/, "craft", "cook"], [/_hide$|skin$|_leather$|_pelt$/, "craft", "leather"],
  [/_cloth$|_thread$|_silk$|_wool$|spectral_/, "craft", "cloth"], [/_scale$|_fang$|_horn$|_skull$|_bone$|_shell$|_claw$|_jaw$|_pincer$|_talon$|_wing$/, "craft", "bone"],
];

// [shelf, section] of one item
export function shelfOf(key, info = {}) {
  // gear and sold items: the auction house's own category; gear that can't be sold: its weapon skill or slot
  if (info.c && BY_AH[info.c] && info.c !== 46) return BY_AH[info.c];
  if (info.s) {
    if (info.s & 1) return ["weapon", BY_SKILL[info.w] || "h2h"];
    const hit = BY_SLOT.find(([bit]) => info.s & bit);
    if (hit) return [hit[1], hit[2]];
  }
  for (const [rx, shelf, sub] of BY_NAME) if (rx.test(key)) return [shelf, sub];
  const uses = info.u || [];
  if (uses.some((u) => u[0] === "pop")) return ["pop", "pop"];
  if (uses.length) return ["pop", "quest"];
  return ["other", "misc"];
}

// Is it gear (weapons, armour, accessories)? Those get the job and level filters.
export const isGear = (shelf) => shelf === "weapon" || shelf === "armour" || shelf === "acc";
const JOB_KEYS = ["war", "mnk", "whm", "blm", "rdm", "thf", "pld", "drk", "bst", "brd", "rng", "sam", "nin", "drg", "smn", "blu", "cor", "pup", "dnc", "sch", "geo", "run"];
export const JOBS = JOB_KEYS.map((k) => k.toUpperCase());
export const jobBit = (job) => 1 << JOB_KEYS.indexOf(String(job).toLowerCase());

// Every item once: { key, en, ja, info, shelf, sub, rows } (rows = its drop rows), the expansions' areas left out
// unless `zonesOn` has them.
export function catalogue(data, zonesOn = null) {
  const out = [];
  for (const [key, it] of Object.entries(data.items || {})) {
    const [shelf, sub] = shelfOf(key, it[2] || {});
    const rows = (data.drops?.[key] || []).filter((r) => !zonesOn || zonesOn.has(r[0]));
    out.push({ key, en: it[0], ja: it[1] || "", info: it[2] || {}, shelf, sub, rows });
  }
  return out;
}

// How many items each shelf and section has (only items that drop somewhere shown).
export function shelfCounts(list) {
  const c = new Map();
  for (const it of list) {
    if (!it.rows.length) continue;
    c.set(it.shelf, (c.get(it.shelf) || 0) + 1);
    c.set(`${it.shelf}/${it.sub}`, (c.get(`${it.shelf}/${it.sub}`) || 0) + 1);
  }
  return c;
}

// The item list: search (English or Japanese), shelf / section, job, level range, Rare / Ex hidden; sorted.
export function filterItems(list, { query = "", shelf = null, sub = null, job = "", lo = null, hi = null, order = "mobs" } = {}) {
  const q = query.trim().toLowerCase();
  const bit = job ? jobBit(job) : 0;
  const out = list.filter((it) => {
    if (!it.rows.length) return false;
    if (q) return it.en.toLowerCase().includes(q) || it.ja.includes(query.trim()) || it.key.includes(q.replace(/ /g, "_"));
    if (shelf && it.shelf !== shelf) return false;
    if (sub && it.sub !== sub) return false;
    if (isGear(it.shelf)) {
      if (bit && it.info.j && !(it.info.j & bit)) return false;
      if (lo != null && (it.info.lv || 1) < lo) return false;
      if (hi != null && (it.info.lv || 1) > hi) return false;
    }
    return true;
  });
  const best = (it) => Math.max(...it.rows.map((r) => r[2]));
  const mobs = (it) => it.rows.length;
  const name = (a, b) => a.en.localeCompare(b.en);
  const by = {
    mobs: (a, b) => mobs(b) - mobs(a) || name(a, b),
    chance: (a, b) => best(b) - best(a) || mobs(b) - mobs(a) || name(a, b),
    level: (a, b) => (a.info.lv || 0) - (b.info.lv || 0) || name(a, b),
    name,
  };
  return out.sort(by[order] || by.mobs);
}

// Where one item drops, per area: [{ zone, best, rows: [{ name, rate, chance }] }], best place first (highest
// chance, then most monsters), each area's monsters best first; chance in % with Treasure Hunter th.
export function whereItDrops(rows, th = 0) {
  const by = new Map();
  for (const [zone, name, rate] of rows) {
    if (!by.has(zone)) by.set(zone, { zone, best: 0, rows: [] });
    const a = by.get(zone);
    const chance = dropChance(rate, th);
    a.rows.push({ name, rate, chance });
    a.best = Math.max(a.best, chance);
  }
  const out = [...by.values()];
  for (const a of out) a.rows.sort((p, q) => q.chance - p.chance || p.name.localeCompare(q.name));
  return out.sort((p, q) => q.best - p.best || q.rows.length - p.rows.length);
}

// One area's drops (for the area card): [{ shelf, items: [{ key, best }] }] in shelf order.
export function areaDrops(list, zone) {
  const by = new Map();
  for (const it of list) {
    const here = it.rows.filter((r) => r[0] === zone);
    if (!here.length) continue;
    if (!by.has(it.shelf)) by.set(it.shelf, []);
    by.get(it.shelf).push({ it, best: Math.max(...here.map((r) => r[2])), mobs: here.map((r) => r[1]) });
  }
  return SHELVES.filter((s) => by.has(s.key)).map((s) => ({ shelf: s, items: by.get(s.key).sort((a, b) => b.best - a.best || a.it.en.localeCompare(b.it.en)) }));
}

export const flagsOf = (info) => ({ rare: !!(info.f & RARE), ex: !!(info.f & EX) });
