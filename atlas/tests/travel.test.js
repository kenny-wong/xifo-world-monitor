import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { buildGraph } from "../public/js/routes.js";
import { fromPicture, gamePoint, mapTable, planRoutes, toPicture } from "../public/js/travel.js";

const read = (p) => JSON.parse(readFileSync(new URL(p, import.meta.url), "utf8"));

// four areas in a row (1 - 2 - 3 - 4), 1000 yalms from line to line, and a far city 5 by airship from 1
const zone = (id, gates, more = {}) => ({ id, kind: "city", exp: "original", gates, ...more });
const data = {
  zones: [
    zone(1, [[2, 500, 0, "walk", -500, 0], [5, 0, 0, "airship"]]),
    zone(2, [[1, -500, 0, "walk", 500, 0], [3, 500, 0, "walk", -500, 0]]),
    zone(3, [[2, -500, 0, "walk", 500, 0], [4, 500, 0, "walk", -500, 0]]),
    zone(4, [[3, -500, 0, "walk", 500, 0]]),
    zone(5, [[1, 0, 0, "airship"]]),
  ],
  links: [[1, 2], [2, 3], [3, 4]],
  ships: [[1, 5, "airship", []]],
  entrances: [],
};
const world = { zones: new Map(data.zones.map((z) => [z.id, z])), graph: buildGraph(data) };
const home = (zone, x = 0) => ({ zone, kind: "home", name: "Home Point #1", x, z: 0 });
const ask = (more) => planRoutes({ ...world, points: [], can: {}, from: { zone: 1, x: 0, z: 0 }, to: { zone: 4, x: 0, z: 0 }, ...more });
const types = (r) => r.legs.map((l) => l.type);

test("on foot: through the zone lines, one leg", () => {
  const [r] = ask({});
  assert.deepEqual(types(r), ["walk"]);
  assert.deepEqual(r.legs[0].hops.map((h) => h.to), [2, 3, 4]);
  // 500 + 1000 + 1000 + 500 yalms, a third longer than straight, at 5 a second, and three zone lines
  assert.equal(Math.round(r.time), Math.round((3000 * 1.35) / 5 + 24));
});

test("home points come first when they are quicker, walking is kept as another way", () => {
  const routes = ask({ points: [home(1), home(4, 100)] });
  assert.deepEqual(types(routes[0]), ["tp", "walk"]);
  assert.equal(routes[0].legs[0].point.zone, 4);
  assert.ok(routes.some((r) => r.legs.length === 1 && r.legs[0].type === "walk"));
  assert.ok(routes[0].time < routes.at(-1).time);
});

test("a teleport says which crystal you walk to first", () => {
  const [r] = ask({ points: [home(1, 300), home(4, 100)], from: { zone: 1, x: -300, z: 0 }, to: { zone: 4, x: 100, z: 0 } });
  const tp = r.legs.find((l) => l.type === "tp");
  assert.deepEqual([tp.at.zone, tp.at.x, tp.point.zone], [1, 300, 4]);
});

test("without the point unlocked there is no teleport", () => {
  assert.ok(ask({ points: [home(4)] }).every((r) => r.legs.every((l) => l.type !== "tp")));
});

test("Warp goes to your home point's spot, and on from the crystal there", () => {
  const points = [home(2, 400), home(4)];
  const can = { warp: { by: "ring", name: "Warp Ring", to: { zone: 2, x: 400, z: 0 } } };
  const routes = ask({ points, can, from: { zone: 1, x: -2000, z: 0 } });
  assert.deepEqual(types(routes[0]).slice(0, 2), ["warp", "tp"]);
  assert.equal(routes[0].legs[0].to.zone, 2);
  assert.ok(routes.some((r) => r.legs.every((l) => l.type !== "warp")), "the way without Warp is offered too");
});

test("Warp without a home point set is left out", () => {
  const can = { warp: { by: "ring", name: "Warp Ring", to: null } };
  assert.ok(ask({ points: [home(2, 400), home(4)], can }).every((r) => r.legs.every((l) => l.type !== "warp")));
});

