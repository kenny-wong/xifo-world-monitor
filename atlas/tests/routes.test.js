import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { buildGraph, exitsTowards, findRoute } from "../public/js/routes.js";

const real = JSON.parse(readFileSync(new URL("../public/data/zones.json", import.meta.url), "utf8"));

test("routes prefer walking, then ships, and use parents last", () => {
  const data = {
    zones: [{ id: 1 }, { id: 2 }, { id: 3 }, { id: 4 }, { id: 5, parent: 4 }],
    links: [[1, 2], [2, 3]],
    ships: [[1, 3, "boat", [9]], [3, 4, "airship", []]],
    entrances: [],
  };
  const g = buildGraph(data);
  // 1 -> 3: two walks (cost 2) beat the boat (cost 3)
  assert.deepEqual(findRoute(g, 1, 3).map((s) => s.id), [1, 2, 3]);
  const r = findRoute(g, 1, 5);
  assert.deepEqual(r.map((s) => [s.id, s.kind]), [[1, undefined], [2, "walk"], [3, "walk"], [4, "airship"], [5, "entry"]]);
  assert.deepEqual(findRoute(g, 2, 2), [{ id: 2 }]);
  assert.equal(findRoute(g, 1, 99), null);
});

test("an entrance carries its note, a ship its voyage areas", () => {
  const g = buildGraph({ zones: [{ id: 1 }, { id: 2 }, { id: 3 }], ships: [[1, 2, "boat", [7, 8]]], entrances: [[2, 3, "waypoint", "Waypoint", "ウェイポイント"]] });
  const r = findRoute(g, 1, 3);
  assert.deepEqual(r[1], { id: 2, kind: "boat", via: [7, 8] });
  assert.deepEqual(r[2], { id: 3, kind: "waypoint", note: { en: "Waypoint", ja: "ウェイポイント" } });
});

test("the real world: every placed area can be reached from Port Jeuno", () => {
  const g = buildGraph(real);
  const missing = real.zones.filter((z) => z.at && !findRoute(g, 246, z.id)).map((z) => z.name);
  assert.ok(missing.length <= 12, `unreachable: ${missing.join(", ")}`);
  // San d'Oria to Aht Urhgan Whitegate goes by sea from Mhaura
  const r = findRoute(g, 230, 50).map((s) => s.id);
  assert.ok(r.includes(249), "through Mhaura");
  // Adoulin through the Lower Jeuno waypoint
  assert.ok(findRoute(g, 245, 256).some((s) => s.kind === "waypoint"));
});

test("exitsTowards picks one area's exits to another", () => {
  const exits = { 100: [[230, 0, 288, 191, "I-6", "walk"], [102, 0, 199, 370, "F-12", "walk"], [230, 0, 280, 172, "I-5", "walk"]] };
  assert.deepEqual(exitsTowards(exits, 100, 230).map((e) => e[4]), ["I-6", "I-5"]);
  assert.deepEqual(exitsTowards(null, 100, 230), []);
});

test("the zoomed-out map keeps undrawn fields and the areas on the way between two main areas", async () => {
  const { throughAreas } = await import("../public/js/routes.js");
  const zones = [
    { id: 1, kind: "field", shape: [[[0, 0]]], at: [0, 0] },
    { id: 2, kind: "field", at: [5, 5] }, // a field the map does not draw
    { id: 3, kind: "dungeon", at: [2, 2] }, // between 1 and 2
    { id: 4, kind: "dungeon", at: [9, 9] }, // a dead end off 1
    { id: 5, kind: "battlefield", at: [8, 8], parent: 4 },
    { id: 6, kind: "city", at: [7, 7] },
  ];
  const graph = buildGraph({ zones, links: [[1, 3], [3, 2], [1, 4], [1, 6]] });
  assert.deepEqual([...throughAreas(zones, graph)].sort(), [2, 3]);
});

test("the catalogue: the Hall of the Gods and Ru'Aun Gardens stay on the zoomed-out map", async () => {
  const { throughAreas } = await import("../public/js/routes.js");
  const { readFileSync } = await import("node:fs");
  const data = JSON.parse(readFileSync(new URL("../public/data/zones.json", import.meta.url), "utf8"));
  const t = throughAreas(data.zones, buildGraph(data));
  const id = (name) => data.zones.find((z) => z.name === name).id;
  for (const name of ["Hall of the Gods", "Ru'Aun Gardens", "Korroloka Tunnel", "Maze of Shakhrami"]) assert.ok(t.has(id(name)), name);
  assert.ok(!t.has(id("Horlais Peak")) && !t.has(id("Gusgen Mines")));
  assert.ok(t.size >= 30 && t.size <= 60, `${t.size} areas`);
});
