import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  CONS, ECOSYSTEMS, FLAG, HUNT_COLORS, KEY_KINDS, areaMonsters, baseExp, conOf, detectsOf, ecoName, expandMobs,
  fitPoint, huntArea, huntBand, iconOf, inRings, keyPlaces, levelText, library, placeOnShape, rankHunting, ringOffsets,
} from "../public/js/mobs.js";
import { STRINGS } from "../public/js/i18n.js";
import { GROUP_MODES, groupColor, groupKey, groupOrder } from "../public/js/groups.js";

// a cut-down era table: differences -3 .. 4, every bracket the same
const TABLE = { min: -3, rows: [[0, ...Array(19).fill(0)], [40, ...Array(19).fill(40)], [70, ...Array(19).fill(70)], [100, ...Array(19).fill(100)], [120, ...Array(19).fill(120)], [140, ...Array(19).fill(140)], [160, ...Array(19).fill(160)], [200, ...Array(19).fill(200)]] };
const A = FLAG.aggro, S = FLAG.sight;
const RAW = {
  sp: { rabbit: ["rabbit", "beast"], goblin: ["goblin", "beastmen"], orc: ["orc", "beastmen"], behemoth: ["behemoth", "beast"], weird: ["x", "supreme_beings"] },
  exp: TABLE,
  zones: {
    100: { ext: [-600, -500, 0, 500], m: [["Wild Rabbit", 1, 2, "rabbit", 0, 20, 300], ["Goblin Thug", 4, 6, "goblin", A | S, 6, 300], ["Jaggedy-Eared Jack", 9, 10, "rabbit", FLAG.nm, 1, 3600]] },
    101: { m: [["Goblin Thug", 8, 9, "goblin", A | S, 4, 300], ["Orcish Grunt", 14, 16, "orc", A | S, 12, 300]] },
  },
  keys: [["hnm", 127, "behemoth", "Behemoth", -269, 74, "E-7", [70, 70], 65000, [75600, 86400]], ["tp", 100, "home", "Home Point #1", -10, 20, "H-8"]],
};

test("rows carry their area, family and ecosystem; unknown ecosystems become other", () => {
  const rows = expandMobs(RAW);
  assert.equal(rows.length, 5);
  assert.deepEqual(rows[1], { zone: 100, i: 1, name: "Goblin Thug", lo: 4, hi: 6, sp: "goblin", fam: "goblin", eco: "beastmen", flags: A | S, n: 6, respawn: 300 });
  assert.equal(expandMobs({ ...RAW, sp: {} })[0].eco, "other");
  assert.deepEqual(expandMobs(null), []);
});

test("the library merges a monster across areas and filters by level, type, aggression and NM", () => {
  const rows = expandMobs(RAW);
  const thug = library(rows, { query: "thug" });
  assert.equal(thug.length, 1);
  assert.deepEqual([thug[0].lo, thug[0].hi, thug[0].n, thug[0].areas.length], [4, 9, 10, 2]);
  assert.deepEqual(thug[0].areas.map((a) => a.zone), [100, 101]);
  assert.equal(library(rows, { query: "beastmen" }).length, 0, "the query matches names, families and species");
  assert.equal(library(rows, { query: "gob" })[0].name, "Goblin Thug");
  assert.deepEqual(library(rows, { lo: 11, hi: 20 }).map((e) => e.name), ["Orcish Grunt"]);
  assert.deepEqual(library(rows, { eco: "beast" }).map((e) => e.name).sort(), ["Jaggedy-Eared Jack", "Wild Rabbit"]);
  assert.equal(library(rows, { aggro: true }).length, 2);
  assert.deepEqual(library(rows, { nm: "only" }).map((e) => e.name), ["Jaggedy-Eared Jack"]);
  assert.equal(library(rows, { nm: "hide" }).length, 3);
  assert.equal(library(rows, { zones: new Set([101]) }).length, 2);
});

