// Notorious monsters and quest / mission NPCs on an area's map: the words for their details, free of the DOM.
// The data is game/points/<zone>.json (tools/extract_points.py); a place is [map, px, py, grid] on the 512 picture.

import { PEOPLE_KINDS, personShown } from "./people.js";

// exits, ways to the area's other maps (game/ways.json), teleports (game/mobs/<zone>.json "tp"), NMs, the Voidwalker NMs' spots, monster spawns ("m"), quest NPCs,
// mission NPCs, then the people: shops, guilds, services, townspeople (people.js)
export const POINT_KINDS = ["exit", "way", "tp", "nm", "vw", "mob", "q", "m", ...PEOPLE_KINDS];
// The kinds of teleport marks, in the legend's order; each has its own switch (on.tp_<kind>, on unless false).
export const TP_KINDS = ["home", "guide", "crag", "maw", "waypoint"];
export const tpShown = (on, tk) => !!on.tp && on[`tp_${tk}`] !== false;

// The spots an area's Voidwalker NMs stand hidden at: all of them share the same ones (tools/voidwalker.py), so they
// are drawn once, not once per NM. [[map, px, py, grid]]
export function voidSpots(data) {
  return (data?.nm || []).find((n) => n.vw && n.at?.length)?.at || [];
}

// The ways between an area's own maps, one row for each end you can leave from: rows of game/ways.json are
// [kind, [map, px, py, grid], [map, px, py, grid]]; a jump down ("drop") and a one-way gate ("gate1") start only at the
// first, and so do the teleporters, doors, ladders and lifts of game/warps.json ("warp", "walk1", "lift1"), whose second
// place is [map] alone where it is not always the same spot. [{ kind, at, to }], both places as [map, px, py, grid]
const ONE_WAY = new Set(["drop", "gate1", "warp", "walk1", "lift1"]);
export function wayEnds(rows) {
  return (rows || []).flatMap(([kind, a, b]) => [
    { kind, at: a, to: b },
    ...(ONE_WAY.has(kind) ? [] : [{ kind, at: b, to: a }]),
  ]);
}

// The exits and ways of every area with the teleporters, portals, ladders and doors that are no zone lines:
// warps = game/warps.json (tools/extract_warps.py), {zone: { exits: [exit row], ways: [way row] }}. [exits, ways]
export function joinWarps(exits, ways, warps) {
  const join = (all, key) => {
    const out = { ...all };
    for (const [zone, w] of Object.entries(warps || {})) if (w[key]) out[zone] = [...(out[zone] || []), ...w[key]];
    return out;
  };
  return [join(exits, "exits"), join(ways, "ways")];
}

const NM_KINDS = {
  king: { en: "Land King", ja: "ランドキング" },
  timed: { en: "Timed spawn", ja: "時間湧き" },
  condition: { en: "Timed, with conditions", ja: "条件付きの時間湧き" },
  lottery: { en: "Placeholder lottery", ja: "抽選湧き（PH）" },
  forcepop: { en: "Force pop", ja: "トリガーで呼び出し" },
  linked: { en: "Spawned by a script", ja: "スクリプトで出現" },
  quest: { en: "Quest", ja: "クエスト" },
  system: { en: "Garrison, Besieged and the like", ja: "ガリスン・ビシージドなど" },
  battlefield: { en: "Battlefield", ja: "バトルフィールド" },
  instance: { en: "Instance", ja: "インスタンス" },
  voidwalker: { en: "Voidwalker", ja: "ヴォイドウォーカー" },
  other: { en: "Other", ja: "その他" },
};

