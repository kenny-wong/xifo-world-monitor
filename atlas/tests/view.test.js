import { test } from "node:test";
import assert from "node:assert/strict";
import {
  MAX_SCALE, centreOn, clampView, fitView, formatHash, levelFor, parseHash, screenToWorld,
  visibleTiles, viewForBox, worldToScreen, zoomAt, zoomWithin,
} from "../public/js/view.js";

const world = { w: 14400, h: 6000 };
const screen = { w: 1440, h: 900 };
const info = { width: 14400, height: 6000, tile: 512, maxLevel: 5 };

test("fitView shows the whole world, centred", () => {
  const v = fitView(world, screen, 1);
  assert.equal(v.s, 0.1);
  assert.equal(v.x, 0);
  assert.equal(v.y, (900 - 600) / 2);
});

test("zooming past the limits leaves the map where it is", () => {
  const world = { w: 14400, h: 6000 }, screen = { w: 1000, h: 600 };
  const v = { x: -20000, y: -9000, s: MAX_SCALE };
  for (const k of [1.5, 10]) {
    const out = clampView(zoomWithin(v, k, 700, 200, world, screen), world, screen);
    assert.deepEqual(out, v);
  }
  // part-way to the limit: stops at it, cursor point still fixed
  const w = { x: -15000, y: -6000, s: MAX_SCALE * 0.8 };
  const z = zoomWithin(w, 2, 300, 400, world, screen);
  assert.equal(z.s, MAX_SCALE);
  const a = screenToWorld(w, 300, 400), b = screenToWorld(z, 300, 400);
  assert.ok(Math.abs(a.x - b.x) < 1e-6 && Math.abs(a.y - b.y) < 1e-6);
});

test("zoomAt keeps the point under the cursor still", () => {
  const v = { x: 30, y: -40, s: 0.2 };
  const before = screenToWorld(v, 500, 300);
  const after = screenToWorld(zoomAt(v, 2.5, 500, 300), 500, 300);
  assert.ok(Math.abs(before.x - after.x) < 1e-9 && Math.abs(before.y - after.y) < 1e-9);
});

test("screen and world conversions are inverses", () => {
  const v = { x: 12, y: 34, s: 0.37 };
  const w = screenToWorld(v, 200, 100);
  const p = worldToScreen(v, w.x, w.y);
  assert.ok(Math.abs(p.x - 200) < 1e-9 && Math.abs(p.y - 100) < 1e-9);
});

test("clampView limits the scale and keeps the map on screen", () => {
  assert.equal(clampView({ x: 0, y: 0, s: 99 }, world, screen).s, MAX_SCALE);
  const tiny = clampView({ x: 5000, y: 5000, s: 0.001 }, world, screen);
  assert.ok(tiny.s >= 0.05 && tiny.s < 0.06);
  assert.equal(tiny.x, screen.w - world.w * tiny.s); // kept wholly on screen when smaller than it
  const far = clampView({ x: 99999, y: -99999, s: 1 }, world, screen);
  assert.equal(far.x, screen.w / 2);
  assert.equal(far.y, screen.h / 2 - world.h);
});

test("centreOn and viewForBox put the target in the middle", () => {
  const v = centreOn(7000, 3000, 0.5, screen);
  const c = screenToWorld(v, 720, 450);
  assert.deepEqual([c.x, c.y], [7000, 3000]);
  const b = viewForBox({ x: 1000, y: 1000, w: 400, h: 200 }, screen, 0.5, 10);
  assert.equal(b.s, Math.min(1440 * 0.5 / 400, 900 * 0.5 / 200));
});

test("levelFor picks a level at least as sharp as the screen", () => {
  assert.equal(levelFor(1, 1, 5), 5);
  assert.equal(levelFor(0.5, 1, 5), 4);
  assert.equal(levelFor(0.4, 1, 5), 4);
  assert.equal(levelFor(0.25, 2, 5), 4);
  assert.equal(levelFor(0.01, 1, 5), 0);
  assert.equal(levelFor(3, 2, 5), 5);
});

test("visibleTiles covers the screen and stays inside the image", () => {
  const all = visibleTiles({ x: 0, y: 0, s: 0.1 }, screen, info, 5, 0);
  assert.equal(all.length, Math.ceil(14400 / 512) * Math.ceil(6000 / 512));
  const last = all.at(-1);
  assert.equal(last.x + last.w, 14400);
  assert.equal(last.y + last.h, 6000);
  const some = visibleTiles({ x: -5000, y: -2000, s: 1 }, screen, info, 5, 0);
  assert.ok(some.length > 0 && some.length < all.length);
  for (const t of some) assert.ok(t.x < 5000 + 1440 && t.x + t.w > 5000);
  const low = visibleTiles({ x: 0, y: 0, s: 0.1 }, screen, info, 2, 0);
  assert.equal(low[0].f, 8);
});