test("an area's monsters are merged by name, NMs last, and level ranges read naturally", () => {
  const rows = expandMobs(RAW).filter((r) => r.zone === 100);
  const list = areaMonsters([...rows, { ...rows[0], i: 9, lo: 3, hi: 4, n: 5 }]);
  assert.deepEqual(list.map((m) => m.name), ["Wild Rabbit", "Goblin Thug", "Jaggedy-Eared Jack"]);
  assert.deepEqual(list[0].rows, [0, 9]);
  assert.equal(list[0].n, 25);
  assert.equal(levelText(list[0].levels), "1-4");
  assert.equal(levelText([[1, 1], [2, 3], [5, 6]]), "1-3, 5-6");
  assert.equal(levelText([[7, 7]]), "7");
});

test("base experience and how monsters check follow the level difference", () => {
  assert.equal(baseExp(TABLE, 10, 10), 100);
  assert.equal(baseExp(TABLE, 10, 13), 160);
  assert.equal(baseExp(TABLE, 10, 30), 200, "past the table: its last row");
  assert.equal(baseExp(TABLE, 10, 2), 0, "far below: its first row");
  assert.equal(baseExp(null, 10, 10), 0);
  const real = { min: -1, rows: [[1, 2, 3], [4, 5, 6]] };
  assert.equal(baseExp(real, 6, 6), 5, "the column is the player's 5-level bracket");
  assert.deepEqual([12, 11, 10, 9, 8, 7].map((m) => conOf(TABLE, 10, m)), ["t", "t", "em", "dc", "dc", "tw"]);
  const col = (v) => Array(20).fill(v);
  const wide = { min: -10, rows: [col(0), col(5), ...Array(14).fill(col(50))] };
  assert.equal(conOf(wide, 20, 11), "ep", "below a decent challenge but still worth something");
  assert.equal(conOf(wide, 20, 10), "tw", "no experience: too weak");
  assert.equal(conOf(TABLE, 10, 13), "vt");
  assert.equal(conOf(TABLE, 10, 15), "it");
  for (const c of CONS) assert.ok(STRINGS[`con_${c}`], c);
});

test("hunting: prey near your level scores, NMs don't, aggressive ones far above are flagged", () => {
  const rows = expandMobs(RAW).filter((r) => r.zone === 100);
  const h = huntArea(rows, TABLE, 4, "solo");
  assert.ok(h.score > 0);
  assert.deepEqual(h.prey.map((p) => p.name), ["Goblin Thug", "Wild Rabbit"]);
  assert.ok(!h.prey.some((p) => p.name === "Jaggedy-Eared Jack"));
  assert.equal(h.prey[0].con, "t");
  assert.equal(h.prey[1].con, "dc", "checked by its middle level");
  const z101 = expandMobs(RAW).filter((r) => r.zone === 101);
  assert.deepEqual(huntArea(z101, TABLE, 8, "solo").danger, ["Orcish Grunt"]);
  assert.deepEqual(huntArea(z101, TABLE, 8, "party").danger, [], "a party copes with +6");
  assert.ok(huntArea(z101, TABLE, 12, "party").score > huntArea(z101, TABLE, 12, "solo").score, "parties want tougher prey");
});

test("hunting ranks areas for a level range and keeps to the areas allowed", () => {
  const byZone = new Map();
  for (const r of expandMobs(RAW)) (byZone.get(r.zone) || byZone.set(r.zone, []).get(r.zone)).push(r);
  const low = rankHunting(byZone, TABLE, 2, 5, "solo");
  assert.equal(low[0].zone, 100);
  assert.ok(low[0].best[0] >= 2 && low[0].best[1] <= 5);
  const high = rankHunting(byZone, TABLE, 13, 15, "solo");
  assert.equal(high[0].zone, 101);
  assert.deepEqual(rankHunting(byZone, TABLE, 13, 15, "solo", (z) => z !== 101).map((h) => h.zone), []);
  assert.deepEqual(rankHunting(byZone, TABLE, 5, 2, "solo").map((h) => h.zone), low.map((h) => h.zone), "the range may come backwards");
  assert.deepEqual([0, 10, 20, 40, 70].map((s) => huntBand(s, 100)), [0, 1, 2, 3, 4]);
  assert.equal(HUNT_COLORS.length, 5);
});

