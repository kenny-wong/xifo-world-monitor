// Drops with their item icons and the item's details on hover, as the World monitor's NM card shows them. DOM-free.
// Item rows come from points/<zone>.json "items": {key: [en, ja, details]} (tools/item_details.py), details =
// { id, c: auction house category, t: item type, w: weapon skill, f: flag bits (1 Rare, 2 Ex, 4 not on the auction
// house, 8 shops won't buy it), st: stack, g: shop price, lv, j: job bits, s: slot bits, de / dj: the client's
// description (English / Japanese), u: uses, ic: 1 when game/items/<id>.png exists }.

export const RARE = 1, EX = 2, NO_AH = 4;

// Treasure Hunter: a drop's chance (in 1/10000) becomes its bracket's chance at the TH level
// (scripts/combat/basic/treasure_hunter.lua on the server, as the World monitor reads it). Rows TH0 - TH4 used here.
const TH_TABLE = [
  [2400, 1500, 1000, 500, 100, 50, 10],
  [4800, 3000, 1200, 600, 150, 75, 20],
  [5600, 4000, 1500, 700, 200, 100, 30],
  [6000, 4250, 1650, 750, 225, 120, 35],
  [6400, 4500, 1800, 800, 250, 140, 40],
];
const TH_BRACKETS = [2400, 1500, 1000, 500, 100, 50, 0];

// The chance in % a kill drops an item (or a group) of zone data rate `rate` (per mille) with Treasure Hunter th.
// TH0 is the zone data's own rate.
export function dropChance(rate, th = 0) {
  const base = Math.max(0, Math.min(10000, Math.trunc(rate * 10)));
  if (base === 0 || base === 10000) return base ? 100 : 0;
  if (!th) return base / 100;
  const bracket = TH_BRACKETS.findIndex((lo) => base >= lo);
  return Math.min(100, TH_TABLE[Math.min(4, th)][bracket] / 100);
}

// 100 -> "100%", 24 -> "24%", 1.5 -> "1.5%", 0.24 -> "0.24%"
export function pct(r) {
  if (r >= 10) return `${Math.round(r)}%`;
  if (r >= 1) return `${Math.round(r * 10) / 10}%`;
  return `${Math.round(r * 100) / 100}%`;
}

// A key drop: gear or a Rare item (what players hunt the NM for), starred and listed first.
export const isKey = (info) => !!info && (info.t === 6 || info.t === 7 || !!(info.f & RARE));

// The same drop listed more than once (the server rolls each entry: Kirin's two "one of" groups mean a kill can give
// two of those items) as one entry with how many rolls: [{ d, n }], in the order first seen.
export function mergeDrops(drops) {
  const out = [];
  const seen = new Map();
  for (const d of drops || []) {
    const k = JSON.stringify(d);
    if (seen.has(k)) seen.get(k).n += 1;
    else { const e = { d, n: 1 }; seen.set(k, e); out.push(e); }
  }
  return out;
}

// The same item or the same "one of" set listed more than once at any rates (King Behemoth's Abjurations at 100% and
// 10%, Kirin's two identical groups) as one entry: [{ d, rates }], d = the entry at its highest rate, rates = every
// roll's rate, highest first; in the order first seen. The card shows one block per set (user, 2026-12-08).
export function mergeSets(drops) {
  const out = [];
  const seen = new Map();
  for (const d of drops || []) {
    const k = JSON.stringify([d[0] ?? null, d[0] == null ? d[2] || [] : null]);
    if (seen.has(k)) seen.get(k).rates.push(d[1]);
    else { const e = { d, rates: [d[1]] }; seen.set(k, e); out.push(e); }
  }
  for (const e of out) {
    e.rates.sort((a, b) => b - a);
    e.d = [e.d[0], e.rates[0], ...e.d.slice(2)];
  }
  return out;
}

// The chance in % of at least one success in n rolls of chance c %, or in rolls of the chances in list c.
export const atLeastOnce = (c, n) => {
  const list = Array.isArray(c) ? c : Array(Math.max(1, n || 1)).fill(c);
  return list.length > 1 ? (1 - list.reduce((p, x) => p * (1 - x / 100), 1)) * 100 : list[0];
};
// "100% + 10%" for rolls at different chances, else the one chance ("4.5%")
export const chancesText = (list) => (list.every((x) => x === list[0]) ? pct(list[0]) : list.map(pct).join(" + "));