// Quest and mission logs, keyed without underscores (old scripts say AHTURHGAN, new ones AHT_URHGAN).
const LOGS = {
  SANDORIA: { en: "San d'Oria", ja: "サンドリア" },
  BASTOK: { en: "Bastok", ja: "バストゥーク" },
  WINDURST: { en: "Windurst", ja: "ウィンダス" },
  JEUNO: { en: "Jeuno", ja: "ジュノ" },
  OTHERAREAS: { en: "Other Areas", ja: "その他の地域" },
  OUTLANDS: { en: "Outlands", ja: "辺境" },
  AHTURHGAN: { en: "Aht Urhgan", ja: "アトルガン" },
  CRYSTALWAR: { en: "Crystal War", ja: "クリスタル戦争" },
  ABYSSEA: { en: "Abyssea", ja: "アビセア" },
  ADOULIN: { en: "Adoulin", ja: "アドゥリン" },
  COALITION: { en: "Coalition", ja: "ワークス" },
  ZILART: { en: "Rise of the Zilart", ja: "ジラートの幻影" },
  COP: { en: "Chains of Promathia", ja: "プロマシアの呪縛" },
  TOAU: { en: "Treasures of Aht Urhgan", ja: "アトルガンの秘宝" },
  WOTG: { en: "Wings of the Goddess", ja: "アルタナの神兵" },
  ACP: { en: "A Crystalline Prophecy", ja: "石の見る夢" },
  AMK: { en: "A Moogle Kupo d'Etat", ja: "戦慄！モグ祭りの夜" },
  ASA: { en: "A Shantotto Ascension", ja: "シャントット帝国の陰謀" },
  SOA: { en: "Seekers of Adoulin", ja: "アドゥリンの魔境" },
  ROV: { en: "Rhapsodies of Vana'diel", ja: "ヴァナ・ディールの星唄" },
  TVR: { en: "The Voracious Resurgence", ja: "蝕世のエンブリオ" },
};

const W = {
  every: { en: "Respawns every {t}", ja: "再出現 {t} ごと" },
  window: { en: "Pops {t} after its last kill", ja: "前回の討伐から {t} 後に出現" },
  lottery: { en: "{p}% chance when {ph} is killed", ja: "{ph} を倒すと {p}% の確率" },
  cooldown: { en: "then not for {t}", ja: "その後 {t} は出ない" },
  pop: { en: "Pop at {npc}", ja: "{npc} で呼び出し" },
  with: { en: "with {x}", ja: "必要：{x}" },
  keyItem: { en: "a key item", ja: "だいじなもの" },
  oneOf: { en: "one of {x}", ja: "{x} のどれか" },
  more: { en: "+{n} more", ja: "ほか {n} 件" },
};
// (monitor 2.43.0) the page's own words are English whatever the language choice (i18n.js WORDS); names follow it
const word = (k, lang, vars = {}) => W[k].en.replace(/\{(\w+)\}/g, (m, v) => (v in vars ? vars[v] : m));

export const nmKindName = (k, lang) => NM_KINDS[k]?.[lang] || NM_KINDS[k]?.en || k || "";
export const logName = (log, lang) => {
  const e = LOGS[String(log || "").replace(/_/g, "")];
  return e ? e[lang] || e.en : String(log || "");
};

// Seconds as a short time: 90 -> "90 s", 900 -> "15 min", 3600 -> "1 h", 75600 -> "21 h".
export function duration(s, lang = "en") {
  const ja = lang === "ja";
  if (s < 120) return ja ? `${s}秒` : `${s} s`;
  if (s < 7200 && s % 3600) return ja ? `${Math.round(s / 60)}分` : `${Math.round(s / 60)} min`;
  const h = Math.round((s / 3600) * 10) / 10;
  return ja ? `${h}時間` : `${h} h`;
}

// A range of seconds [lo, hi] (or one number): "1-2 h", "21-24 h", "15 min".
export function span(r, lang = "en") {
  const [lo, hi] = Array.isArray(r) ? r : [r, r];
  if (lo === hi || hi == null) return duration(lo, lang);
  const a = duration(lo, lang), b = duration(hi, lang);
  const unit = (x) => x.replace(/^[\d.]+\s?/, "");
  return unit(a) === unit(b) ? `${a.replace(/\s?[^\d.]+$/, "")}-${b}` : `${a}-${b}`;
}

const plain = (s) => String(s || "").replace(/_/g, " ");

// An item's name in the page language: items[key] = [en, ja].
export const itemName = (key, items, lang) => (lang === "ja" && items?.[key]?.[1]) || items?.[key]?.[0] || plain(key);

