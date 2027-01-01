import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { SHELVES, SHELF, shelfOf, catalogue, shelfCounts, filterItems, whereItDrops, areaDrops, jobBit, isGear, JOBS } from "../public/js/drops.js";
import { jobsText } from "../public/js/items.js";

const DATA = new URL("../public/game/drops.json", import.meta.url);
const MOBS = new URL("../public/game/mobs.json", import.meta.url);

test("items go on the shelf of what they are for", () => {
  assert.deepEqual(shelfOf("bronze_sword", { c: 3, t: 7, w: 3, s: 3 }), ["weapon", "sword"]);
  assert.deepEqual(shelfOf("bomb_arm", { c: 15, t: 7, w: 27, s: 8 }), ["weapon", "throw"]);
  assert.deepEqual(shelfOf("beetle_jaw", { c: 42, t: 1 }), ["craft", "bone"]);
  // gear that can't be sold has no auction category: its slot or weapon skill
  assert.deepEqual(shelfOf("abyss_cuirass", { t: 6, f: 3, s: 32 }), ["armour", "body"]);
  assert.deepEqual(shelfOf("relic_bow", { t: 7, w: 25, s: 4 }), ["weapon", "ranged"]);
  assert.deepEqual(shelfOf("ito", { t: 7, w: 10, s: 1 }), ["weapon", "gkatana"]);
  assert.deepEqual(shelfOf("some_ring", { t: 6, s: 24576 }), ["acc", "ring"]);
  // no category: by the name, then by what it is used for
  assert.deepEqual(shelfOf("lancers_seal_head", { t: 1, f: 14 }), ["token", "aseal"]);
  assert.deepEqual(shelfOf("wyrmal_abjuration_head", { t: 1 }), ["token", "abj"]);
  assert.deepEqual(shelfOf("gusgen_chest_key", { t: 1 }), ["pop", "key"]);
  assert.deepEqual(shelfOf("air_tank", { t: 1, u: [["pop", "Bugbear Matman", 12, "Moblin Showman"]] }), ["pop", "pop"]);
  assert.deepEqual(shelfOf("odd_thing", { c: 46, u: [["quest", "A quest", "Jeuno"]] }), ["pop", "quest"]);
  assert.deepEqual(shelfOf("odd_thing", { c: 46 }), ["other", "misc"]);
  assert.deepEqual(shelfOf("odd_thing", {}), ["other", "misc"]);
});

test("every shelf and section has both languages and a unique key", () => {
  const keys = new Set();
  for (const s of SHELVES) {
    assert.ok(s.en && s.ja, s.key);
    for (const [k, en, ja] of s.subs) {
      assert.ok(en && ja, `${s.key}/${k}`);
      assert.ok(!keys.has(`${s.key}/${k}`));
      keys.add(`${s.key}/${k}`);
    }
  }
  assert.equal(SHELF.get("weapon").en, "Weapons");
  assert.ok(isGear("acc") && !isGear("craft"));
});

const sample = {
  items: {
    bronze_sword: ["Bronze Sword", "ブロンズソード", { c: 3, t: 7, w: 3, s: 3, lv: 1, j: jobBit("war") | jobBit("pld") }],
    mythril_sword: ["Mythril Sword", "ミスリルソード", { c: 3, t: 7, w: 3, s: 3, lv: 40, j: jobBit("war") }],
    beetle_jaw: ["Beetle Jaw", "甲虫のアゴ", { c: 42, t: 1 }],
    never: ["Never Dropped", null, { c: 42 }],
  },
  drops: {
    bronze_sword: [[100, "Goblin Thug", 50], [101, "Goblin Thug", 10]],
    mythril_sword: [[200, "Orc", 10]],
    beetle_jaw: [[104, "Panzer Percival", 1000], [104, "Stag Beetle", 50], [190, "Blazer Beetle", 240], [190, "Helm Beetle", 240]],
  },
};