// An NM's drops as rows for the card: [{ key, chance, chances, th: [TH1..TH4], sub?, info, rolls }], a group as one
// { group: true, chance, chances, th, key, rolls } row followed by its items (sub: true, their share of the group's
// chance). The same item or set listed again is one block (mergeSets): rolls = how many times the server rolls it,
// chances = each roll's chance, highest first; chance and th are the highest roll's.
// Key drops and groups holding one come first, then by chance; items of a group likewise.
export function dropRows(drops, items) {
  const infoOf = (k) => items?.[k]?.[2] || null;
  const one = (key, rate, share = 1, rates = [rate]) => ({
    key, info: infoOf(key), chance: dropChance(rate) * share, chances: rates.map((x) => dropChance(x) * share),
    th: [1, 2, 3, 4].map((t) => dropChance(rate, t) * share),
    ths: [1, 2, 3, 4].map((t) => rates.map((x) => dropChance(x, t) * share)),
  });
  const blocks = mergeSets(drops).map(({ d, rates }) => {
    const rolls = rates.length;
    if (d[0] != null) {
      const r = { ...one(d[0], d[1], 1, rates), rolls };
      return { key: isKey(r.info), chance: r.chance, rows: [r] };
    }
    const list = d[2] || [];
    const total = list.reduce((s, g) => s + (g[1] || 0), 0) || 1;
    const subs = list.map((g) => ({ ...one(g[0], d[1], (g[1] || 0) / total, rates), sub: true, groupChance: dropChance(d[1]), groupChances: rates.map((x) => dropChance(x)), rolls }))
      .sort((a, b) => isKey(b.info) - isKey(a.info) || b.chance - a.chance);
    const head = { group: true, key: subs.some((s) => isKey(s.info)), chance: dropChance(d[1]), chances: rates.map((x) => dropChance(x)), th: [1, 2, 3, 4].map((t) => dropChance(d[1], t)), rolls };
    return { key: head.key, chance: head.chance, rows: [head, ...subs] };
  });
  blocks.sort((a, b) => b.key - a.key || b.chance - a.chance);
  return blocks.flatMap((b) => b.rows);
}

const JOBS = {
  en: ["WAR", "MNK", "WHM", "BLM", "RDM", "THF", "PLD", "DRK", "BST", "BRD", "RNG", "SAM", "NIN", "DRG", "SMN", "BLU", "COR", "PUP", "DNC", "SCH", "GEO", "RUN"],
  ja: ["戦", "モ", "白", "黒", "赤", "シ", "ナ", "暗", "獣", "吟", "狩", "侍", "忍", "竜", "召", "青", "コ", "か", "踊", "学", "風", "剣"],
};
// Job bits as names: bit k = job k + 1 (the server's item_equipment jobs).
export function jobsText(mask, lang = "en") {
  if (!mask) return "";
  const names = JOBS[lang] || JOBS.en;
  // every job up to SCH (era gear predates GEO and RUN)
  if ((mask & 0xfffff) === 0xfffff) return lang === "ja" ? "全ジョブ" : "All jobs";
  return names.filter((_, k) => mask & (1 << k)).join(lang === "ja" ? "" : " / ");
}

const SLOTS = [
  [1, "Main", "メイン"], [2, "Sub", "サブ"], [4, "Ranged", "レンジ"], [8, "Ammo", "矢弾"], [16, "Head", "頭"], [32, "Body", "胴"],
  [64, "Hands", "両手"], [128, "Legs", "両脚"], [256, "Feet", "両足"], [512, "Neck", "首"], [1024, "Waist", "腰"],
  [6144, "Earring", "耳"], [24576, "Ring", "指"], [32768, "Back", "背"],
];
export function slotText(mask, lang = "en") {
  const s = SLOTS.find(([bit]) => mask & bit);
  return s ? s[lang === "ja" ? 2 : 1] : "";
}

