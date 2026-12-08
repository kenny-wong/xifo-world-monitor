import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { buildCatalog, fitsByZone, ringPositions } from "../tools/catalog-build.js";

test("ringPositions gives distinct spots around the anchor", () => {
  const pos = ringPositions([1000, 1000], 20);
  assert.equal(pos.length, 20);
  assert.equal(new Set(pos.map((p) => p.join(","))).size, 20);
  for (const [x, y] of pos) {
    const d = Math.hypot(x - 1000, y - 1000);
    assert.ok(d >= 40 && d < 200);
  }
});

test("buildCatalog places areas from shapes, points and parents", () => {
  const areas = [
    { id: 10, name: "Field A", expansion: "original", kind: "field" },
    { id: 11, name: "Cave B", expansion: "original", kind: "dungeon", parent: "Field A" },
    { id: 12, name: "Arena C", expansion: "zilart", kind: "battlefield", parent: 11 },
    { id: 13, name: "Town D", expansion: "original", kind: "city" },
    { id: 14, name: "Lost E", expansion: "tvr", kind: "other" },
  ];
  const places = { points: { 13: [500, 600] } };
  const shapes = { width: 2000, height: 1000, shapes: { 10: [[[0, 0], [100, 0], [100, 100], [0, 100]]] } };
  const out = buildCatalog(areas, places, shapes);
  const z = Object.fromEntries(out.zones.map((a) => [a.id, a]));
  assert.deepEqual(z[10].at, [50, 50]);
  assert.equal(z[11].parent, 10);
  assert.equal(z[12].parent, 11);
  assert.ok(z[11].near && z[12].near);
  assert.notDeepEqual(z[11].at, z[12].at); // both hang off Field A, spread apart
  assert.deepEqual(z[13].at, [500, 600]);
  assert.equal(z[14].at, undefined);
  assert.equal(out.width, 2000);
});

test("zone lines become undirected links between catalogue areas", async () => {
  const { linkPairs, parseZoneEnum, parseZonelines } = await import("../tools/links-build.js");
  const ids = parseZoneEnum("xi.zone =\n{\n    UNKNOWN = 0,\n    WEST_RONFAURE                  = 100,\n    EAST_RONFAURE = 101,\n}");
  assert.deepEqual(ids, { unknown: 0, west_ronfaure: 100, east_ronfaure: 101 });
  const yaml = "type: [outdoors]\nzonelines:\n\n  z1:\n    from:  [1, 2, 3]\n    to:    east_ronfaure\n  z2:\n    to:    east_ronfaure\nnpcs:\n  to:    not_a_zoneline\n";
  assert.deepEqual(parseZonelines(yaml), ["east_ronfaure"]);
  assert.deepEqual(linkPairs([[101, 100], [100, 101], [100, 100], [5, 3], [7, undefined]]), [[3, 5], [100, 101]]);
  const areas = [
    { id: 100, name: "West Ronfaure", expansion: "original", kind: "field" },
    { id: 101, name: "East Ronfaure", expansion: "original", kind: "field" },
  ];
  const out = buildCatalog(areas, { points: { 100: [1, 1], 101: [2, 2] } }, { width: 10, height: 10, shapes: {} }, [[100, 101], [100, 999]]);
  assert.deepEqual(out.links, [[100, 101]]);
});

