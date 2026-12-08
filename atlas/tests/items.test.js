import test from "node:test";
import assert from "node:assert/strict";
import { atLeastOnce, dropChance, dropRows, mergeDrops, mergeSets, chancesText, dropsHtml, gearText, iconHtml, isKey, itemTipHtml, jobsText, pct, slotText, typeText, usesLines } from "../public/js/items.js";

const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

// King Behemoth's drops as points/127.json holds them (rates per mille, a group's shares)
const items = {
  behemoth_hide: ["Behemoth Hide", "ベヒーモスの毛皮", { id: 860, c: 41, t: 1, st: 12, g: 750, de: "The greasy hide of a behemoth.", dj: "てらてらしたベヒーモスの毛皮。", ic: 1 }],
  pixie_earring: ["Pixie Earring", "ピクシーピアス", { id: 13405, t: 6, f: 3, lv: 40, j: 0xfffff, s: 6144, de: "HP+5 MP+5", ic: 1 }],
  defending_ring: ["Defending Ring", "デフェンダーリング", { id: 15834, t: 6, f: 3, lv: 70, j: 0x3fffff, s: 24576, ic: 1 }],
  a_loutrance: ["A l'Outrance", "ア・ルートランス", { id: 18041, t: 7, w: 7, f: 15, lv: 62, j: 385, s: 1, de: "DMG:76 Delay:480", ic: 1 }],
  behemoth_tongue: ["Behemoth Tongue", "ベヒーモスの舌", { id: 1527, t: 1, f: 15, u: [["trade", "a door", "Lower Jeuno"]] }],
};
const drops = [["behemoth_hide", 1000], ["behemoth_tongue", 240], [null, 1000, [["pixie_earring", 95], ["defending_ring", 5]]], ["a_loutrance", 50]];

test("dropChance: zone data rate per mille, Treasure Hunter brackets as the server", () => {
  assert.equal(dropChance(1000), 100);
  assert.equal(dropChance(1000, 4), 100);
  assert.equal(dropChance(0, 4), 0);
  assert.equal(dropChance(240), 24);
  assert.equal(dropChance(240, 1), 48); // bracket 2400 -> TH1 4800
  assert.equal(dropChance(150, 2), 40); // bracket 1500 -> TH2 4000
  assert.equal(dropChance(5), 0.5);
  assert.equal(dropChance(5, 4), 1.4); // bracket 50 -> TH4 140
  assert.equal(pct(100), "100%");
  assert.equal(pct(2.5), "2.5%");
  assert.equal(pct(0.24), "0.24%");
});

test("dropRows: key drops first, a group as a head row and its items with their share", () => {
  const rows = dropRows(drops, items);
  assert.deepEqual(rows.map((r) => (r.group ? "group" : r.key)), ["group", "pixie_earring", "defending_ring", "behemoth_tongue", "a_loutrance", "behemoth_hide"]);
  assert.equal(rows[0].chance, 100);
  assert.equal(rows[1].chance, 95);
  assert.equal(rows[2].chance, 5);
  assert.equal(rows[2].groupChance, 100);
  assert.ok(rows[1].sub && !rows[4].sub);
  assert.deepEqual(rows[3].th, [48, 56, 60, 64]);
  assert.ok(isKey(items.behemoth_tongue[2]), "a Rare item is a key drop");
  assert.ok(!isKey(items.behemoth_hide[2]));
  assert.deepEqual(dropRows(null, items), []);
});

test("type, gear, jobs and slot words in both languages", () => {
  assert.equal(typeText(items.a_loutrance[2]), "Weapon · Scythe");
  assert.equal(typeText(items.a_loutrance[2], "ja"), "武器 · 両手鎌");
  assert.equal(typeText(items.pixie_earring[2]), "Armour · Earring");
  assert.equal(typeText(items.behemoth_hide[2]), "Leathercraft material");
  assert.equal(typeText(items.behemoth_tongue[2]), "Item");
  assert.equal(typeText({ t: 5 }, "ja"), "使用アイテム");
  assert.equal(jobsText(385), "WAR / DRK / BST"); // bits 0, 7, 8
  assert.equal(jobsText(385, "ja"), "戦暗獣");
  assert.equal(jobsText(0xfffff), "All jobs");
  assert.equal(jobsText(0x3fffff, "ja"), "全ジョブ");
  assert.equal(slotText(24576, "ja"), "指");
  assert.equal(gearText(items.a_loutrance[2]), "Lv 62 · WAR / DRK / BST");
  assert.equal(gearText(items.behemoth_hide[2]), "");
});