test("Warp with only your home point's area known goes to the crystal you unlocked there, and on from it", () => {
  // the home point is set in area 2; the nearest other crystal is in area 4
  const points = [home(2, 400), home(4)];
  const can = { warp: { by: "ring", name: "Warp Ring", home: 2 } };
  const routes = ask({ points, can, from: { zone: 1, x: -2000, z: 0 } });
  assert.deepEqual(types(routes[0]).slice(0, 2), ["warp", "tp"]);
  assert.equal(routes[0].legs[0].name, "Warp Ring");
  assert.equal(routes[0].legs[0].to.zone, 2);
  assert.ok(routes.some((r) => r.legs.every((l) => l.type !== "warp")), "the way without Warp is offered too");
});

test("Warp never lands you anywhere but your home point's area", () => {
  // a crystal by the destination is unlocked in area 4, but the home point is set in area 5
  const can = { warp: { by: "ring", name: "Warp Ring", home: 5 }, keys: { airship: true } };
  const points = [home(2), home(4), home(5)];
  for (const r of ask({ points, can, from: { zone: 3, x: 0, z: 0 } })) {
    for (const l of r.legs) if (l.type === "warp") assert.equal(l.to.zone, 5);
  }
  // no crystal unlocked there: you arrive and go on by ship and on foot
  const [r] = ask({ can, from: { zone: 3, x: 0, z: 0 }, to: { zone: 5, x: 0, z: 0 } });
  assert.deepEqual(types(r), ["warp", "walk"]);
});

test("Warp is left out while your home point's area is not known", () => {
  const can = { warp: { by: "ring", name: "Warp Ring", home: null } };
  const routes = ask({ points: [home(2, 400), home(4)], can, from: { zone: 1, x: -2000, z: 0 } });
  assert.ok(routes.every((r) => r.legs.every((l) => l.type !== "warp")));
});

test("an outpost warp is taken from your nation's teleporter, and home again from the outpost", () => {
  const there = { zone: 4, x: 0, z: 0 }, town = { zone: 1, x: 10, z: 0 };
  const [out] = ask({ can: { links: [{ way: "outpost", name: "Outpost warp", from: town, to: there }] } });
  assert.deepEqual(types(out), ["link"]);
  assert.equal(out.legs[0].way, "outpost");
  const [back] = ask({ can: { links: [{ way: "outpost_home", name: "Outpost return", from: there, to: town }] }, from: there, to: town });
  assert.equal(back.legs.at(-1).way, "outpost_home");
});

test("a Runic Portal takes you one way", () => {
  const links = [{ way: "runic", name: "Azouph Isle", from: { zone: 1, x: 0, z: 0 }, to: { zone: 4, x: 0, z: 0 } }];
  assert.equal(ask({ can: { links } })[0].legs[0].way, "runic");
  assert.deepEqual(types(ask({ can: { links }, from: { zone: 4, x: 0, z: 0 }, to: { zone: 1, x: 0, z: 0 } })[0]), ["walk"]);
});

test("only the game's own ways: an add-on's warp is never suggested", () => {
  // an older program may still say the character may /teleport
  const can = { anywhere: true, places: [{ zone: 4, x: 30, z: 0 }] };
  const routes = ask({ points: [home(1), home(4, 100)], can });
  assert.ok(routes.every((r) => r.legs.every((l) => l.way !== "anywhere")));
  assert.ok(routes.some((r) => r.legs.some((l) => l.type === "tp")));
  assert.ok(routes.some((r) => r.legs.every((l) => l.type === "walk")));
});

test("an expansion switched off is not walked through", () => {
  const zones = new Map(world.zones);
  zones.set(2, { ...zones.get(2), exp: "toau" });
  assert.deepEqual(planRoutes({ zones, graph: world.graph, points: [], can: { off: ["toau"] },
    from: { zone: 1, x: 0, z: 0 }, to: { zone: 4, x: 0, z: 0 } }), []);
});

test("a crag teleport needs a way to cast it", () => {
  const crag = { zone: 4, kind: "crag", name: "Teleport-Dem", x: 0, z: 0 };
  assert.ok(ask({ points: [crag] }).every((r) => r.legs.every((l) => l.type !== "crag")));
  const [r] = ask({ points: [crag], can: { crags: { 4: { by: "item", name: "Dem Ring" } } } });
  assert.deepEqual(types(r), ["crag"]);
  assert.equal(r.legs[0].name, "Dem Ring");
});

