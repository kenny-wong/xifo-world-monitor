// The teleporters, portals, ladders and doors a route may use (rides.js, travel.js, game/rides.json).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { STRINGS } from "../public/js/i18n.js";
import { NOTE_TIMES, RIDE_TIMES, readRides } from "../public/js/rides.js";
import { buildGraph } from "../public/js/routes.js";
import { planRoutes, zonesThrough } from "../public/js/travel.js";
import { readWalk } from "../public/js/walk.js";

const bytes = (p) => readFileSync(new URL(p, import.meta.url));
const read = (p) => JSON.parse(bytes(p).toString("utf8"));

// area 1 - 2 by a zone line; 3 is a tower of 1 whose way in is not known (a guess), but 2 has a teleporter to it
const zone = (id, gates, more = {}) => ({ id, kind: "dungeon", exp: "original", gates, ...more });
const data = {
  zones: [zone(1, [[2, 500, 0, "walk", -500, 0]]), zone(2, [[1, -500, 0, "walk", 500, 0]]), zone(3, [], { parent: 1 })],
  links: [[1, 2]], ships: [], entrances: [],
};
const zones = new Map(data.zones.map((z) => [z.id, z]));
const graph = buildGraph(data);
const at = (x, map = 0, grid = "H-8") => [x, 0, 0, map, grid];
const raw = {
  2: [{ at: at(0), to: 3, land: at(-100, 4, "F-6"), kind: "warp" }],
  3: [{ at: at(-110), to: 2, land: at(10), kind: "warp" }, { at: at(0), to: 3, land: at(900), kind: "lift", need: "delkfutt" }],
};
const rides = readRides(raw, zones, graph);
const ask = (to, more = {}) => planRoutes({ zones, graph, points: [], can: {}, from: { zone: 1, x: 0, z: 0 }, to, rides, ...more });

test("a teleporter takes the place of the guess that leads into an area", () => {
  assert.deepEqual([...rides.known], [3]);
  const [r] = ask({ zone: 3, x: 0, z: 0 });
  assert.deepEqual(r.legs.map((l) => l.type), ["walk", "ride", "walk"]);
  const ride = r.legs[1];
  assert.deepEqual([ride.way, ride.from.zone, ride.to.zone, ride.land], ["warp", 2, 3, { map: 4, grid: "F-6" }]);
  assert.deepEqual(zonesThrough(r.legs), [2, 3]);
  const [guess] = ask({ zone: 3, x: 0, z: 0 }, { rides: undefined });
  assert.equal(guess.legs[1].way, "entry", "without the file it is the guess as before");
});

test("one that asks for a key item is taken with it, else only when nothing else gets there, and said", () => {
  const to = { zone: 3, x: 900, z: 0 };
  const has = ask(to, { can: { keys: { delkfutt: true } } })[0];
  assert.deepEqual(has.legs.map((l) => l.way).filter(Boolean), ["warp", "lift"]);
  assert.deepEqual(has.needs, []);
  assert.ok(ask(to)[0].legs.every((l) => l.way !== "lift"), "on foot without the key");
  const apart = { yalms: (z, a, b) => (z === 3 && (a.x > 500) !== (b.x > 500) ? Infinity : Math.abs(a.x - b.x)) };
  const without = ask(to, { walk: apart })[0];
  assert.deepEqual([without.needs, without.legs.at(-1).way], [["delkfutt"], "lift"]);
});

test("a teleporter on the way makes no other route of it", () => {
  assert.equal(ask({ zone: 3, x: 0, z: 0 }).length, 1);
});

test("where the ground has no way, one stretch is guessed, not the whole trip", () => {
  const cut = { yalms: (z, a, b) => (z === 1 || (z === 3 && Math.abs(a.x - b.x) > 200) ? Infinity : Math.abs(a.x - b.x)) };
  const r = ask({ zone: 3, x: 900, z: 0 }, { walk: cut, can: { keys: { delkfutt: true } } })[0];
  assert.deepEqual(r.legs.map((l) => !!l.blind), [true, false, false, false]);
});

// ----- the game's own -----
const world = read("../public/data/zones.json"), all = read("../public/game/rides.json");
const areas = new Map(world.zones.map((z) => [z.id, z])), ways = buildGraph(world);
const real = readRides(all, areas, ways);

test("every row of rides.json is complete, and its kind, note and need have words", () => {
  const rows = Object.values(all).flat();
  assert.ok(rows.length > 400);
  for (const r of rows) {
    for (const p of [r.at, r.land]) assert.ok(p.length === 5 && Number.isFinite(p[0]) && Number.isFinite(p[2]), JSON.stringify(r));
    assert.ok(RIDE_TIMES[r.kind] && STRINGS[`ride_${r.kind}`], r.kind);
    if (r.need) assert.ok(STRINGS[`tripNeed_${r.need}`], r.need);
    if (r.note) assert.ok(r.note in NOTE_TIMES && STRINGS[`rideNote_${r.note}`], r.note);
  }
});

test("the real world: up Delkfutt's Tower, over Ru'Aun's isles, to the Throne Room", () => {
  const file = gunzipSync(bytes("../public/game/walk.bin.gz"));
  const walk = readWalk(file.buffer.slice(file.byteOffset, file.byteOffset + file.length));
  const go = (from, to) => planRoutes({ zones: areas, graph: ways, points: [], can: {}, from, to, walk, rides: real })[0];
  const sure = (r) => r.legs.every((l) => !l.blind && l.way !== "entry");
  const tower = go({ zone: 126, x: 0, z: 0 }, { zone: 158, x: -300, y: -144, z: 40 });
  assert.ok(sure(tower));
  assert.deepEqual(zonesThrough(tower.legs), [184, 157, 158]);
  const isle = go({ zone: 130, x: 0, y: -54, z: -600 }, { zone: 130, x: 360, y: -41, z: -38 });
  assert.ok(sure(isle));
  assert.deepEqual(isle.legs.filter((l) => l.type === "ride").map((l) => l.note), [null, "pincer"]);
  const throne = go({ zone: 161, x: 0, z: 0 }, { zone: 165, x: null, z: null });
  assert.ok(sure(throne));
  assert.deepEqual(zonesThrough(throne.legs), [162, 165]);
});