// The server's auction house categories (item_basic.sql aH), as the auction house menus name them.
const AH = {
  1: ["Hand-to-Hand", "格闘武器"], 2: ["Dagger", "短剣"], 3: ["Sword", "片手剣"], 4: ["Great Sword", "両手剣"], 5: ["Axe", "片手斧"],
  6: ["Great Axe", "両手斧"], 7: ["Scythe", "両手鎌"], 8: ["Polearm", "両手槍"], 9: ["Katana", "片手刀"], 10: ["Great Katana", "両手刀"],
  11: ["Club", "片手棍"], 12: ["Staff", "両手棍"], 13: ["Ranged", "射撃・弓術"], 14: ["Instrument", "楽器"], 15: ["Ammunition", "矢・弾"],
  16: ["Shield", "盾"], 17: ["Head armour", "頭防具"], 18: ["Body armour", "胴防具"], 19: ["Hand armour", "両手防具"], 20: ["Leg armour", "両脚防具"],
  21: ["Foot armour", "両足防具"], 22: ["Neck", "首装備"], 23: ["Waist", "腰装備"], 24: ["Earring", "耳装備"], 25: ["Ring", "指装備"],
  26: ["Back", "背装備"], 28: ["White magic scroll", "白魔法スクロール"], 29: ["Black magic scroll", "黒魔法スクロール"],
  30: ["Summoning scroll", "召喚魔法スクロール"], 31: ["Ninjutsu scroll", "忍術スクロール"], 32: ["Song scroll", "歌スクロール"],
  33: ["Medicine", "薬品"], 34: ["Furnishing", "調度品"], 35: ["Crystal", "クリスタル"], 36: ["Card", "カード"], 37: ["Cursed item", "呪物"],
  38: ["Smithing material", "鍛冶素材"], 39: ["Goldsmithing material", "彫金素材"], 40: ["Clothcraft material", "裁縫素材"],
  41: ["Leathercraft material", "革細工素材"], 42: ["Bonecraft material", "骨細工素材"], 43: ["Woodworking material", "木工素材"],
  44: ["Alchemy material", "錬金術素材"], 45: ["Geomancy scroll", "風水魔法スクロール"], 46: ["Miscellaneous", "その他"],
  47: ["Fishing gear", "釣り具"], 48: ["Pet item", "獣の餌・ペット用品"], 49: ["Ninja tool", "忍具"], 50: ["Beast-made", "獣人製品"],
  51: ["Fish", "魚介類"], 52: ["Meal (meat, eggs)", "料理（肉・卵）"], 53: ["Meal (seafood)", "料理（魚介）"], 54: ["Meal (vegetables)", "料理（野菜）"],
  55: ["Soup", "スープ"], 56: ["Bread, rice", "パン・米"], 57: ["Sweets", "スイーツ"], 58: ["Drink", "ドリンク"], 59: ["Ingredient", "食材"],
  60: ["Dice", "ダイス"], 61: ["Automaton", "からくり"], 62: ["Grip", "グリップ"], 63: ["Alchemy material", "錬金術素材"],
  64: ["Miscellaneous", "その他"], 65: ["Miscellaneous", "その他"],
};
const SKILLS = {
  1: ["Hand-to-Hand", "格闘"], 2: ["Dagger", "短剣"], 3: ["Sword", "片手剣"], 4: ["Great Sword", "両手剣"], 5: ["Axe", "片手斧"],
  6: ["Great Axe", "両手斧"], 7: ["Scythe", "両手鎌"], 8: ["Polearm", "両手槍"], 9: ["Katana", "片手刀"], 10: ["Great Katana", "両手刀"],
  11: ["Club", "片手棍"], 12: ["Staff", "両手棍"], 25: ["Bow", "弓術"], 26: ["Gun / crossbow", "射撃"], 27: ["Throwing", "投てき"],
  41: ["Stringed instrument", "弦楽器"], 42: ["Wind instrument", "管楽器"], 45: ["Handbell", "風水鈴"], 48: ["Fishing rod", "釣り竿"],
};
const TYPES = {
  1: ["Item", "アイテム"], 2: ["Linkshell", "リンクシェル"], 3: ["Furnishing", "調度品"], 4: ["Automaton part", "からくり"],
  5: ["Usable item", "使用アイテム"], 6: ["Armour", "防具"], 7: ["Weapon", "武器"], 8: ["Currency", "通貨"], 9: ["Flowerpot", "植木鉢"],
};

