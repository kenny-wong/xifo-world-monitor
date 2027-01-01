// The ways between an area's own maps (public/game/ways.json, tools/extract_ways.py): marks, lists and data.
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { joinWarps, mapLists, placesOn, wayEnds } from "../public/js/points.js";
import { t } from "../public/js/i18n.js";

const rows = [["walk", [1, 10, 20, "A-1"], [2, 30, 40, "B-1"]], ["drop", [2, 50, 60, "B-2"], [1, 70, 80, "C-2"]]];

test("a way can be taken from both its ends, a jump down only from the top", () => {
  const ways = wayEnds(rows);
  assert.deepEqual(ways.map((w) => [w.kind, w.at[0], w.to[0]]), [["walk", 1, 2], ["walk", 2, 1], ["drop", 2, 1]]);
  assert.deepEqual(wayEnds(undefined), []);
  const d = { ways };
  assert.deepEqual(placesOn(d, 1, { way: true }), [{ kind: "way", i: 0, x: 10, y: 20, grid: "A-1" }]);
  assert.deepEqual(placesOn(d, 2, { way: true }).map((p) => p.i), [1, 2]);
  assert.deepEqual(placesOn(d, 1, { exit: true }), []);
  assert.deepEqual(mapLists(d, 2).way.map((r) => [r.i, r.here]), [[1, true], [2, true], [0, false]]);
});

test("teleporters join the exits and ways, and lead one way", () => {
  const exits = { 1: [[5, 1, 10, 10, "A-1", "walk"]] }, ways = { 1: [rows[0]] };
  const warps = { 1: { exits: [[6, 1, 50, 50, "B-2", "warp", null]] }, 2: { ways: [["warp", [1, 9, 9, "A-1"], [3]]] } };
  const [e, w] = joinWarps(exits, ways, warps);
  assert.deepEqual(e[1].map((r) => r[0]), [5, 6]);
  assert.equal(exits[1].length, 1); // the lists given stay as they are
  assert.deepEqual(wayEnds(w[2]), [{ kind: "warp", at: [1, 9, 9, "A-1"], to: [3] }]);
  assert.equal(w[1].length, 1);
  assert.deepEqual(joinWarps(null, null, null), [{}, {}]);
});

const file = (n) => new URL(`../public/game/${n}`, import.meta.url);
test("every way joins two maps the area has, at places on them, and has its words", { skip: !existsSync(file("ways.json")) }, () => {
  const maps = JSON.parse(readFileSync(file("maps.json"), "utf8")), all = JSON.parse(readFileSync(file("ways.json"), "utf8"));
  assert.ok(Object.keys(all).length > 50);
  for (const [zone, list] of Object.entries(all)) {
    const floors = new Set(maps[zone].map((m) => m.map));
    for (const [kind, a, b] of list) {
      assert.ok(floors.has(a[0]) && floors.has(b[0]) && a[0] !== b[0], `${zone}: ${a} ${b}`);
      for (const p of [a, b]) assert.ok(p[1] > 0 && p[1] < 512 && p[2] > 0 && p[2] < 512, `${zone}: ${p}`);
      for (const lang of ["en", "ja"]) assert.match(t(`wayTo_${kind}`, lang, { m: "Map 2" }), /Map 2/, kind);
    }
  }
  // Palborough Mines: two stairs between Map 1 and Map 2, one from 2 to 3, and the lift between 1 and 3
  assert.deepEqual(all[143].map(([k, a, b]) => `${k} ${a[0]}-${b[0]}`).sort(), ["lift 1-3", "walk 1-2", "walk 1-2", "walk 2-3"]);
});

test("every teleporter stands on a map the area has and leads to one, and has its words", { skip: !existsSync(file("warps.json")) }, () => {
  const maps = JSON.parse(readFileSync(file("maps.json"), "utf8")), all = JSON.parse(readFileSync(file("warps.json"), "utf8"));
  const on = (zone, [map, x, y]) => maps[zone]?.some((m) => m.map === map) && (x == null || (x >= 0 && x < 512 && y >= 0 && y < 512));
  for (const [zone, { exits = [], ways = [] }] of Object.entries(all)) {
    for (const e of exits) {
      assert.ok(e[0] !== Number(zone) && on(zone, e.slice(1, 4)), `${zone}: ${e}`);
      assert.ok(e[6] === null || on(e[0], e[6]), `${zone}: ${e}`);
    }
    for (const [kind, a, b] of ways) {
      assert.ok(on(zone, a) && a.length === 4 && on(zone, b) && a[0] !== b[0], `${zone}: ${a} ${b}`);
      for (const lang of ["en", "ja"]) assert.match(t(`wayTo_${kind}`, lang, { m: "Map 2" }), /Map 2/, kind);
    }
  }
  // Delkfutt's Tower: three porters from the fourth floor down and two up to it, and those between the floors
  const to = (zone, map, area) => all[zone].exits.filter((e) => e[0] === area && e[1] === map).length;
  assert.deepEqual([to(157, 4, 184), to(184, 3, 157), to(157, 9, 158), to(158, 1, 157)], [3, 2, 1, 1]);
  assert.deepEqual(all[157].ways.map(([, a, b]) => `${a[0]}-${b[0]}`).sort(), ["6-7", "6-7", "6-7", "7-6", "7-6", "7-6", "7-6"]);
});