test("hash round-trips the view, area and expansions", () => {
  const h = formatHash({ cx: 7000.4, cy: 2999.6, s: 0.23456, area: 102, exps: ["original", "zilart"] });
  assert.equal(h, "#@7000,3000,0.2346&a=102&e=original.zilart");
  assert.deepEqual(parseHash(h), { cx: 7000, cy: 3000, s: 0.2346, area: 102, exps: ["original", "zilart"] });
  assert.deepEqual(parseHash("#e="), { exps: [] });
});

test("parseHash ignores junk", () => {
  assert.deepEqual(parseHash("#@1,2,0&a=x&e=<script>&foo"), {});
  assert.deepEqual(parseHash(""), {});
  assert.deepEqual(parseHash(undefined), {});
});

test("the panel's width stays between 280 and 720 px and leaves room for the map", async () => {
  const { PANEL_WIDTH, panelWidth } = await import("../public/js/view.js");
  assert.equal(panelWidth(500, 1600), 500);
  assert.equal(panelWidth(100, 1600), 280);
  assert.equal(panelWidth(2000, 1600), 720);
  assert.equal(panelWidth(700, 800), 640); // 160 px of map stay visible
  assert.equal(panelWidth("junk", 1600), PANEL_WIDTH);
});

test("the info card is wide enough for its map by default and can be dragged from 300 to 900 px", async () => {
  const { INFO_WIDTH, infoWidth } = await import("../public/js/view.js");
  assert.equal(infoWidth(undefined, 1600), INFO_WIDTH);
  assert.ok(INFO_WIDTH >= 440);
  assert.equal(infoWidth(100, 1600), 300);
  assert.equal(infoWidth(2000, 1600), 900);
  assert.equal(infoWidth(800, 900), 740); // 160 px of map stay visible
});

test("the address keeps a route's destination with its start area", async () => {
  const { formatHash, parseHash } = await import("../public/js/view.js");
  const h = formatHash({ cx: 10, cy: 20, s: 0.5, area: 100, route: 256 });
  assert.equal(h, "#@10,20,0.5&a=100&r=256");
  assert.equal(parseHash(h).route, 256);
  assert.equal(formatHash({ cx: 10, cy: 20, s: 0.5, area: null, route: 256 }).includes("r="), false);
});

test("the map opens on the user's chosen view: the lands from Tavnazia to Aht Urhgan beside the panel", async () => {
  const { START_BOX, startView, PANEL_WIDTH, INFO_WIDTH, screenToWorld } = await import("../public/js/view.js");
  assert.equal(PANEL_WIDTH, 460);
  assert.equal(INFO_WIDTH, 555);
  // on the screen it was chosen on (2531 x 1242 CSS px, panel edge at 473) it gives back that view
  const v = startView({ w: 2531, h: 1242 }, 473);
  assert.ok(Math.abs(v.s - 0.2418) < 0.001, String(v.s));
  const tl = screenToWorld(v, 473, 0), br = screenToWorld(v, 2531, 1242);
  assert.ok(Math.abs(tl.x - START_BOX.x) < 2 && Math.abs(tl.y - START_BOX.y) < 2);
  assert.ok(Math.abs(br.x - (START_BOX.x + START_BOX.w)) < 2 && Math.abs(br.y - (START_BOX.y + START_BOX.h)) < 2);
  // a window a little smaller or larger keeps that zoom, centred the same in the space right of the panel
  for (const scr of [{ w: 2400, h: 1150 }, { w: 3000, h: 1500 }]) {
    const n = startView(scr, 473);
    assert.equal(n.s, 0.2418);
    const c = screenToWorld(n, 473 + (scr.w - 473) / 2, scr.h / 2);
    assert.ok(Math.abs(c.x - (START_BOX.x + START_BOX.w / 2)) < 1 && Math.abs(c.y - (START_BOX.y + START_BOX.h / 2)) < 1);
  }
  // a phone zooms out, though not all the way to the whole box
  const p = startView({ w: 390, h: 844 }, 0);
  assert.ok(p.s < 0.1 && p.s * START_BOX.w <= 390 * 1.25 + 0.5);
});
