import { test } from "node:test";
import assert from "node:assert/strict";
import {
  EXPANSIONS, EXP_KEYS, bbox, centroid, containsPoint, countByExpansion, filterZones, fold,
  groupByExpansion, matchScore, ringsToPath, timelineIndex, upTo,
} from "../public/js/catalog.js";

const zones = [
  { id: 1, name: "Pso'Xja", exp: "cop", region: "Valdeaunia" },
  { id: 2, name: "Xarcabard", exp: "original", region: "Valdeaunia" },
  { id: 3, name: "Western Altepa Desert", exp: "zilart", region: "Kuzotz" },
  { id: 4, name: "Eastern Altepa Desert", exp: "zilart", region: "Kuzotz" },
  { id: 5, name: "Abyssea - Altepa", exp: "abyssea", region: "Abyssea" },
];

test("expansions are in release order with unique keys and colours", () => {
  assert.equal(new Set(EXP_KEYS).size, EXPANSIONS.length);
  assert.equal(new Set(EXPANSIONS.map((e) => e.color)).size, EXPANSIONS.length);
  const years = EXPANSIONS.map((e) => Number(e.year));
  assert.deepEqual(years, [...years].sort((a, b) => a - b));
});

test("fold ignores case, apostrophes and accents", () => {
  assert.equal(fold("Pso'Xja"), "psoxja");
  assert.equal(fold("Forêt de Hennetiel"), "foret de hennetiel");
  assert.equal(fold("  Ru’Aun   Gardens "), "ruaun gardens");
});

test("search ranks exact and prefix matches first", () => {
  assert.equal(matchScore(zones[0], "psoxja"), 100);
  assert.ok(matchScore(zones[2], "west") > matchScore(zones[2], "altepa"));
  assert.ok(matchScore(zones[2], "altepa") > matchScore(zones[2], "kuzotz"));
  assert.equal(matchScore(zones[1], "zzz"), 0);
  const found = filterZones(zones, { query: "altepa" }).map((z) => z.id);
  assert.deepEqual(found.slice(0, 3).sort(), [3, 4, 5].sort());
  assert.deepEqual(filterZones(zones, { query: "west" }).map((z) => z.id), [3]);
});

test("filterZones applies the expansion filter", () => {
  const got = filterZones(zones, { exps: new Set(["zilart"]) }).map((z) => z.name);
  assert.deepEqual(got, ["Eastern Altepa Desert", "Western Altepa Desert"]);
  assert.equal(filterZones(zones, { exps: new Set() }).length, 0);
});

test("counts and groups follow the expansion order", () => {
  const c = countByExpansion(zones);
  assert.equal(c.zilart, 2);
  assert.equal(c.soa, 0);
  assert.deepEqual([...groupByExpansion(zones).keys()], EXP_KEYS);
});

test("the timeline is cumulative", () => {
  assert.deepEqual([...upTo(0)], ["original"]);
  assert.deepEqual([...upTo(2)], ["original", "zilart", "cop"]);
  assert.equal(upTo(99).size, EXP_KEYS.length);
  assert.equal(timelineIndex(upTo(3)), 3);
  assert.equal(timelineIndex(new Set(["zilart"])), -1);
  assert.equal(timelineIndex(new Set()), -1);
});

test("geometry helpers", () => {
  const sq = [[[0, 0], [10, 0], [10, 10], [0, 10]]];
  assert.deepEqual(bbox(sq), { x: 0, y: 0, w: 10, h: 10 });
  const c = centroid(sq);
  assert.ok(Math.abs(c.x - 5) < 1e-9 && Math.abs(c.y - 5) < 1e-9);
  const two = [[[0, 0], [2, 0], [2, 2], [0, 2]], [[100, 100], [140, 100], [140, 140], [100, 140]]];
  const c2 = centroid(two);
  assert.ok(Math.abs(c2.x - 120) < 1e-9); // the largest ring wins
  assert.ok(containsPoint(sq, 5, 5));
  assert.ok(!containsPoint(sq, 15, 5));
  assert.equal(ringsToPath(sq), "M0 0L10 0L10 10L0 10Z");
});

test("the map opens on the world as of Aht Urhgan", async () => {
  const { START_STEP } = await import("../public/js/catalog.js");
  assert.equal(EXPANSIONS[START_STEP].key, "toau");
  assert.deepEqual([...upTo(START_STEP)], ["original", "zilart", "cop", "toau"]);
});