test("the map can be coloured and grouped by hunting", () => {
  assert.ok(GROUP_MODES.includes("hunt"));
  assert.equal(groupKey({ hunt: "hb3" }, "hunt"), "hb3");
  assert.equal(groupKey({}, "hunt"), "hb0");
  assert.deepEqual(groupOrder("hunt", []), ["hb4", "hb3", "hb2", "hb1", "hb0"]);
  assert.equal(groupColor("hunt", "hb4"), HUNT_COLORS[4]);
  for (const k of groupOrder("hunt", [])) assert.ok(STRINGS[k], k);
});

test("key places: kinds, pictures and names", () => {
  const kp = keyPlaces(RAW);
  assert.deepEqual(kp[0], { kind: "hnm", zone: 127, sp: "behemoth", name: "Behemoth", x: -269, z: 74, grid: "E-7", lv: [70, 70], hp: 65000, window: [75600, 86400] });
  assert.deepEqual(kp[1], { kind: "home", zone: 100, name: "Home Point #1", x: -10, z: 20, grid: "H-8" });
  for (const k of KEY_KINDS) assert.ok(STRINGS[`kp_${k}`] && STRINGS[`k_${k}`], k);
  assert.equal(iconOf("behemoth", "beast"), "f-behemoth");
  assert.equal(iconOf("rabbit", "beast"), "e-beast");
  assert.equal(iconOf("x", "supreme_beings"), "e-other");
  assert.equal(ecoName("beastmen", "ja"), "獣人");
  assert.equal(ecoName("nope", "en"), "Other");
  assert.deepEqual(detectsOf(A | S | FLAG.truesight), ["sight", "truesight"]);
  for (const d of ["sight", "sound", "magic", "blood", "scent", "truesight", "ability"]) assert.ok(STRINGS[`d_${d}`], d);
});