// Adoulin's waypoints: 2 the city, 3 and 4 field areas, 1 Lower Jeuno; no zone lines, so only they connect
const far = { zones: new Map([1, 2, 3, 4].map((id) => [id, zone(id, [], { exp: id === 1 ? "original" : "soa" })])), graph: new Map() };
const wp = (zone, at) => ({ zone, kind: "waypoint", wp: at, name: `${at} waypoint`, x: 0, z: 0 });
const waypoints = [wp(1, "jeuno"), wp(2, "city"), wp(3, "field"), wp(4, "field"), { zone: 1, kind: "rune", name: "Warp rune", x: 50, z: 0 }];
const adoulin = (from, to, more) => planRoutes({ ...far, points: waypoints, can: {}, shown: new Set(["soa"]),
  from: { zone: from, x: 0, z: 0 }, to: { zone: to, x: 0, z: 0 }, ...more });
const arrivals = (r) => r.legs.filter((l) => l.type === "tp").map((l) => l.point.zone);

test("waypoints: Jeuno to the city only, the city to the field, a field area back through the city", () => {
  assert.deepEqual(arrivals(adoulin(1, 2)[0]), [2]);
  assert.deepEqual(arrivals(adoulin(1, 3)[0]), [2, 3]);
  assert.deepEqual(arrivals(adoulin(2, 3)[0]), [3]);
  assert.deepEqual(arrivals(adoulin(3, 4)[0]), [2, 4]);
  assert.deepEqual(arrivals(adoulin(3, 1)[0]), [1]);
});

test("a warp rune's town is reached from an Adoulin waypoint, never left by it", () => {
  const [r] = adoulin(2, 1, { to: { zone: 1, x: 50, z: 0 } });
  assert.equal(r.legs[0].point.kind, "rune");
  assert.deepEqual(arrivals(adoulin(1, 2, { points: [waypoints[1], waypoints[4]], from: { zone: 1, x: 50, z: 0 } })[0] || { legs: [] }), []);
});

test("waypoints only while the map shows Adoulin and the world has it", () => {
  assert.deepEqual(adoulin(1, 2, { shown: new Set(["original", "toau"]) }), []);
  assert.deepEqual(adoulin(1, 2, { can: { off: ["soa"] } }), []);
});

test("waypoints without their kinds are one network, only while the map shows Seekers of Adoulin", () => {
  const plain = (zone) => ({ zone, kind: "waypoint", name: "Waypoint", x: 0, z: 0 });
  const used = (shown) => ask({ points: [plain(1), plain(4)], shown }).some((r) => r.legs.some((l) => l.way === "waypoint"));
  assert.ok(used(new Set(["soa"])));
  assert.ok(!used(new Set(["original", "toau"])));
});

test("a second teleport area is offered beside the best", () => {
  const routes = ask({ points: [home(1), home(3, 450), home(4)] });
  const arrivals = routes.flatMap((r) => r.legs).filter((l) => l.type === "tp").map((l) => l.point.zone);
  assert.ok(arrivals.includes(4) && arrivals.includes(3));
});

test("a side area is no short cut: in and straight out again", () => {
  // a portal in area 4 to area 8 and back, neither end with a known place
  const more = { ...data, zones: [...data.zones, zone(8, [])], entrances: [[4, 8, "portal"]] };
  const w = { zones: new Map(more.zones.map((z) => [z.id, z])), graph: buildGraph(more) };
  const routes = planRoutes({ ...w, points: [], can: {}, from: { zone: 3, x: 0, z: 0 }, to: { zone: 4, x: 3000, z: 3000 } });
  assert.ok(routes.every((r) => r.legs.every((l) => l.way !== "portal")), JSON.stringify(routes[0].legs.map((l) => l.way)));
});

test("an extra teleport that saves nothing is not offered as another way", () => {
  // you stand at a home point: going by it to the guide beside it gains nothing over the guide itself
  const guide = (zone) => ({ zone, kind: "guide", name: "Survival Guide", x: 0, z: 0 });
  const routes = ask({ points: [home(1), home(2), guide(1), guide(2), guide(4)] });
  assert.equal(routes.filter((r) => r.legs.some((l) => l.point?.zone === 4)).length, 1);
});

test("an airship needs its pass: left out when you can walk, named when it is the only way", () => {
  const to = { zone: 5, x: 0, z: 0 };
  const [r] = ask({ to });
  assert.deepEqual(r.needs, ["airship"]);
  const [ok] = ask({ to, can: { keys: { airship: true } } });
  assert.deepEqual(ok.needs, []);
  assert.deepEqual(types(ok), ["way"]);
});

