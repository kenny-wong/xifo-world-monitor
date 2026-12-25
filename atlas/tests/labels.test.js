import { test } from "node:test";
import assert from "node:assert/strict";
import { clusterOffsets, placeBeside, spreadBoxes, spreadNear, declutter, edgePointer, labelPriority } from "../public/js/labels.js";
import { zoomBand } from "../public/js/view.js";

test("declutter keeps the more important of two overlapping names", () => {
  const items = [
    { key: "dungeon", x: 0, y: 0, w: 80, h: 14, prio: 3 },
    { key: "city", x: 40, y: 5, w: 80, h: 14, prio: 5 },
    { key: "far", x: 300, y: 0, w: 80, h: 14, prio: 1 },
  ];
  assert.deepEqual([...declutter(items)].sort(), ["city", "far"]);
});

test("declutter leaves a small gap between names", () => {
  const a = { key: "a", x: 0, y: 0, w: 50, h: 10, prio: 2 };
  assert.equal(declutter([a, { key: "b", x: 52, y: 0, w: 50, h: 10, prio: 1 }]).size, 1);
  assert.equal(declutter([a, { key: "b", x: 60, y: 0, w: 50, h: 10, prio: 1 }]).size, 2);
});

test("label priorities follow the zoom", () => {
  assert.ok(labelPriority("region", false, "far") > labelPriority("city", false, "far"));
  assert.equal(labelPriority("region", false, "near"), 0);
  assert.equal(labelPriority("dungeon", false, "far"), 0); // its marker is hidden that far out
  assert.ok(labelPriority("field", true, "mid") > labelPriority("region", false, "mid"));
  assert.equal(zoomBand(0.1), "far");
  assert.equal(zoomBand(0.2), "mid");
  assert.equal(zoomBand(1), "near");
});

test("edgePointer pulls an off-screen point to the screen edge, pointing at it", () => {
  assert.equal(edgePointer(100, 100, 800, 600), null);
  const right = edgePointer(5000, 300, 800, 600);
  assert.equal(Math.round(right.x), 772);
  assert.equal(Math.round(right.y), 300);
  assert.equal(right.angle, 0);
  const up = edgePointer(400, -900, 800, 600);
  assert.equal(Math.round(up.y), 28);
  assert.equal(up.angle, -90);
  const behindPanel = edgePointer(100, 450, 1600, 900, { left: 340 }); // on screen, but under the panel
  assert.equal(Math.round(behindPanel.x), 368);
  assert.equal(behindPanel.angle, 180);
});

test("(monitor 2.54.0) clusterOffsets: marks on one spot become a block round it, in order", () => {
  assert.deepEqual(clusterOffsets(1, 10), [[0, 0]], "one mark stays on the spot");
  assert.deepEqual(clusterOffsets(2, 10), [[-5, 0], [5, 0]], "two side by side");
  assert.deepEqual(clusterOffsets(3, 10), [[-5, -5], [5, -5], [0, 5]], "the last row is centred");
  const ten = clusterOffsets(10, 10);
  assert.deepEqual(ten.slice(0, 4).map((p) => p[1]), [-10, -10, -10, -10], "ten: rows of four");
  assert.deepEqual(ten.slice(8), [[-5, 10], [5, 10]]);
  const sum = ten.reduce((t, p) => [t[0] + p[0], t[1] + p[1]], [0, 0]);
  assert.equal(sum[1], -20, "(4 + 4 above and on the middle row, 2 below)");
  assert.equal(new Set(ten.map(String)).size, 10, "no two on the same place");
});

test("placeBeside: an exit's name goes to the free side of its mark, inside the picture", () => {
  const room = { x: 0, y: 0, w: 400, h: 400 }, name = { w: 80, h: 20 };
  assert.deepEqual(placeBeside([{ key: "a", x: 200, y: 200, ...name }], [], room).get("a"), [9, -10], "right when all is free");
  assert.deepEqual(placeBeside([{ key: "a", x: 390, y: 200, ...name }], [], room).get("a"), [-89, -10], "left at the right edge");
  assert.deepEqual(placeBeside([{ key: "a", x: 200, y: 200, ...name }], [{ x: 230, y: 190, w: 14, h: 14 }], room).get("a"), [-89, -10], "left of a mark in the way");
  const two = placeBeside([{ key: "a", x: 200, y: 200, ...name }, { key: "b", x: 200, y: 200, ...name }], [], room);
  assert.notDeepEqual(two.get("a"), two.get("b"), "two exits on one spot: their names apart");
});

test("placeBeside: an optional name takes a free side only, else it is left out", () => {
  const room = { x: 0, y: 0, w: 400, h: 400 }, name = { w: 80, h: 20 };
  const nm = (key, x, y) => ({ key, x, y, optional: true, ...name });
  const out = placeBeside([{ key: "exit", x: 200, y: 200, ...name }, nm("a", 200, 200)], [], room);
  assert.ok(out.has("a") && String(out.get("a")) !== String(out.get("exit")), "beside the same mark, on another side");
  const many = placeBeside(Array.from({ length: 12 }, (_, k) => nm(k, 200, 200)), [], room);
  assert.ok(many.size > 1 && many.size < 12, "twelve names on one spot: only those with a free side");
});

test("(monitor 2.53.0) spreadNear: the most important stays, the others go to the nearest free place, sideways too", () => {
  const box = (key, x, y, prio) => ({ key, x, y, w: 100, h: 20, prio });
  const out = spreadNear([box("a", 0, 0, 1), box("b", 0, 0, 9), box("c", 400, 0, 5)], 0);
  assert.deepEqual(out.get("b"), [0, 0], "the most important stays");
  assert.deepEqual(out.get("a"), [0, -20], "the nearest free place: one box height up");
  assert.deepEqual(out.get("c"), [0, 0], "one far away is not moved");
  // a column of boxes above and below: the next one goes beside it
  const col = [box("m", 0, 0, 9), ...[-1, 1].map((k) => box(`v${k}`, 0, k * 20, 8))];
  const side = spreadNear([...col, box("x", 0, 0, 1)], 0, 1);
  assert.deepEqual(side.get("x"), [-100, 0], "boxes above and below: a whole box width sideways (half still overlaps)");
  const none = spreadNear([box("p", 0, 0, 2), box("q", 0, 0, 1)], 0, 0);
  assert.deepEqual(none.get("q"), [-100, 0], "with no steps up or down it still moves sideways");
});

test("(monitor 2.44.0) spreadBoxes: the most important box stays, an overlapping one moves a box height away", () => {
  const box = (key, x, y, prio) => ({ key, x, y, w: 100, h: 20, prio });
  const out = spreadBoxes([box("a", 0, 0, 14), box("b", 50, 5, 28), box("c", 400, 0, 1)], 3);
  assert.equal(out.get("b"), 0, "the most spawns stays on its area");
  assert.equal(out.get("a"), -23, "the other goes up one box height and the gap");
  assert.equal(out.get("c"), 0, "one far away is not moved");
  const three = spreadBoxes([box(1, 0, 0, 3), box(2, 0, 0, 2), box(3, 0, 0, 1)], 0);
  assert.deepEqual([three.get(1), three.get(2), three.get(3)], [0, -20, 20]);
});