// How an NM comes out, as short lines: English words, item names in the chosen language.
export function spawnLines(nm, items, lang) {
  const t = nm.t || {};
  const out = [];
  if (t.timer) out.push(word("every", lang, { t: span(t.timer) }));
  if (t.window) out.push(word("window", lang, { t: span(t.window) }));
  for (const s of t.lottery || []) {
    let line = word("lottery", lang, { p: s.chance, ph: (s.ph || []).map(plain).join(" / ") || "?" });
    if (s.cooldown) line += ", " + word("cooldown", lang, { t: duration(s.cooldown) });
    out.push(line);
  }
  for (const p of t.pops || []) {
    let line = word("pop", lang, { npc: plain(p.npc) });
    const need = [...(p.items || []).map((k) => itemName(k, items, lang)), ...(p.kis?.length ? [word("keyItem", lang)] : [])];
    if (need.length) line += " " + word("with", lang, { x: need.join(", ") });
    out.push(line);
  }
  for (const c of nm.cond || []) out.push(c);
  return out;
}

// A drop as text: "Clipeus 100%", or a group "one of A / B 24%". Rates are per mille.
export function dropText(d, items, lang) {
  const pct = `${Math.round(d[1]) / 10}%`;
  if (d[0] == null) {
    const names = (d[2] || []).map((g) => itemName(g[0], items, lang)).join(" / ");
    return `${word("oneOf", lang, { x: names })} ${pct}`;
  }
  return `${itemName(d[0], items, lang)} ${pct}`;
}

// A list cut to n, with "+k more" at the end.
export function capList(list, n, lang) {
  return list.length > n ? [...list.slice(0, n), word("more", lang, { n: list.length - n })] : list;
}

// Which marker kinds a point shows as: an NM, or an NPC with quests and / or missions.
export function pointKinds(p, isNm) {
  if (isNm) return ["nm"];
  return [p.q?.length ? "q" : null, p.m?.length ? "m" : null].filter(Boolean);
}

// The side list of the big map: the area's exits, ways to its other maps, teleports, NPCs, people and NMs as rows { i, at: [map, px, py, grid] | null },
// those of the floor shown first (here), then the other floors' in floor order, then those with no fixed spot.
// exps: the expansions switched on (a Set), for the people a later one added.
export function mapLists(data, map, exps = null) {
  const rows = (list, atOf) => (list || []).map((p, i) => {
    const at = atOf(p) || [];
    const spot = at.find((a) => a[0] === map) || at[0] || null;
    return { i, at: spot, here: spot?.[0] === map };
  }).sort((a, b) => b.here - a.here || (a.at?.[0] ?? 1e9) - (b.at?.[0] ?? 1e9) || a.i - b.i);
  const people = rows(data?.people, (p) => p.at);
  const ofKind = (k) => people.filter((r) => {
    const p = data.people[r.i];
    return p.k === k && personShown(p, exps) && !(k === "folk" && p.npc != null);
  });
  return {
    ...Object.fromEntries(PEOPLE_KINDS.map((k) => [k, ofKind(k)])),
    npc: rows(data?.npc, (n) => n.at && [n.at]),
    tp: rows(data?.tp, (t) => (t[2] != null ? [[t[2], t[3], t[4], t[5]]] : null)).filter((r) => r.at),
    exit: rows(data?.exits, (e) => [[e[1], e[2], e[3], e[4]]]),
    way: rows(data?.ways, (w) => [w.at]),
    nm: rows(data?.nm, (n) => n.at),
  };
}
// A name without its marks and spaces: the lists write "Be'Hya Hundredwall" and "BeHya Hundredwall" for one NM.
export const plainName = (s) => String(s || "").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");

// A mark that an NM's mark would hide (a "???" that pops it, a quest NPC, a shop, a teleport at the same spot) stands
// beside it instead: aside -1 left of it, 1 right.
const NM_COVERS = 6; // picture units
function standAside(places) {
  const nms = places.filter((p) => p.kind === "nm" || p.kind === "vw");
  for (const p of places) {
    if (p.kind === "mob" || p.kind === "nm" || p.kind === "vw") continue;
    const over = nms.find((n) => Math.hypot(n.x - p.x, n.y - p.y) < NM_COVERS);
    if (over) p.aside = p.x > over.x ? 1 : -1;
  }
}