test("every picture the page can ask for is in the icon sprite", () => {
  const svg = readFileSync(new URL("../public/img/icons.svg", import.meta.url), "utf8");
  const ids = new Set([...svg.matchAll(/<symbol[^>]* id="([^"]+)"/g)].map((m) => m[1]));
  for (const e of ECOSYSTEMS) assert.ok(ids.has(`e-${e.key}`), e.key);
  for (const f of ["behemoth", "adamantoise", "crab", "scorpion", "wyrm"]) assert.ok(ids.has(`f-${f}`), f);
  for (const k of ["home", "guide", "crag", "maw", "waypoint", "nm"]) assert.ok(ids.has(`k-${k}`), k);
  assert.ok(!/<style/.test(svg), "no <style> in the sprite: the CSP blocks it");
});

test("key places go inside the area's outline, north up", () => {
  const box = { x: 1000, y: 2000, w: 400, h: 200 };
  const square = [[[1000, 2000], [1400, 2000], [1400, 2200], [1000, 2200]]];
  const ext = [-100, -50, 100, 50];
  assert.deepEqual(placeOnShape(ext, box, square, [1200, 2100], 0, 0), [1200, 2100]);
  const ne = placeOnShape(ext, box, square, [1200, 2100], 100, 50);
  assert.ok(ne[0] > 1350 && ne[1] < 2020, "north-east goes top right");
  // a triangle: a spot outside it is pulled towards the anchor until inside
  const tri = [[[1000, 2200], [1400, 2200], [1200, 2000]]];
  const p = placeOnShape(ext, box, tri, [1200, 2150], -100, 50);
  assert.ok(inRings(tri, p[0], p[1]));
  assert.equal(placeOnShape(null, box, square, [0, 0], 0, 0), null);
  assert.ok(inRings(square, 1100, 2100));
  assert.ok(!inRings(square, 900, 2100));
});

test("marks around one marker form a ring, wider when there are many", () => {
  assert.deepEqual(ringOffsets(0), []);
  assert.deepEqual(ringOffsets(1), [[0, -20]]);
  const four = ringOffsets(4);
  assert.deepEqual(four.map(([x, y]) => [Math.round(x), Math.round(y)]), [[0, -20], [20, 0], [0, 20], [-20, 0]]);
  const many = ringOffsets(10);
  assert.ok(Math.hypot(...many[0]) > 20);
});

test("fitPoint puts a game position on the world map through an area's fit", () => {
  const fit = [0.2915, 8000, -0.2915, 2500];
  assert.deepEqual(fitPoint(fit, 100, 200), [8029.2, 2441.7]);
  assert.deepEqual(fitPoint(fit, 0, 0), [8000, 2500]);
  assert.equal(fitPoint(null, 1, 2), null);
  assert.equal(fitPoint(fit, null, 2), null);
  assert.equal(fitPoint([1, 2, 3], 1, 2), null);
});

test("a ring of picture cards is wide enough for neighbours to stand clear", async () => {
  const { ringRadius, ringOffsets } = await import("../public/js/mobs.js");
  assert.equal(ringRadius(1, 50), 38);
  for (const n of [2, 3, 4, 7]) {
    const offs = ringOffsets(n, ringRadius(n, 50));
    const d = Math.hypot(offs[0][0] - offs[1][0], offs[0][1] - offs[1][1]);
    assert.ok(d >= 50 * (n <= 3 ? 2.2 : 1.6), `${n} cards: neighbours ${d.toFixed(0)} px apart`);
  }
});

test("the strongest big NM of a group with several is picked by HP, then level", async () => {
  const { strongestByGroup, itemWords } = await import("../public/js/mobs.js");
  const places = [
    { kind: "pop", zone: 130, name: "Suzaku", hp: 25000, lv: [88, 90] },
    { kind: "pop", zone: 130, name: "Genbu", hp: 19000, lv: [88, 90] },
    { kind: "pop", zone: 178, name: "Kirin", hp: 60000, lv: [92, 92] },
    { kind: "hnm", zone: 5, name: "Alone", hp: 9000, lv: [70, 70] },
    { kind: "home", zone: 130, name: "Home Point" },
    { kind: "pop", zone: 7, name: "A", hp: 20000, lv: [80, 80] },
    { kind: "pop", zone: 7, name: "B", hp: 20000, lv: [85, 85] },
  ];
  const byArea = strongestByGroup(places);
  assert.equal(byArea.get(130).name, "Suzaku");
  assert.equal(byArea.get(7).name, "B");
  assert.equal(byArea.has(5), false); // a lone NM needs no mark
  assert.equal(byArea.has(178), false);
  // by region: the sky's strongest is Kirin, though it stands in another area than the four gods
  const sky = new Set([130, 178]);
  const byRegion = strongestByGroup(places, (p) => (sky.has(p.zone) ? "Tu'Lia" : `z${p.zone}`));
  assert.equal(byRegion.get("Tu'Lia").name, "Kirin");
  assert.equal(itemWords("seal_of_suzaku"), "Seal of Suzaku");
  // a Land King and its stronger version with the same figures: the stronger version is the one
  const aery = [{ kind: "hnm", zone: 154, name: "Fafnir", hp: 60000, lv: [90, 90] }, { kind: "hnm", zone: 154, name: "Nidhogg", hp: 60000, lv: [90, 90] }];
  assert.equal(strongestByGroup(aery).get(154).name, "Nidhogg");
  assert.equal(strongestByGroup([...aery].reverse()).get(154).name, "Nidhogg");
});

test("the stronger big NM of a ring takes its first slot; other places keep theirs (monitor 2.64.0)", async () => {
  const { ringSlots, BIG_KINDS } = await import("../public/js/mobs.js");
  const isBig = (p) => BIG_KINDS.has(p.kind);
  // Qulun Dome: Diamond Quadav (a lesser NM) comes first in the data, Za'Dha Adamantking replaces it
  const qulun = [
    { kind: "hnm", name: "Diamond Quadav", hp: 4000, lv: [75, 75], lesser: true },
    { kind: "hnm", name: "Za'Dha Adamantking", hp: 30000, lv: [85, 85] },
  ];
  assert.deepEqual(ringSlots(qulun, isBig), [1, 0]);
  // a teleport between them keeps its slot; the big ones swap the two they had
  const mixed = [qulun[0], { kind: "guide", name: "Survival Guide" }, qulun[1]];
  assert.deepEqual(ringSlots(mixed, isBig), [2, 1, 0]);
  // a Land King and its stronger version with the same figures: the stronger one first; already in order: unchanged
  const aery = [{ kind: "hnm", name: "Nidhogg", hp: 60000, lv: [90, 90] }, { kind: "hnm", name: "Fafnir", hp: 60000, lv: [90, 90] }];
  assert.deepEqual(ringSlots(aery, isBig), [0, 1]);
  assert.deepEqual(ringSlots([...aery].reverse(), isBig), [1, 0]);
  assert.deepEqual(ringSlots([], isBig), []);
});

test("links to read more about a monster are built from its name", async () => {
  const { studyLinks } = await import("../public/js/mobs.js");
  const links = studyLinks("Jailer of Love");
  assert.deepEqual(links.map((l) => l.site), ["BG Wiki", "FFXIclopedia"]);
  assert.equal(links[0].url, "https://www.bg-wiki.com/ffxi/Jailer_of_Love");
  assert.equal(studyLinks("Lamie No.9 <x>")[1].url, "https://ffxiclopedia.fandom.com/wiki/Lamie_No.9_%3Cx%3E");
  assert.equal(studyLinks("King Arthro", "King_Arthro")[0].url, "https://www.bg-wiki.com/ffxi/King_Arthro");
  // the server drops the apostrophe; the wiki's page title puts it back on both sites
  const nomho = studyLinks("NoMho Crimsonarmor", "No'Mho Crimsonarmor");
  assert.equal(nomho[0].url, "https://www.bg-wiki.com/ffxi/No'Mho_Crimsonarmor");
  assert.equal(nomho[1].url, "https://ffxiclopedia.fandom.com/wiki/No'Mho_Crimsonarmor");
  assert.equal(studyLinks("Simurgh", "Simurgh (NM)")[1].url, "https://ffxiclopedia.fandom.com/wiki/Simurgh");
});

test("a ring of cards turns away from a card fixed on the map beside it", async () => {
  const { ringTurn, turned } = await import("../public/js/mobs.js");
  const cards = [{ cx: 100, cy: 100, w: 50, h: 60 }];
  const offsets = [[0, -40]]; // above the marker
  assert.equal(ringTurn(cards, offsets, []), 0);
  assert.equal(ringTurn(cards, offsets, [{ x: 300, y: 300, w: 50, h: 60 }]), 0); // nothing in the way
  const turn = ringTurn(cards, offsets, [{ x: 80, y: 20, w: 50, h: 60 }]); // a card right above
  assert.notEqual(turn, 0);
  const [ox, oy] = turned(offsets[0], turn);
  const x = 100 + ox - 25, y = 100 + oy - 30;
  assert.ok(x >= 130 || x + 50 <= 80 || y >= 80 || y + 60 <= 20, "stands clear after the turn");
});

test("a long-window NM that is not a big one is a lesser mark and never takes the star", async () => {
  const { keyPlaces, strongestByGroup } = await import("../public/js/mobs.js");
  const places = keyPlaces({ keys: [
    ["hnm", 200, "great_scorpion", "Serket", -267, 283, "H-7", [70, 70], 40000, [75600, 86400]],
    ["hnm", 200, "bat", "Old Two-Wings", 10, 20, "G-8", [52, 52], 8150, [75600, 86400], 1],
    ["hnm", 9, "x", "Lesser A", 0, 0, "", [50, 50], 5000, [75600, 86400], 1],
    ["hnm", 9, "x", "Lesser B", 0, 0, "", [60, 60], 7000, [75600, 86400], 1],
  ] });
  assert.equal(places[0].lesser, undefined);
  assert.equal(places[1].lesser, true);
  const top = strongestByGroup(places);
  assert.equal(top.has(200), false); // one big NM and a lesser one: no star needed
  assert.equal(top.has(9), false); // lesser NMs alone get none
});

test("Voidwalker NMs: the keys carry tier and abyssite, the ladder goes by tier, each abyssite comes from the rung below", async () => {
  const { keyPlaces, voidLadder, voidSource, strongestByGroup, VOID_MAP_TIER, VOID_KI } = await import("../public/js/mobs.js");
  const { abyssiteName } = await import("../public/js/i18n.js");
  const places = keyPlaces({ keys: [
    ["void", 101, "giant_crab", "Krabkatoa", 400, -50, "H-8", [85, 85], 39100, null, 0, [3, "blue", 20]],
    ["void", 101, "crab", "Sunderclaw", 400, -50, "H-8", [80, 80], 4930, null, 0, [1, "clear", 20]],
    ["void", 101, "pugil", "Quagmire Pugil", 400, -50, "H-8", [80, 80], 5200, null, 0, [1, "clear", 20]],
    ["void", 101, "sea_monk", "Yacumama", 400, -50, "H-8", [82, 82], 13500, null, 0, [2, "colorful", 20]],
    ["void", 101, "hydra", "Yilbegan", 400, -50, "H-8", [90, 92], 90000, null, 0, [4, "black", 20]],
    ["void", 102, "dhalmel", "Dawon", 0, 0, "", [85, 85], 24700, null, 0, [3, "grey", 20]],
    ["hnm", 101, "x", "Some HNM", 0, 0, "", [60, 60], 20000, [75600, 86400]],
  ] });
  assert.deepEqual([places[0].tier, places[0].ki, places[0].spots, places[0].lesser], [3, "blue", 20, undefined]);
  const ladder = voidLadder(places, 101);
  assert.deepEqual(ladder.map((p) => p.name), ["Quagmire Pugil", "Sunderclaw", "Yacumama", "Krabkatoa", "Yilbegan"]);
  assert.equal(voidSource(ladder, 1), null); // the clear abyssite is bought
  assert.deepEqual(voidSource(ladder, 3), { ki: "colorful", tier: 2 });
  assert.deepEqual(voidSource(ladder, 4), { ki: "blue", tier: 3 });
  assert.equal(VOID_MAP_TIER, 3);
  // Yilbegan's 90,000 HP never takes the area's star from its HNM
  assert.equal(strongestByGroup(places).has(101), false);
  for (const ki of VOID_KI) assert.ok(abyssiteName(ki, "ja").endsWith("アビサイト"), `${ki}: no Japanese name`);
  const css = readFileSync(new URL("../public/style.css", import.meta.url), "utf8");
  for (const ki of VOID_KI) assert.ok(css.includes(`.vw-${ki} {`), `.vw-${ki} missing from style.css`);
});

test("an NM counts under its own expansion (the World monitor's rule), so Original alone has no Vrtra and its own star", async () => {
  const { keyPlaces, placeExp, strongestByGroup } = await import("../public/js/mobs.js");
  const tomb = { id: 190, exp: "original" };
  const places = keyPlaces({ keys: [
    ["hnm", 190, "wyrm", "Vrtra", 0, 0, "", [80, 80], 200000, [259200, 345600], 0, 0, "cop"],
    ["hnm", 190, "x", "Ancient Ghost", 0, 0, "", [60, 60], 30000, [75600, 86400], 0, 0, "original"],
    ["hnm", 190, "x", "Old Guard", 0, 0, "", [60, 60], 25000, [75600, 86400]], // built before 1.18.0: no expansion
    ["tp", 190, "home", "Home Point #1", 0, 0, ""],
  ] });
  assert.deepEqual(places.map((p) => placeExp(p, tomb)), ["cop", "original", "original", "original"]);
  const shown = (exps) => places.filter((p) => exps.has(placeExp(p, tomb)));
  assert.deepEqual(shown(new Set(["original"])).map((p) => p.name), ["Ancient Ghost", "Old Guard", "Home Point #1"]);
  assert.equal(strongestByGroup(shown(new Set(["original"]))).get(190).name, "Ancient Ghost");
  assert.equal(strongestByGroup(shown(new Set(["original", "cop"]))).get(190).name, "Vrtra");
});

test("the pop NMs of the Abyssea areas are their own kind, drawn as cards and starred like the others", async () => {
  const { keyPlaces, strongestByGroup, BIG_KINDS, KEY_KINDS } = await import("../public/js/mobs.js");
  const keys = [
    ["pop", 215, "x", "Chloris", 0, 0, "", [85, 85], 30000, null],
    ["pop", 215, "x", "Glavoid", 0, 0, "", [85, 85], 40000, null],
    ["pop", 68, "dvergr", "Pandemonium Warden", 206, -140, "M-9", [86, 88], 147000, null],
  ];
  const places = keyPlaces({ keys }, (zone) => zone === 215);
  assert.deepEqual(places.map((p) => p.kind), ["aby", "aby", "pop"]);
  assert.equal(keyPlaces({ keys })[0].kind, "pop"); // without the test, as before
  assert.ok(KEY_KINDS.includes("aby") && BIG_KINDS.has("aby") && !BIG_KINDS.has("home"));
  assert.equal(strongestByGroup(places).get(215).name, "Glavoid");
});

test("(monitor 2.46.0) every family icon in game/fam.json has its picture, and most families have one", async () => {
  const { readFileSync, existsSync } = await import("node:fs");
  const fam = JSON.parse(readFileSync(new URL("../public/game/fam.json", import.meta.url), "utf8")).fam;
  assert.ok(Object.keys(fam).length >= 150, `only ${Object.keys(fam).length} family icons`);
  for (const [k, [file]] of Object.entries(fam)) assert.ok(existsSync(new URL(`../public/game/fam/${file}`, import.meta.url)), `${k}: ${file} missing`);
  assert.equal(fam.skeleton?.[0], "skeleton.webp");
  // (2.48.2) the monsters of the mixed "unclassified" family have pictures of their own
  const mob = JSON.parse(readFileSync(new URL("../public/game/fam.json", import.meta.url), "utf8")).mob;
  assert.ok(Object.keys(mob).length >= 50, `only ${Object.keys(mob).length} own pictures`);
  for (const [k, [file]] of Object.entries(mob)) assert.ok(existsSync(new URL(`../public/game/fam/${file}`, import.meta.url)), `${k}: ${file} missing`);
});

test("(monitor 2.48.0) the library grouped by family: families by their lowest level, entries kept in level order", async () => {
  const { groupByFamily, familyName } = await import("../public/js/mobs.js");
  const list = [
    { name: "Battue Bats", fam: "flock_bat", lo: 1 }, { name: "Ding Bats", fam: "flock_bat", lo: 1 },
    { name: "Mouse Bat", fam: "bat", lo: 2 }, { name: "Carrion Crow", fam: "bird", lo: 3 },
    { name: "Wind Bats", fam: "flock_bat", lo: 3 }, { name: "Tococo", fam: "bird", lo: 4 },
  ];
  const g = groupByFamily(list);
  assert.deepEqual(g.map((x) => x.fam), ["flock_bat", "bat", "bird"]);
  assert.deepEqual(g[0].list.map((e) => e.name), ["Battue Bats", "Ding Bats", "Wind Bats"]);
  assert.deepEqual(g[2].list.map((e) => e.name), ["Carrion Crow", "Tococo"]);
  assert.equal(familyName("flock_bat"), "Flock Bat");
  assert.equal(familyName("cactaur"), "Cactuar");
});