// What kind of item it is: "Weapon · Scythe", "Armour · Head", "Leathercraft material", "Usable item".
export function typeText(info, lang = "en") {
  if (!info) return "";
  const k = lang === "ja" ? 1 : 0;
  const base = TYPES[info.t]?.[k] || TYPES[1][k];
  if (info.t === 7) return [base, SKILLS[info.w]?.[k] || AH[info.c]?.[k] || slotText(info.s, lang)].filter(Boolean).join(" · ");
  if (info.t === 6) return [base, slotText(info.s, lang)].filter(Boolean).join(" · ");
  return AH[info.c]?.[k] || base;
}

// The gear line: "Lv 62 · DRK / SAM" (the slot is in the type line).
export function gearText(info, lang = "en") {
  if (!info?.lv) return "";
  return [`Lv ${info.lv}`, jobsText(info.j, lang)].filter(Boolean).join(" · ");
}

const W = {
  oneOf: ["One of these", "以下のどれか"],
  rolls: ["rolled {n} times a kill", "1回の撃破で{n}回抽選"],
  rollsTip: ["Rolled {n} times a kill: {p} each, so at least one {q}", "1回の撃破で{n}回抽選：各{p}、1個以上は{q}"],
  rollsList: ["Rolled {n} times a kill: {p}, so at least one {q}", "1回の撃破で{n}回抽選：{p}、1個以上は{q}"],
  rare: ["Rare", "レア"], ex: ["Ex", "エクス"],
  noAh: ["Not sold at the auction house", "競売不可"],
  stack: ["Stacks to {n}", "{n}個までスタック"],
  sells: ["Shops buy it for {n} gil", "店売り {n}ギル"],
  usedFor: ["Used for", "使い道"],
  chance: ["Chance a kill drops it: {p}", "ドロップ率（1回の撃破）：{p}"],
  groupShare: ["(one item of a group: its share of the group's {p})", "（グループ {p} のうちの分）"],
  th: ["With Treasure Hunter: {x}", "トレジャーハンター：{x}"],
  pop: ["Pops", "呼び出し"], quest: ["Quest", "クエスト"], mission: ["Mission", "ミッション"], battle: ["Opens", "BF"],
  trade: ["Trade", "トレード"], atQ: ["at a ???", "???に"], to: ["to {x}", "{x}に"], inAreas: ["in {n} areas", "{n}エリア"],
  at: ["at {x}", "{x}で"],
  // (1.30.0) where to get a pop item (the World monitor's /api/atlas/nm pops)
  whereGet: ["Where to get it", "入手方法"], noSource: ["Not in the server's data: see its BG-Wiki page", "サーバーのデータにありません：BG-Wikiを参照"],
  s_drop: ["Drop", "ドロップ"], s_battle: ["Battlefield", "BF"], s_zeni: ["Zeni", "ジェン"], s_craft: ["Craft", "合成"],
  s_desynth: ["Desynth", "分解"], s_shop: ["Shop", "ショップ"], s_fish: ["Fishing", "釣り"], s_box: ["Box", "使用"],
  sanraku: ["from Sanraku (Aht Urhgan Whitegate)", "サンラク（アトルガン白門）"], zeniPrice: ["{a}-{b} zeni", "{a}～{b}ジェン"],
  needs: ["needs {x}", "{x}が必要"], gil: ["{n} gil", "{n}ギル"], using: ["using {x}", "{x}を使用"],
  moreMobs: ["and {n} more monsters", "ほか{n}体"], inArea: ["in {x}", "{x}"], wikiClick: ["Click it to open its BG-Wiki page", "クリックでBG-Wikiのページを開く"],
};
// (monitor 2.43.0) the page's own words are English whatever the language choice; Rare / Ex are the game's tags and
// follow it, like the names, item kinds, slots and jobs
const TERM_WORDS = new Set(["rare", "ex"]);
const word = (k, lang, vars = {}) => (W[k][lang === "ja" && TERM_WORDS.has(k) ? 1 : 0] || W[k][0]).replace(/\{(\w+)\}/g, (m, v) => (v in vars ? vars[v] : m));
export const itemWord = word;