test("the catalogue, its counts and the item list's filters", () => {
  const list = catalogue(sample);
  const c = shelfCounts(list);
  assert.equal(c.get("weapon"), 2);
  assert.equal(c.get("weapon/sword"), 2);
  assert.equal(c.get("craft/bone"), 1); // never dropped: not counted
  const keys = (o) => filterItems(list, o).map((x) => x.key);
  assert.deepEqual(keys({ shelf: "weapon" }), ["bronze_sword", "mythril_sword"]); // most monsters first
  assert.deepEqual(keys({ shelf: "weapon", order: "level" }), ["bronze_sword", "mythril_sword"]);
  assert.deepEqual(keys({ shelf: "weapon", job: "PLD" }), ["bronze_sword"]);
  assert.deepEqual(keys({ shelf: "weapon", lo: 30 }), ["mythril_sword"]);
  assert.deepEqual(keys({ query: "甲虫" }), ["beetle_jaw"]);
  assert.deepEqual(keys({ query: "beetle j" }), ["beetle_jaw"]);
  assert.deepEqual(keys({ query: "never" }), []); // drops nowhere
  // an expansion switched off takes its areas' drops away
  assert.deepEqual(filterItems(catalogue(sample, new Set([100, 104])), { shelf: "weapon" }).map((x) => x.key), ["bronze_sword"]);
});

test("the job filter has all 22 jobs, in the order of the job bits", () => {
  assert.equal(JOBS.length, 22);
  JOBS.forEach((job, k) => {
    assert.equal(jobBit(job), 1 << k);
    assert.equal(jobsText(1 << k), job); // the same names as the item box
  });
});

test("where an item drops: best place first, with Treasure Hunter", () => {
  const w = whereItDrops(sample.drops.beetle_jaw);
  assert.deepEqual(w.map((a) => a.zone), [104, 190]);
  assert.equal(w[0].best, 100);
  assert.deepEqual(w[0].rows.map((r) => [r.name, r.chance]), [["Panzer Percival", 100], ["Stag Beetle", 5]]);
  // the same best chance: more monsters first
  const tie = whereItDrops([[1, "A", 240], [2, "B", 240], [2, "C", 10]]);
  assert.deepEqual(tie.map((a) => a.zone), [2, 1]);
  // TH4 lifts a 5% drop to its bracket's 8%
  assert.equal(whereItDrops(sample.drops.beetle_jaw, 4)[0].rows[1].chance, 8);
});

test("an area's drops, by shelf", () => {
  const g = areaDrops(catalogue(sample), 104);
  assert.deepEqual(g.map((x) => x.shelf.key), ["craft"]);
  assert.deepEqual(g[0].items.map((x) => [x.it.key, x.best, x.mobs]), [["beetle_jaw", 1000, ["Panzer Percival", "Stag Beetle"]]]);
  assert.deepEqual(areaDrops(catalogue(sample), 999), []);
});

test("drops.json: every monster is one the library lists, every item named and on a shelf", { skip: !existsSync(DATA) }, () => {
  const data = JSON.parse(readFileSync(DATA, "utf8"));
  const mobs = JSON.parse(readFileSync(MOBS, "utf8"));
  const inLibrary = new Set();
  for (const [z, v] of Object.entries(mobs.zones)) for (const r of v.m || []) inLibrary.add(`${z}|${r[0]}`);
  let rows = 0;
  for (const [key, list] of Object.entries(data.drops)) {
    assert.ok(data.items[key]?.[0], `${key} has no name`);
    for (const [zone, name, rate] of list) {
      rows += 1;
      assert.ok(inLibrary.has(`${zone}|${name}`), `${key}: ${name} in ${zone} is not in the monster library`);
      assert.ok(rate > 0 && rate <= 1000, `${key}: rate ${rate}`);
    }
  }
  assert.ok(rows > 10000, `only ${rows} drop rows`);
  const shelves = new Set(SHELVES.flatMap((s) => s.subs.map(([k]) => `${s.key}/${k}`)));
  for (const it of catalogue(data)) assert.ok(shelves.has(`${it.shelf}/${it.sub}`), `${it.key} -> ${it.shelf}/${it.sub}`);
});
