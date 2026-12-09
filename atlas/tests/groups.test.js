import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  GROUP_MODES, KIND_COLORS, KIND_KEYS, LANDS, REGION_LAND, groupColor, groupKey, groupOrder, groupZones,
  landOf, regionAnchors, regionColors, regionOrder,
} from "../public/js/groups.js";
import { KINDS } from "../public/js/catalog.js";
import { STRINGS } from "../public/js/i18n.js";

const data = JSON.parse(readFileSync(new URL("../public/data/zones.json", import.meta.url), "utf8"));

test("every region in the catalogue belongs to a land, and every land has both languages", () => {
  const elsewhere = new Set(["Abyssea", "Dynamis", "Promyvion", "Lumoria", "Limbus", "Abdhaljs", "Other Areas", "The Threshold", "Escha", "Dynamis - Divergence"]);
  for (const r of new Set(data.zones.map((z) => z.region).filter(Boolean))) {
    assert.ok(REGION_LAND[r] || elsewhere.has(r), `region ${r} has no land`);
  }
  for (const l of LANDS) assert.ok(l.en && l.ja && /^#[0-9a-f]{6}$/.test(l.color), l.key);
  for (const land of Object.values(REGION_LAND)) assert.ok(LANDS.some((l) => l.key === land), land);
});

test("areas fall in the expected groups", () => {
  const ronfaure = { id: 100, region: "Ronfaure", kind: "field", exp: "original" };
  const front = { id: 85, region: "The Sarutabaruta Front", kind: "field", exp: "wotg" };
  const dyna = { id: 185, region: "Dynamis", kind: "instance", exp: "zilart" };
  assert.equal(landOf(ronfaure), "quon");
  assert.equal(landOf(front), "mindartia"); // past areas go with their present-day land
  assert.equal(landOf(dyna), "elsewhere");
  assert.equal(groupKey(ronfaure, "region"), "Ronfaure");
  assert.equal(groupKey({ id: 1, kind: "other", exp: "soa" }, "region"), "none");
  assert.equal(groupKey(dyna, "kind"), "instance");
  assert.equal(groupKey(dyna, "exp"), "zilart");
});

test("groups keep their display order and drop empty ones", () => {
  const zones = [
    { id: 1, region: "Windurst", kind: "city", exp: "original" },
    { id: 2, region: "Ronfaure", kind: "field", exp: "original" },
    { id: 3, region: null, kind: "other", exp: "soa" },
  ];
  assert.deepEqual([...groupZones(zones, "land").keys()], ["quon", "mindartia", "elsewhere"]);
  assert.deepEqual(regionOrder(zones), ["Ronfaure", "Windurst", "none"]); // by land, "none" last
  assert.deepEqual(groupOrder("kind", zones), KIND_KEYS);
  for (const m of GROUP_MODES) assert.equal([...groupZones(zones, m).values()].flat().length, 3, m);
});

test("every group has a colour, and regions get distinct ones", () => {
  const regions = regionOrder(data.zones);
  const pal = regionColors(regions);
  const real = regions.filter((r) => r !== "none").map((r) => pal[r]);
  assert.equal(new Set(real).size, real.length);
  for (const c of real) assert.match(c, /^#[0-9a-f]{6}$/);
  for (const k of Object.keys(KINDS)) assert.ok(KIND_COLORS[k], k);
  assert.equal(groupColor("exp", "cop"), "#7c3aed");
  assert.equal(groupColor("region", "Ronfaure", pal), pal.Ronfaure);
});

test("region names go in the middle of the region's drawn areas", () => {
  const sq = (x) => [[[x, 0], [x + 10, 0], [x + 10, 10], [x, 10]]];
  const zones = [
    { region: "A", shape: sq(0), at: [0, 0] },
    { region: "A", shape: sq(10), at: [100, 50] },
    { region: "B", at: [5, 5] }, // a marker only: no region name for B
  ];
  const a = regionAnchors(zones);
  assert.deepEqual(a.get("A"), [50, 25]);
  assert.equal(a.has("B"), false);
});

test("the grouping strings exist", () => {
  for (const k of ["groupBy", "groupExp", "groupLand", "groupRegion", "groupKind", "links", "names", "connects"]) assert.ok(STRINGS[k], k);
});

test("past regions get no name on the map", () => {
  const sq = [[[0, 0], [10, 0], [10, 10], [0, 10]]];
  assert.equal(regionAnchors([{ region: "The Derfland Front", shape: sq, at: [5, 5] }]).size, 0);
});

test("areas inside a list group go by type (city, field, dungeon ... other), then by name", async () => {
  const { byKindThenName } = await import("../public/js/groups.js");
  const zs = [
    { name: "North Gustaberg", kind: "field" }, { name: "Waughroon Shrine", kind: "battlefield" }, { name: "Bastok Mines", kind: "city" },
    { name: "Zeruhn Mines", kind: "dungeon" }, { name: "Dangruf Wadi", kind: "dungeon" }, { name: "South Gustaberg", kind: "field" },
    { name: "Somewhere", kind: "other" }, { name: "Odd", kind: "unknown-kind" },
  ];
  assert.deepEqual(zs.sort(byKindThenName((z) => z.name, "en")).map((z) => z.name), [
    "Bastok Mines", "North Gustaberg", "South Gustaberg", "Dangruf Wadi", "Zeruhn Mines", "Waughroon Shrine", "Somewhere", "Odd",
  ]);
});