test("usesLines: one line per NPC with its areas, pops name the NM and its area", () => {
  const lines = usesLines([["trade", "Relic", "Dynamis - Bastok"], ["trade", "Relic", "Dynamis - Jeuno"], ["pop", "King_Arthro", 2, "???"], ["quest", "Your Crystal Ball", "Jeuno"]],
    "en", esc, (z) => (z === 2 ? "Carpenters' Landing" : ""));
  assert.equal(lines.length, 3);
  assert.match(lines[0].html, /to Relic in 2 areas/);
  assert.match(lines[1].html, /<b>King Arthro<\/b> at \?\?\? \(Carpenters&#39;|<b>King Arthro<\/b> at \?\?\? \(Carpenters' Landing\)/);
  assert.equal(lines[2].k, "quest");
});

test("dropsHtml and itemTipHtml: icons, names, Rare / Ex, description, uses, chance with TH", () => {
  const rows = dropRows(drops, items);
  const html = dropsHtml(rows, items, "en", esc);
  assert.match(html, /<img class="iicon" src="game\/items\/13405\.png"/);
  assert.match(html, /One of these/);
  assert.match(html, /data-di="1"/);
  assert.match(html, /class="drop key" tabindex="0" data-di="3"/);
  assert.ok(!/data-di="0"/.test(html), "a group's head row has no box");
  assert.match(iconHtml(items.behemoth_tongue[2]), /iicon-none/);
  const tip = itemTipHtml(rows.find((r) => r.key === "behemoth_hide"), items, "en", esc);
  assert.match(tip, /Behemoth Hide/);
  assert.match(tip, /ベヒーモスの毛皮/);
  assert.match(tip, /Leathercraft material/);
  assert.match(tip, /The greasy hide of a behemoth\./);
  assert.match(tip, /Stacks to 12/);
  assert.match(tip, /Shops buy it for 750 gil/);
  assert.match(tip, /Chance a kill drops it: 100%/);
  assert.ok(!/Treasure Hunter/.test(tip), "no TH line when every TH chance is the same");
  const tongue = itemTipHtml(rows.find((r) => r.key === "behemoth_tongue"), items, "ja", esc);
  assert.match(tongue, /トレジャーハンター：TH1 48%, TH2 56%, TH3 60%, TH4 64%/);
  assert.match(tongue, /a door/);
  const ring = itemTipHtml(rows.find((r) => r.key === "defending_ring"), items, "en", esc);
  assert.match(ring, /share of the group's 100%/);
  assert.match(ring, /Lv 70 · All jobs/);
});

test("the same drop listed twice is one row rolled twice (Kirin's two identical groups)", () => {
  const g = [null, 150, [["square_of_shining_cloth", 40], ["damascus_ingot", 30], ["orichalcum_ingot", 30]]];
  const kirin = [["kirins_pole", 150], g, JSON.parse(JSON.stringify(g)), ["kirins_pole", 100]];
  assert.deepEqual(mergeDrops(kirin).map((e) => e.n), [1, 2, 1]);
  const rows = dropRows(kirin, {});
  assert.equal(rows.filter((r) => r.group).length, 1);
  assert.equal(rows.find((r) => r.group).rolls, 2);
  const pole = rows.filter((r) => r.key === "kirins_pole");
  assert.equal(pole.length, 1, "the same item at another rate joins its block");
  assert.deepEqual(pole[0].chances, [15, 10]);
  assert.ok(Math.abs(atLeastOnce(15, 2) - 27.75) < 1e-9);
  assert.equal(atLeastOnce(15, 1), 15);
  const html = dropsHtml(rows, {}, "en", esc);
  assert.match(html, /One of these <span class="drop-rolls" title="rolled 2 times a kill">×2<\/span>/);
  const tip = itemTipHtml(rows.find((r) => r.key === "damascus_ingot"), {}, "en", esc);
  assert.match(tip, /Rolled 2 times a kill: 4\.5% each, so at least one 8\.8%/);
});

test("the same set at two rates is one block with both chances (King Behemoth's Abjurations, user 2026-12-08)", () => {
  const abj = [["wyrmal_abjuration_head", 25], ["aquarian_abjuration_feet", 25], ["earthen_abjuration_legs", 25], ["martial_abjuration_legs", 25]];
  const kb = [["behemoth_hide", 1000], [null, 1000, abj], [null, 1000, [["pixie_earring", 50], ["defending_ring", 50]]], ["behemoth_hide", 150], [null, 100, abj]];
  assert.deepEqual(mergeSets(kb).map((e) => e.rates), [[1000, 150], [1000, 100], [1000]]);
  const rows = dropRows(kb, {});
  const heads = rows.filter((r) => r.group);
  assert.equal(heads.length, 2);
  assert.deepEqual(heads[0].chances, [100, 10]);
  assert.equal(chancesText([100, 10]), "100% + 10%");
  assert.equal(chancesText([4.5, 4.5]), "4.5%");
  const html = dropsHtml(rows, {}, "en", esc);
  assert.match(html, /One of these <span class="drop-rolls"[^>]*>×2<\/span><\/span><span class="drop-pct">100% \+ 10%</);
  assert.match(html, /<span class="drop-pct">25% \+ 2\.5%</);
  const tip = itemTipHtml(rows.find((r) => r.key === "earthen_abjuration_legs"), {}, "en", esc);
  assert.match(tip, /Chance a kill drops it: 25% \+ 2\.5%/);
  assert.match(tip, /share of the group's 100% \+ 10%/);
  assert.match(tip, /Rolled 2 times a kill: 25%, 2\.5%, so at least one 27%/);
  const hide = itemTipHtml(rows.find((r) => r.key === "behemoth_hide"), {}, "en", esc);
  assert.match(hide, /TH1 100% \+ 30%/, "Treasure Hunter raises the low roll");
  assert.ok(Math.abs(atLeastOnce([25, 2.5]) - 26.875) < 1e-9);
});
