import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { edgeLook, fitBottom, shadowFilter } from "../public/js/pic-edge.js";

const read = (p) => readFileSync(new URL(`../public/${p}`, import.meta.url), "utf8");
const css = read("style.css");
// another page that drags the same map, where there is one
const others = ["players.css"].filter((p) => existsSync(new URL(`../public/${p}`, import.meta.url))).map(read);

test("a card's picture is drawn at its size, with room for its shadow", () => {
  const plain = edgeLook({}, 50), top = edgeLook({ top: true }, 50);
  assert.equal(plain.px, 50);
  assert.equal(plain.ratio, (50 + 2 * plain.pad) / 50);
  assert.equal(top.px, 65);
  assert.ok(top.pad > plain.pad, "the star's glow reaches farther");
  assert.equal(edgeLook({ lesser: true }, 50).px, 31);
  assert.equal(edgeLook({ voidwalker: true }, 50).px, 40);
});

test("a picture stands whole on the bottom edge of its box, in the middle", () => {
  assert.deepEqual(fitBottom(200, 100, 50), { x: 0, y: 25, w: 50, h: 25 });
  assert.deepEqual(fitBottom(100, 200, 50), { x: 12.5, y: 0, w: 25, h: 50 });
});

// the style sheet's shadow stands in until the drawn picture is ready, so both must look the same
test("the drawn shadows and sizes are the style sheet's", () => {
  const norm = (s) => s.replace(/px/g, "").replace(/\b0\./g, ".").replace(/\s+/g, "");
  const rule = (sel) => css.slice(css.indexOf(sel)).match(/filter: ([^;]+);/)[1];
  assert.equal(norm(shadowFilter(edgeLook({}, 50).shadows, 1)), norm(rule("\n.pic-cut .kp-pic {")));
  assert.equal(norm(shadowFilter(edgeLook({ top: true }, 50).shadows, 1)), norm(rule("\n.kp-top.pic-cut .kp-pic {")));
  const factor = (cls) => Number(css.match(new RegExp(`\\n\\.kp\\.kp-card\\.${cls} \\{ --sz: calc\\(var\\(--kp-s\\) \\* ([\\d.]+)\\)`))[1]);
  assert.equal(edgeLook({ top: true }, 100).px, factor("kp-top") * 100);
  assert.equal(edgeLook({ lesser: true }, 100).px, factor("kp-lesser") * 100);
  assert.equal(edgeLook({ voidwalker: true }, 100).px, factor("kp-void") * 100);
});

test("dragging does no work that only a zoom needs", () => {
  const js = read("js/viewer.js");
  assert.match(js, /if \(s !== this\.drawnScale\) \{[^}]*setProperty\("--inv"/, "--inv is written on every drag step again");
  // one layer all the time, moved in whole screen pixels; will-change blanked the map in a big window
  assert.match(js, /this\.drawnScale = s;\s*this\.panning\(false\)/);
  assert.match(js, /translate3d\(\$\{whole\(x\)\}px, \$\{whole\(y\)\}px, 0\) scale/);
  for (const sheet of [css, ...others]) assert.doesNotMatch(sheet, /\.world \{[^}]*will-change/);
  // the drag's cursor stops at .world: inherited by every mark, each press would style them all again
  for (const sheet of [css, ...others]) {
    assert.match(sheet, /#map\.dragging\.panning, #map\.dragging\.panning::after \{ cursor: grabbing; \}/);
    assert.match(sheet, /\n\.world \{ cursor: grab; \}/);
    // the cover stays for the glide after a drag, or the marks passing under the pointer flash
    assert.match(sheet, /\n#map\.panning::after \{ content: ""; position: absolute; inset: 0;/);
  }
});

test("moving the map lays no names or pictures out again", () => {
  const app = read("js/app.js"), lib = read("js/library.js");
  assert.match(app, /if \(viewer\.view\.s === laidScale\) return;\s*laidScale = viewer\.view\.s;\s*updateLabels\(\);/);
  // what is on the screen must not decide: it changes with every step of a drag
  const part = (s, from, to) => s.slice(s.indexOf(from), s.indexOf(to, s.indexOf(from)));
  for (const code of [part(app, "function updateLabels()", "function updateLinks()"), part(lib, "function avoidRings()", "// ======== "), part(lib, "api.declutter = ", "api.declutterSoon = ")]) {
    assert.ok(code.length > 200);
    assert.doesNotMatch(code, /innerWidth|innerHeight|scr\.w|viewer\.screen/);
  }
});
