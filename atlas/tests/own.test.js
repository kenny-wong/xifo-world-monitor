// what only this World map page and its tools have (the shared tests are listed in ../../core_files.json)
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { borderPoint } from "../tools/catalog-build.js";

const read = (p) => readFileSync(new URL(p, import.meta.url), "utf8");
const json = (p) => JSON.parse(read(p));

// (World monitor 2.41.1) the atlas is part of the World monitor: no version of its own in package.json, and no deploy
// script (vanadiel-map.pages.dev stays as it was at atlas 1.30.0)
test("the atlas has no version or deploy of its own", () => {
  const pkg = json("../package.json");
  assert.equal(pkg.version, undefined);
  assert.equal(pkg.scripts.deploy, undefined);
  assert.doesNotMatch(read("../public/index.html"), /id="version"/);
});

test("the game's data is in git; only the area maps and item icons are left out (the World monitor reads them from the client)", () => {
  const ignore = readFileSync(new URL("../.gitignore", import.meta.url), "utf8");
  assert.doesNotMatch(ignore, /^\/?public\/(game\/?)?$/m);
  const outer = readFileSync(new URL("../../.gitignore", import.meta.url), "utf8");
  assert.match(outer, /^atlas\/public\/game\/maps\/$/m);
  assert.match(outer, /^atlas\/public\/game\/items\/$/m);
  assert.doesNotMatch(outer, /^atlas\/public\/game\/$/m);
});

test("every seed and point names a known area", () => {
  const areas = new Set(json("../tools/areas.json").filter((a) => !a.skip).map((a) => String(a.id)));
  const places = json("../tools/places.json");
  for (const id of [...Object.keys(places.seeds), ...Object.keys(places.points)]) {
    assert.ok(areas.has(id), `places.json refers to unknown area ${id}`);
  }
});

test("borderPoint finds where two drawn areas meet, or nothing when they are far apart", () => {
  const left = [[[0, 0], [100, 0], [100, 100], [0, 100]]];
  const right = [[[100, 0], [200, 0], [200, 100], [100, 100]]];
  const p = borderPoint(left, right);
  assert.equal(p[0], 100); // on the shared edge
  const far = [[[500, 0], [600, 0], [600, 100], [500, 100]]];
  assert.equal(borderPoint(left, far), null);
  assert.deepEqual(borderPoint(left, [[[140, 0], [240, 0], [240, 100], [140, 100]]]), [120, 0]); // close: midpoint
});

test("the live NM switches", () => {
  const html = read("../public/index.html");
  assert.ok(!html.includes('type="checkbox" id="liveShow_timers"'), "the timers switch was replaced");
  assert.match(html, /<input type="checkbox" id="liveHideDown">/, "Hide NMs that are not up starts off");
  const own = read("../public/own.css");
  assert.match(own, /\.live-nm\.at-dot/, "an NM steps aside from a marker's dot");
  const z = (css, re) => Number(css.match(re)[1]);
  assert.ok(z(read("../public/style.css"), /#map \.marker\.k-dungeon \{ z-index: (\d+)/) > z(own, /\.live-nms \.live-nm \{[^}]*z-index: (\d+)/), "an NM's name covers a dungeon");
});
