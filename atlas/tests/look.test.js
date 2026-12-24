import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { LOOK, LOOKS, lookSettings, wayZones } from "../public/js/look.js";
import { routeLines } from "../public/js/curves.js";
import { splitLastDay } from "../public/js/live.js";

const read = (p) => readFileSync(new URL(`../public/${p}`, import.meta.url), "utf8");

test("the look: Soft, with fading and the hint on, until chosen otherwise; junk is ignored", () => {
  assert.deepEqual(lookSettings(null), { look: LOOK, fade: true, hint: true });
  assert.deepEqual(lookSettings({ look: "neon", fade: 3 }), { look: "soft", fade: true, hint: true });
  assert.deepEqual(lookSettings({ look: "night", fade: false, hint: false }), { look: "night", fade: false, hint: false });
});

test("every look has its button, and all but the original its colours", () => {
  const html = read("index.html"), css = read("style.css");
  assert.deepEqual([...html.matchAll(/data-look-set="(\w+)"/g)].map((m) => m[1]), LOOKS);
  for (const l of LOOKS) if (l !== "original") assert.ok(css.includes(`#map[data-look="${l}"] .tiles`), l);
});

test("the areas on the way: walked through, teleported to, the start and the end", () => {
  const legs = [
    { type: "tp", point: { zone: 5 } },
    { type: "walk", hops: [{ from: 5, to: 6 }, { from: 6, to: 7 }] },
    { type: "way", from: { zone: 7 }, to: { zone: 9 } },
  ];
  assert.deepEqual([...wayZones(legs, 1, 9)].sort(), [1, 5, 6, 7, 9]);
  assert.deepEqual([...wayZones(null, null, 0)], [0]);
});

test("a route's dark edges all lie under its bright lines", () => {
  const svg = routeLines([["", "M0 0"], ["k-boat", "M1 1"]]);
  assert.deepEqual([...svg.matchAll(/class="([^"]+)"/g)].map((m) => m[1]), ["route-case", "route-case k-boat", "route-seg", "route-seg k-boat"]);
  assert.equal(routeLines([]), "");
});

test("travel lines split where the last day starts, with no gap over midnight", () => {
  const day = (t) => Math.floor(t / 100);
  const segs = [[[10], [20]], [[180], [190], [210], [220]], [[230]]];
  assert.deepEqual(splitLastDay(segs, day), { old: [[[10], [20]], [[180], [190]]], last: [[[190], [210], [220]], [[230]]] });
  assert.deepEqual(splitLastDay([[[10], [20]]], day), { old: [], last: [[[10], [20]]] });
  assert.deepEqual(splitLastDay(null, day), { old: [], last: [] });
});