// What an item is used for, one line each (nm_data.json uses: ["pop", nm, zone, npc] or [kind, name, area]); the
// same NPC in many areas on one line ("Trade to Relic in 16 areas"). Returns [{ k, html }]; areaOf(zone id) names an
// area, esc escapes text.
export function usesLines(uses, lang, esc, areaOf = () => "") {
  const out = [];
  const trades = new Map();
  for (const u of uses || []) {
    if (!Array.isArray(u) || u.length < 3) continue;
    if (u[0] === "trade") {
      if (!trades.has(u[1])) { trades.set(u[1], []); out.push({ trade: u[1] }); }
      trades.get(u[1]).push(u[2]);
      continue;
    }
    out.push({ u });
  }
  const tag = (k) => `<span class="iuse-k iuse-${k}">${esc(word(k, lang))}</span>`;
  return out.map((x) => {
    if (x.trade) {
      const areas = trades.get(x.trade);
      const who = x.trade === "???" ? word("atQ", lang) : word("to", lang, { x: esc(x.trade) });
      const where = areas.length > 1 ? word("inAreas", lang, { n: areas.length }) : `(${esc(areas[0])})`;
      return { k: "trade", html: `${tag("trade")} ${who} ${where}` };
    }
    const u = x.u;
    if (u[0] === "pop") {
      const area = areaOf(u[2]);
      return { k: "pop", html: `${tag("pop")} <b>${esc(String(u[1]).replace(/_/g, " "))}</b> ${word("at", lang, { x: esc(u[3]) })}${area ? ` (${esc(area)})` : ""}` };
    }
    const k = W[u[0]] ? u[0] : "trade";
    return { k, html: `${tag(k)} ${esc(u[1])}${u[2] ? ` (${esc(u[2])})` : ""}` };
  });
}

// (1.30.0) Where to get a pop item, one line each, from the World monitor's sources (world_monitor_nms.py sources_of):
// monster drops with their chance, battlefields, Sanraku's Zeni, recipes, shops, fishing (all spots on one line), item
// boxes. Names and areas come in English from the monitor. Returns html strings; esc escapes text.
export function sourceLines(sources, lang, esc) {
  const tag = (k) => `<span class="iuse-k iuse-src">${esc(word(`s_${k}`, lang))}</span>`;
  const num = (n) => Number(n || 0).toLocaleString("en");
  const fish = (sources || []).filter((s) => s.k === "fish").map((s) => s.area);
  const sep = ", ";
  const out = [];
  for (const s of sources || []) {
    if (s.k === "drop") out.push(`${tag("drop")} ${esc(s.mob)}${s.area ? ` (${esc(s.area)})` : ""}${sep}${pct(s.rate)}`);
    else if (s.k === "battle") out.push(`${tag("battle")} ${esc(s.name)} (${esc(s.area)})`);
    else if (s.k === "zeni") {
      out.push(`${tag("zeni")} ${esc(word("sanraku", lang))}${s.price ? `${sep}${esc(word("zeniPrice", lang, { a: num(s.price[0]), b: num(s.price[1]) }))}` : ""}`
        + `${s.seals?.length ? `; ${esc(word("needs", lang, { x: s.seals.join(" + ") }))}` : ""}`);
    } else if (s.k === "craft" || s.k === "desynth") {
      out.push(`${tag(s.k)} ${esc(s.craft)} ${s.lvl}${s.with?.length ? `: ${esc(s.with.join(", "))}` : ""}`);
    } else if (s.k === "shop") out.push(`${tag("shop")} ${esc(s.name)} (${esc(s.area)})${sep}${esc(word("gil", lang, { n: num(s.price) }))}`);
    else if (s.k === "fish" && s.area === fish[0]) {
      out.push(`${tag("fish")} ${fish.length > 1 ? `<span title="${esc(fish.join(", "))}">${esc(word("inAreas", lang, { n: fish.length }))}</span>`
        : esc(word("inArea", lang, { x: fish[0] }))}`);
    } else if (s.k === "box") out.push(`${tag("box")} ${esc(word("using", lang, { x: s.item }))}`);
    else if (s.k === "more") out.push(`<span class="itip-more">${esc(word("moreMobs", lang, { n: s.n }))}</span>`);
  }
  return out;
}