test("quest and mission scripts name their NPCs per zone", async () => {
  const { npcRefs, parseInteraction, parseNpcsYaml, prettyEnum, zoneNpcs } = await import("../tools/quests-build.js");
  const quest = `-----------------------------------
-- A Foreman's Best Friend
-----------------------------------
local quest = Quest:new(xi.questLog.BASTOK, xi.quest.id.bastok.A_FOREMANS_BEST_FRIEND)
quest.sections = {
  { check = function() return true end,
    [xi.zone.PORT_BASTOK] = {
      ['Gudav'] = quest:progressEvent(110), -- a comment with a { brace
      ["Dehlner"] = { onTrigger = function() local s = "}" end },
      onEventFinish = { [110] = function() end },
    },
  },
  { [xi.zone.PORT_BASTOK] = { ['Gudav'] = quest:event(111) }, [xi.zone.METALWORKS] = { ['Cid'] = 1 } },
}`;
  const q = parseInteraction(quest);
  assert.equal(q.kind, "quest");
  assert.equal(q.id, "bastok.A_FOREMANS_BEST_FRIEND");
  assert.equal(q.title, "A Foreman's Best Friend");
  assert.deepEqual(q.zones, { PORT_BASTOK: ["Gudav", "Dehlner"], METALWORKS: ["Cid"] });
  const mission = "-----------------------------------\n-- The Rites of Life\n-- Promathia 1-1\n-----------------------------------\nlocal mission = Mission:new(xi.mission.log_id.COP, xi.mission.id.cop.THE_RITES_OF_LIFE)\n";
  assert.deepEqual(parseInteraction(mission), { kind: "mission", log: "COP", id: "cop.THE_RITES_OF_LIFE", title: "The Rites of Life", num: "Promathia 1-1", zones: {} });
  assert.equal(parseInteraction("local x = 1"), null);
  assert.deepEqual(zoneNpcs("[xi.zone.X] = { }"), {});
  assert.deepEqual(npcRefs("if player:getQuestStatus(xi.questLog.JEUNO, xi.quest.id.jeuno.CANDLE_MAKING) then -- xi.quest.id.jeuno.IN_A_COMMENT\nend"), { quests: ["jeuno.CANDLE_MAKING"], missions: [] });
  const npcs = parseNpcsYaml("npcs:\n\n  17743873:\n    script:       Argus\n    display_name: Argus\n    at:           [132.157, 8.496, -2.187, 88]\n    render:\n      look:\n        type: equipped\n\n  17743874:\n    script: OpeningTest\n");
  assert.deepEqual(npcs, [{ id: 17743873, script: "Argus", name: "Argus", at: [132.157, 8.496, -2.187] }, { id: 17743874, script: "OpeningTest", name: "", at: null }]);
  assert.equal(prettyEnum("THE_SALT_OF_THE_EARTH"), "The Salt of the Earth");
});

test("zone line exits and ship runs come out of zone.yaml", async () => {
  const { pairRuns, parseTransport, parseZonelineList } = await import("../tools/links-build.js");
  const yaml = "zonelines:\n\n  z2x0:\n    from:  [-444.042, -16.166, -240.077]\n    to:    jugner_forest\n    at:    [584.034, -8.476, 558.296, 3.141593]\n\ntransport:\n  ship: 17793088\n  runs:\n    selbina_mhaura_boat:\n      door: _6ww\n      dock: [9.294, 0.000, -69.775, 0]\n      voyage:\n        - ship_bound_for_selbina\n        - ship_bound_for_selbina_pirates\n      every:     1152\n      phases:\n        - state:     arriving\n";
  assert.deepEqual(parseZonelineList(yaml), [{ to: "jugner_forest", from: [-444.042, -16.166, -240.077], at: [584.034, -8.476, 558.296] }]);
  const runs = parseTransport(yaml);
  assert.deepEqual(runs, [{ run: "selbina_mhaura_boat", door: "_6ww", voyage: ["ship_bound_for_selbina", "ship_bound_for_selbina_pirates"] }]);
  const pairs = pairRuns([
    { ...runs[0], zone: 248 },
    { run: "mhaura_selbina_boat", door: "_6xw", voyage: ["ship_bound_for_mhaura"], zone: 249 },
    { run: "manaclip_bibiki_tours", door: "_04s", voyage: ["manaclipper"], zone: 4 },
  ]);
  assert.deepEqual(pairs, [{ a: 248, b: 249, kind: "boat", via: ["ship_bound_for_selbina", "ship_bound_for_selbina_pirates", "ship_bound_for_mhaura"], doorA: "_6ww", doorB: "_6xw" }]);
});

test("fitsByZone keeps the tool's fits unless rejected, and hand-made fits win", () => {
  const fits = {
    fits: { 10: [0.29, 100, -0.29, 200, 1.1], 11: [0.26, 5, -0.26, 6, 4.2], 12: [0.3, "x", -0.3, 1] },
    reject: [11],
    manual: { 13: [0.25, 1, -0.25, 2] },
  };
  const m = fitsByZone(fits);
  assert.deepEqual(m.get(10), [0.29, 100, -0.29, 200]);
  assert.equal(m.has(11), false); // rejected
  assert.equal(m.has(12), false); // not numbers
  assert.deepEqual(m.get(13), [0.25, 1, -0.25, 2]);
  assert.equal(fitsByZone(null).size, 0);
  const out = buildCatalog([{ id: 10, name: "Field A", expansion: "original", kind: "field" }], {}, { shapes: {} }, [], { fits });
  assert.deepEqual(out.zones[0].fit, [0.29, 100, -0.29, 200]);
});

