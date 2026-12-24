// where to hunt (hunt.js), and the map grouped by it (site.js EXTRA_GROUPS)
import { test } from "node:test";
import assert from "node:assert/strict";
import { CONS, HUNT_COLORS, baseExp, conOf, huntArea, huntBand, rankHunting } from "../public/js/hunt.js";
import { FLAG, expandMobs } from "../public/js/mobs.js";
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
