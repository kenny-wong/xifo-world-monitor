import { test } from "node:test";
import assert from "node:assert/strict";
import { declutter, edgePointer, labelPriority } from "../public/js/labels.js";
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