// (1.30.0) The hover box of a pop item on the NM card's live part: the World monitor's item (name, ja, desc, rare, ex,
// id, icon, sources, uses as {k: "pop", nm, npc, area} or {k, name, area}, link), in the drops' box style.
export function popTipHtml(it, lang, esc) {
  const main = (lang === "ja" && it.ja) || it.name;
  const other = lang === "ja" ? (it.ja ? it.name : "") : it.ja;
  const badges = [it.rare ? word("rare", lang) : "", it.ex ? word("ex", lang) : ""].filter(Boolean).join(" · ");
  const tag = (k) => `<span class="iuse-k iuse-${k}">${esc(word(k, lang))}</span>`;
  const uses = (it.uses || []).map((u) => (u.k === "pop"
    ? `${tag("pop")} <b>${esc(u.nm)}</b> ${word("at", lang, { x: esc(u.npc) })}${u.area ? ` (${esc(u.area)})` : ""}`
    : `${tag(W[u.k] ? u.k : "trade")} ${esc(u.name || "")}${u.area ? ` (${esc(u.area)})` : ""}`));
  const where = sourceLines(it.sources, lang, esc);
  return `<div class="itip">${iconHtml({ ic: it.icon, id: it.id }, "itip-icon")}<div><b>${esc(main)}</b>${other ? `<span class="itip-sub">${esc(other)}</span>` : ""}`
    + `${badges ? `<span class="itip-kind">${esc(badges)}</span>` : ""}</div></div>`
    + (it.desc ? `<div class="itip-desc">${esc(it.desc)}</div>` : "")
    + `<div class="itip-uses"><span class="itip-h">${esc(word("whereGet", lang))}</span>${where.length
      ? where.map((l) => `<span>${l}</span>`).join("") : `<span>${esc(word("noSource", lang))}</span>`}</div>`
    + (uses.length ? `<div class="itip-uses"><span class="itip-h">${esc(word("usedFor", lang))}</span>${uses.map((u) => `<span>${u}</span>`).join("")}</div>` : "")
    + (it.link ? `<div class="itip-rate"><span>${esc(word("wikiClick", lang))}</span></div>` : "");
}

// (1.30.0) The NM card's pop item line: each item a link to its BG-Wiki page carrying data-pi (its index in the flat
// list of the pops' items, for the hover box; named in the chosen language), then the key items it needs as links.
export function popLineHtml(pops, esc, lang = "en") {
  let n = 0;
  const parts = [];
  for (const p of pops || []) {
    for (const it of p.items || []) {
      parts.push(`<a class="pop-item" data-pi="${n++}" href="${esc(it.link)}" target="_blank" rel="noopener noreferrer">`
        + `${it.icon && it.id ? `<img class="ic" src="game/items/${it.id}.png" alt="" loading="lazy">` : ""}${esc((lang === "ja" && it.ja) || it.name)}</a>`);
    }
    for (const ki of p.kis || []) {
      parts.push(`<a class="pop-ki" href="${esc(ki.link)}" target="_blank" rel="noopener noreferrer">${esc(ki.name)}</a>`);
    }
  }
  return parts.join(", ");
}

// An item's icon (game/items/<id>.png), or an empty box of the same size when the client has none.
export function iconHtml(info, cls = "iicon") {
  return info?.ic && info.id ? `<img class="${cls}" src="game/items/${info.id}.png" alt="" loading="lazy">` : `<span class="${cls} iicon-none"></span>`;
}

