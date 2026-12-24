import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { EXPANSIONS, EXP_BY_KEY, KINDS } from "../public/js/catalog.js";

const root = new URL("../", import.meta.url);
const read = (p) => readFileSync(new URL(p, root), "utf8");
const json = (p) => JSON.parse(read(p));

// (World monitor 2.41.1) the atlas is part of the World monitor: no version of its own on the page or in package.json,
// and no deploy script (vanadiel-map.pages.dev stays as it was at atlas 1.30.0)
test("the atlas has no version or deploy of its own", () => {
  const pkg = json("package.json");
  assert.equal(pkg.version, undefined);
  assert.equal(pkg.scripts.deploy, undefined);
  assert.doesNotMatch(read("public/index.html"), /id="version"/);
});

test("the stylesheet's expansion colours match the catalogue", () => {
  const css = read("public/style.css");
  for (const e of EXPANSIONS) {
    assert.ok(css.includes(`[data-exp="${e.key}"] { --c: ${e.color}; }`), `${e.key} colour missing from style.css`);
  }
});

test("no inline styles or scripts that the CSP would block", () => {
  const html = read("public/index.html");
  assert.doesNotMatch(html, /\sstyle="/);
  assert.doesNotMatch(html, /<script(?![^>]*\bsrc=)/);
  assert.doesNotMatch(read("public/js/app.js"), /style="/);
});

test("the area catalogue is consistent", () => {
  const data = json("public/data/zones.json");
  const ids = new Set();
  for (const z of data.zones) {
    assert.ok(!ids.has(z.id), `duplicate id ${z.id}`);
    ids.add(z.id);
    assert.ok(EXP_BY_KEY[z.exp], `${z.name}: unknown expansion ${z.exp}`);
    assert.ok(KINDS[z.kind], `${z.name}: unknown kind ${z.kind}`);
    assert.ok(z.name && z.name.trim() === z.name);
    if (z.at) {
      assert.ok(z.at[0] >= 0 && z.at[0] <= data.width && z.at[1] >= 0 && z.at[1] <= data.height, `${z.name} off the image`);
    }
    if (z.shape) assert.ok(z.at, `${z.name} has a shape but no marker spot`);
  }
  for (const z of data.zones) if (z.parent != null) assert.ok(ids.has(z.parent), `${z.name}: missing parent ${z.parent}`);
  const placed = data.zones.filter((z) => z.at).length;
  assert.ok(placed / data.zones.length > 0.9, `only ${placed} of ${data.zones.length} areas are on the map`);
});

test("every seed and point names a known area", () => {
  const areas = new Set(json("tools/areas.json").filter((a) => !a.skip).map((a) => String(a.id)));
  const places = json("tools/places.json");
  for (const id of [...Object.keys(places.seeds), ...Object.keys(places.points)]) {
    assert.ok(areas.has(id), `places.json refers to unknown area ${id}`);
  }
});

test("the tile pyramid is complete", () => {
  const info = json("public/tiles/info.json");
  for (let level = 0; level <= info.maxLevel; level++) {
    const f = 2 ** (info.maxLevel - level);
    const cols = Math.ceil(Math.ceil(info.width / f) / info.tile);
    const rows = Math.ceil(Math.ceil(info.height / f) / info.tile);
    assert.ok(existsSync(new URL(`public/tiles/${level}/${cols - 1}_${rows - 1}.${info.format}`, root)), `level ${level} incomplete`);
  }
  assert.ok(existsSync(new URL(`public/tiles/overview.${info.format}`, root)));
});

test("every NM card kind has its colour, switch colour and card tag in the stylesheet, and none hides when zoomed far out", async () => {
  const { BIG_KINDS } = await import("../public/js/mobs.js");
  const css = read("public/style.css");
  for (const k of BIG_KINDS) {
    if (k === "hnm") continue; // (the default colours)
    assert.match(css, new RegExp(`\\.kp-${k}[ ,][^}]*--k:`), `.kp-${k}`);
    assert.match(css, new RegExp(`\\.kp-f-${k}[ ,{][^}]*--k:`), `.kp-f-${k}`);
    assert.ok(!new RegExp(`data-zoom="far"\\][^{]*kp-${k}[^{]*\\{[^}]*display: none`).test(css), `${k} hidden on the far band`);
  }
  assert.ok(!/data-zoom="far"\][^{]*kp-lesser[^{]*\{[^}]*display: none/.test(css), "lesser NMs hidden on the far band");
});

test("every checkbox on the page has a tooltip in English and Japanese (1.27.0)", async () => {
  const { STRINGS } = await import("../public/js/i18n.js");
  const html = read("public/index.html");
  const boxes = [...html.matchAll(/<label([^>]*)>\s*<input type="checkbox" id="([^"]+)"/g)];
  assert.ok(boxes.length >= 20, `only ${boxes.length} checkboxes found`);
  for (const [, attrs, id] of boxes) {
    const key = attrs.match(/data-i18n-title="([^"]+)"/)?.[1];
    assert.ok(key, `${id}: no data-i18n-title on its label`);
    assert.match(attrs, /\stitle="[^"]+"/, `${id}: no title`);
    assert.ok(STRINGS[key]?.en && STRINGS[key]?.ja, `${id}: ${key} missing a language`);
  }
  assert.ok(!html.includes('type="checkbox" id="liveShow_timers"'), "the timers switch was replaced");
  assert.match(html, /<input type="checkbox" id="liveHideDown">/, "Hide NMs that are not up starts off");
});

// Palborough Mines and other dot-only areas: a click on the dot opens the area, so no mark may stand on it
test("marks in an area shown only as a dot stand beside the dot", () => {
  const css = read("public/style.css"), js = read("public/js/live-history.js") + read("public/js/live-ui.js");
  for (const c of ["live-beat", "live-mark", "live-ping", "live-ko", "live-day", "live-nm"]) {
    assert.match(css, new RegExp(`\\.${c}\\.at-dot\\b[^{]*\\{[^}]*translate\\(`), `${c} has no offset`);
    assert.ok(js.includes(c), `${c} is not drawn`);
  }
  assert.ok((js.match(/marker \? " at-dot"/g) || []).length >= 5, "the marks are not told they are on a dot");
});

// Garlaige Citadel was a 12 px dot under a route's start and the NMs' cards: hard to see and to click
test("a dungeon stands out, stays above the NMs' cards and opens from its name", () => {
  const css = read("public/style.css"), app = read("public/js/app.js");
  const z = (re) => Number(css.match(re)?.[1]);
  const dungeon = z(/#map \.marker\.k-dungeon \{ z-index: (\d+)/);
  assert.ok(dungeon > z(/\.kp\.kp-card:hover[^{]*\{[^}]*z-index: (\d+)/), "a card pointed at covers the dungeon");
  assert.ok(dungeon > z(/\.live-nms \.live-nm \{[^}]*z-index: (\d+)/), "an NM's name covers the dungeon");
  assert.match(read("public/img/icons.svg"), /id="k-cave"/);
  assert.match(app, /icons\.svg#k-cave/);
  // the name and its plate are placed by the same numbers, in the script and in the stylesheet
  const [, cave, other] = app.match(/below: z\.shape \? 0 : z\.kind === "dungeon" \? (\d+) : (\d+)/);
  for (const [sel, px] of [["\\.lbl\\.on-cave", cave], ["\\.name-hit\\.on-cave", cave], ["\\.name-hit", other], ["\\.lbl", other]]) {
    assert.match(css, new RegExp(`^${sel} \\{[^}]*translate\\(-50%, ${px}px\\)`, "m"), sel);
  }
  for (const c of ["route-stop", "route-stop.start", "route-stop.end"]) assert.ok(css.includes(`.${c}.at-dot {`), `${c} hides the mark`);
});