test("a destination somewhere in an area is reached on getting there", () => {
  const [r] = ask({ to: { zone: 2, x: null, z: null } });
  assert.equal(Math.round(r.time), Math.round((500 * 1.35) / 5 + 8));
});

test("a battlefield is gone into, never passed through", () => {
  // area 9 is a battlefield of area 1 that also has a way out to area 4: no short cut through it
  const more = { ...data, zones: [...data.zones, { id: 9, kind: "battlefield", exp: "original", parent: 1 }], entrances: [[9, 4, "door"]] };
  const w = { zones: new Map(more.zones.map((z) => [z.id, z])), graph: buildGraph(more) };
  const q = { ...w, points: [], can: {}, from: { zone: 1, x: 0, z: 0 } };
  assert.ok(planRoutes({ ...q, to: { zone: 4, x: 0, z: 0 } }).every((r) => r.legs.every((l) => l.way !== "entry")));
  assert.equal(planRoutes({ ...q, to: { zone: 9, x: null, z: null } })[0].legs.at(-1).way, "entry");
});

test("a spot on the world map or an area map becomes a place in the game", () => {
  const fitted = { fit: [0.5, 100, -0.5, 200] };
  assert.deepEqual(gamePoint(fitted, 150, 150), [100, 100]);
  const drawn = { shape: [[[0, 0], [100, 0], [100, 100], [0, 100]]] };
  assert.deepEqual(gamePoint(drawn, 25, 25, [-100, -100, 100, 100]), [-50, 50]);
  assert.equal(gamePoint({}, 1, 1, null), null);
  const m = mapTable({ maps: [[100, 0, 1, 0, 1, 1, -312, -248]] })[100][0];
  const [x, z] = fromPicture(m, 200, 300);
  assert.deepEqual(toPicture(m, x, z).map(Math.round), [200, 300]);
});

test("the real world: Bastok to a spot in Konschtat by the Survival Guide", () => {
  const zones = read("../public/data/zones.json");
  const guide = (zone, x, z) => ({ zone, kind: "guide", name: "Survival Guide", x, z });
  const spot = guide(108, 100, 100);
  const routes = planRoutes({
    zones: new Map(zones.zones.map((z) => [z.id, z])), graph: buildGraph(zones), points: [guide(234, 90, -60), spot],
    can: { warp: { by: "ring", name: "Warp Ring", to: { zone: 236, x: 0, z: 0 } } },
    from: { zone: 234, x: 0, z: 0 }, to: { zone: 108, x: spot.x, z: spot.z },
  });
  assert.ok(routes.length >= 2);
  assert.ok(routes[0].legs.some((l) => l.type === "tp" && l.way === "guide" && l.point.zone === 108), JSON.stringify(routes[0].legs.map((l) => [l.type, l.way])));
});

// walk data says how far each walk really is (walk.js); here by hand
const walkBy = (yalms) => ({ yalms: (zone, a, b) => yalms(zone, a, b) });

test("a walk takes as long as its way on the ground", () => {
  const to = { zone: 1, x: 100, z: 0 };
  const straight = ask({ to })[0].time;
  const winding = ask({ to, walk: walkBy(() => 900) })[0].time;
  assert.equal(Math.round(straight), 27);
  assert.equal(Math.round(winding), 180);
});

test("a long way to the crystal makes another teleport the better one", () => {
  const ring = { by: "ring", name: "Warp Ring", to: { zone: 2, x: 0, z: 0 } };
  const points = [home(1, 150), home(2), home(4)];
  const can = { warp: ring };
  const first = (walk) => ask({ points, can, walk })[0].legs.map((l) => l.type);
  assert.ok(!first(undefined).includes("warp"));
  assert.ok(first(walkBy((zone, a, b) => (zone === 1 ? 900 : Math.hypot(a.x - b.x, a.z - b.z)))).includes("warp"));
});

test("ground that does not join is not walked, unless there is no other way", () => {
  const cut = walkBy((zone) => (zone === 2 ? Infinity : null));
  const [only] = ask({ walk: cut });
  assert.equal(only.legs[0].blind, true); // the one way goes through area 2: guessed, and said
  const [r] = ask({ walk: cut, points: [home(1), home(4)] });
  assert.ok(!r.legs.some((l) => l.blind));
});