// The NM card's drop list: one row per item (icon, name, chance; key drops starred and gold, Rare / Ex in the
// hover box, as names run long in the card), a group's head row "One of these".
// Rows carry data-di = the index in rows, for the hover box.
export function dropsHtml(rows, items, lang, esc) {
  const rollsMark = (r) => (r.rolls > 1 ? ` <span class="drop-rolls" title="${esc(word("rolls", lang, { n: r.rolls }))}">×${r.rolls}</span>` : "");
  const name = (k) => (lang === "ja" && items?.[k]?.[1]) || items?.[k]?.[0] || String(k).replace(/_/g, " ");
  return `<ul class="drops">${rows.map((r, i) => {
    if (r.group) {
      return `<li class="drop-grp${r.key ? " key" : ""}"><span class="drop-star" aria-hidden="true">${r.key ? "★" : ""}</span><span class="drop-name">${esc(word("oneOf", lang))}${rollsMark(r)}</span><span class="drop-pct">${chancesText(r.chances || [r.chance])}</span></li>`;
    }
    return `<li class="drop${r.sub ? " sub" : ""}${isKey(r.info) ? " key" : ""}" tabindex="0" data-di="${i}">`
      + `<span class="drop-star" aria-hidden="true">${!r.sub && isKey(r.info) ? "★" : ""}</span>${iconHtml(r.info)}`
      + `<span class="drop-name">${esc(name(r.key))}${r.sub ? "" : rollsMark(r)}</span><span class="drop-pct">${chancesText(r.chances || [r.chance])}</span></li>`;
  }).join("")}</ul>`;
}

// The hover box of one drop: icon, names (both languages), type, Rare / Ex, gear, the client's description, uses,
// stack, shop price and the chance (with TH1 - TH4).
export function itemTipHtml(row, items, lang, esc, areaOf) {
  const it = items?.[row.key] || [];
  const info = it[2] || {};
  const [en, ja] = it;
  const main = (lang === "ja" && ja) || en || String(row.key).replace(/_/g, " ");
  const other = lang === "ja" ? (ja ? en : "") : ja;
  const f = info.f || 0;
  const badges = [typeText(info, lang), f & RARE ? word("rare", lang) : "", f & EX ? word("ex", lang) : ""].filter(Boolean).join(" · ");
  const desc = (lang === "ja" && info.dj) || info.de || info.dj || "";
  const gear = gearText(info, lang);
  const uses = usesLines(info.u, lang, esc, areaOf);
  const facts = [info.st ? word("stack", lang, { n: info.st }) : "", info.g ? word("sells", lang, { n: info.g.toLocaleString("en") }) : "",
    f & NO_AH && !(f & EX) ? word("noAh", lang) : ""].filter(Boolean);
  const chances = row.chances || [row.chance];
  const same = chances.every((x) => x === chances[0]);
  const ths = row.ths || row.th?.map((v) => [v]);
  const th = ths?.some((l) => l.some((v, k) => v !== chances[k])) ? ths.map((l, k) => `TH${k + 1} ${chancesText(l)}`).join(", ") : "";
  return `<div class="itip">${iconHtml(info, "itip-icon")}<div><b>${esc(main)}</b>${other ? `<span class="itip-sub">${esc(other)}</span>` : ""}`
    + `<span class="itip-kind">${esc(badges)}</span></div></div>`
    + (desc ? `<div class="itip-desc">${esc(desc)}</div>` : "")
    + (gear ? `<div class="itip-gear">${esc(gear)}</div>` : "")
    + (uses.length ? `<div class="itip-uses"><span class="itip-h">${esc(word("usedFor", lang))}</span>${uses.map((u) => `<span>${u.html}</span>`).join("")}</div>` : "")
    + (facts.length ? `<div class="itip-facts">${facts.map((x) => `<span>${esc(x)}</span>`).join("")}</div>` : "")
    + `<div class="itip-rate"><span>${esc(word("chance", lang, { p: chancesText(chances) }))}${row.sub ? ` <small>${esc(word("groupShare", lang, { p: chancesText(row.groupChances || [row.groupChance]) }))}</small>` : ""}</span>`
    + (row.rolls > 1 ? `<span>${esc(same ? word("rollsTip", lang, { n: row.rolls, p: pct(row.chance), q: pct(atLeastOnce(chances)) })
      : word("rollsList", lang, { n: row.rolls, p: chances.map(pct).join(", "), q: pct(atLeastOnce(chances)) }))}</span>` : "")
    + (th ? `<span>${esc(word("th", lang, { x: th }))}</span>` : "") + `</div>`;
}