// The names written beside the NMs' marks on the big map of one floor: [{ i, x, y, name }]. An NM with more spots than
// NM_SPOTS there is named once, on the spot nearest their middle; one name is not written twice within NM_NEAR.
const NM_SPOTS = 3, NM_NEAR = 26; // (spots, picture units)
export function nmNames(data, map) {
  const out = [];
  (data?.nm || []).forEach((nm, i) => {
    if (nm.vw) return;
    let spots = (nm.at || []).filter((a) => a[0] === map);
    if (spots.length > NM_SPOTS) {
      const mx = spots.reduce((t, a) => t + a[1], 0) / spots.length, my = spots.reduce((t, a) => t + a[2], 0) / spots.length;
      const far = (a) => Math.hypot(a[1] - mx, a[2] - my);
      spots = [spots.reduce((best, a) => (far(a) < far(best) ? a : best))];
    }
    for (const [, x, y] of spots) {
      if (!out.some((o) => o.name === nm.n && Math.hypot(o.x - x, o.y - y) < NM_NEAR)) out.push({ i, x, y, name: nm.n });
    }
  });
  return out;
}

// The places on one floor (map number) of the kinds that are switched on: [{ kind, i, x, y, grid, to?, n?, tk? }].
// data.mobs: [{ p: [[map, px, py, count, grid]], a: [[map, ring]] }] per monster row, drawn first (underneath);
// data.tp: [[kind, name, map, px, py, grid]]; data.exits: [[to, map, px, py, grid, kind], ...] (game/exits.json),
// drawn last so they sit on top; data.ways: wayEnds() of the area. data.people: a quest NPC who also keeps a shop has the shop's mark only, with a badge
// (badge: "q" / "m", npc: its number). NMs lie above everything but the exits and ways.
export function placesOn(data, map, on, exps = null) {
  const out = [];
  if (!data) return out;
  if (on.mob) {
    (data.mobs || []).forEach((m, i) => {
      for (const p of m.p || []) if (p[0] === map) out.push({ kind: "mob", i, x: p[1], y: p[2], n: p[3], grid: p[4] });
    });
  }
  const shared = new Set(); // the quest NPCs that have a shop's, guild's or service's mark
  const people = [];
  (data.people || []).forEach((p, i) => {
    if (!on[p.k] || !personShown(p, exps) || (p.k === "folk" && p.npc != null)) return;
    const npc = p.npc != null ? data.npc?.[p.npc] : null;
    const badge = npc ? pointKinds(npc, false).find((k) => on[k]) : null;
    for (const at of p.at || []) {
      if (at[0] !== map) continue;
      if (badge) shared.add(p.npc);
      people.push({ kind: p.k, i, x: at[1], y: at[2], grid: at[3], ...(badge ? { badge, npc: p.npc } : {}) });
    }
  });
  out.push(...people.filter((p) => p.kind === "folk"), ...people.filter((p) => p.kind !== "folk")); // townspeople underneath
  (data.npc || []).forEach((n, i) => {
    if (!n.at || n.at[0] !== map || shared.has(i)) return;
    const kinds = pointKinds(n, false).filter((k) => on[k]);
    if (kinds.length) out.push({ kind: kinds.join(" "), i, x: n.at[1], y: n.at[2], grid: n.at[3] });
  });
  if (on.tp) {
    (data.tp || []).forEach((t, i) => {
      if (t[2] === map && tpShown(on, t[0])) out.push({ kind: "tp", tk: t[0], i, x: t[3], y: t[4], grid: t[5] });
    });
  }
  if (on.nm) {
    (data.nm || []).forEach((nm, i) => {
      if (nm.vw) return; // a Voidwalker NM: its spots are the area's Voidwalker spots
      for (const at of nm.at || []) if (at[0] === map) out.push({ kind: "nm", i, x: at[1], y: at[2], grid: at[3] });
    });
  }
  if (on.vw) {
    voidSpots(data).forEach((at, i) => {
      if (at[0] === map) out.push({ kind: "vw", i, x: at[1], y: at[2], grid: at[3] });
    });
  }
  standAside(out);
  if (on.way) {
    (data.ways || []).forEach((w, i) => {
      if (w.at[0] === map) out.push({ kind: "way", i, x: w.at[1], y: w.at[2], grid: w.at[3] });
    });
  }
  if (on.exit) {
    (data.exits || []).forEach((e, i) => {
      if (e[1] === map) out.push({ kind: "exit", i, x: e[2], y: e[3], grid: e[4], to: e[0] });
    });
  }
  return out;
}