test("tools/map-fits.json: every fit is a known area with sane numbers", () => {
  const fits = JSON.parse(readFileSync(new URL("../tools/map-fits.json", import.meta.url), "utf8"));
  const areas = new Set(JSON.parse(readFileSync(new URL("../tools/areas.json", import.meta.url), "utf8")).map((a) => a.id));
  const m = fitsByZone(fits);
  assert.ok(m.size >= 30, `only ${m.size} fits`);
  for (const [id, [ax, bx, az, bz]] of m) {
    assert.ok(areas.has(id), `fit for unknown area ${id}`);
    assert.ok(ax > 0.2 && ax < 0.4 && Math.abs(az + ax) < 1e-9, `area ${id}: scale ${ax}, ${az}`);
    assert.ok(bx > 0 && bx < 14400 && bz > 0 && bz < 6000, `area ${id}: offset ${bx}, ${bz}`);
  }
});

test("the catalogue keeps each area's ways out in game coordinates, with where a zone line lands you", () => {
  const areas = [100, 101].map((id) => ({ id, name: `A${id}`, expansion: "original", kind: "field" }));
  const exits = { 100: [[101, 10, 0, 20, "walk", 30, 40], [100, 1, 0, 1, "walk"], [999, 1, 0, 1, "walk"]], 101: [[100, 5, 1, 6, "boat"]] };
  const out = buildCatalog(areas, {}, { shapes: {} }, [], { exits });
  assert.deepEqual(out.zones.find((z) => z.id === 100).gates, [[101, 10, 20, "walk", 30, 40]]);
  assert.deepEqual(out.zones.find((z) => z.id === 101).gates, [[100, 5, 6, "boat"]]);
});

test("hand-checked fits: neighbours that share game coordinates line up, and Valkurm's exit to Konschtat is on the road", () => {
  const m = fitsByZone(JSON.parse(readFileSync(new URL("../tools/map-fits.json", import.meta.url), "utf8")));
  const at = (id, x, z) => { const [ax, bx, az, bz] = m.get(id); return [ax * x + bx, az * z + bz]; };
  // West and East Ronfaure share coordinates: their zone line at (-11.7, 140) / (-30, 140) is the same place
  const [wx, wy] = at(100, -11.7, 140), [ex, ey] = at(101, -30, 140);
  assert.ok(Math.hypot(wx - ex, wy - ey) < 12, `Ronfaure line ${wx},${wy} vs ${ex},${ey}`);
  // Valkurm's zone line to Konschtat ends the drawn road at the bottom of the east lobe (about 7737, 3263)
  const [vx, vy] = at(103, 919.2, -440);
  assert.ok(Math.hypot(vx - 7735, vy - 3264) < 12, `Valkurm exit at ${vx},${vy}`);
});

test("a past area placed beside its present-day area takes that area's fit for its ways", () => {
  const areas = [
    { id: 106, name: "North Gustaberg", expansion: "original", kind: "field" },
    { id: 88, name: "North Gustaberg [S]", expansion: "wotg", kind: "field", near: 106 },
    { id: 300, name: "Reisenjima", expansion: "rov", kind: "field", near: 106 },
  ];
  const fits = { fits: { 106: [0.29, 100, -0.29, 200, 1] } };
  const out = buildCatalog(areas, { points: { 106: [5, 5] } }, { shapes: {} }, [], { fits });
  const past = out.zones.find((z) => z.id === 88), other = out.zones.find((z) => z.id === 300);
  assert.equal(past.twin, 106);
  assert.deepEqual(past.twinFit, [0.29, 100, -0.29, 200]);
  assert.equal(past.fit, undefined);
  assert.equal(other.twin, undefined); // only an area's own past version
});

test("an Abyssea area takes its field's fit for its NMs (same layout and coordinates)", () => {
  const areas = [
    { id: 108, name: "Konschtat Highlands", expansion: "original", kind: "field" },
    { id: 15, name: "Abyssea - Konschtat", expansion: "abyssea", kind: "instance", region: "Abyssea", parent: 108 },
    { id: 16, name: "Some Instance", expansion: "abyssea", kind: "instance", parent: 108 },
  ];
  const fits = { fits: { 108: [0.29, 100, -0.29, 200, 1] } };
  const out = buildCatalog(areas, { points: { 108: [5, 5] } }, { shapes: {} }, [], { fits });
  const aby = out.zones.find((z) => z.id === 15), other = out.zones.find((z) => z.id === 16);
  assert.deepEqual(aby.layoutFit, [0.29, 100, -0.29, 200]);
  assert.equal(aby.fit, undefined);
  assert.equal(aby.twin, undefined); // not its field's other era
  assert.equal(other.layoutFit, undefined); // only Abyssea areas
});

test("every Abyssea area with NMs has its field's fit in the built catalogue", () => {
  const zones = JSON.parse(readFileSync(new URL("../public/data/zones.json", import.meta.url), "utf8"));
  const list = zones.zones || zones;
  for (const id of [15, 45, 132]) assert.ok(list.find((z) => z.id === id)?.layoutFit, `area ${id}`);
});
