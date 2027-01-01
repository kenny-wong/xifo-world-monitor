import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { JOIN, frameRegion, framedAreas, regionFrame, regionFrames, ringArea } from "../public/js/region-frames.js";

const data = JSON.parse(readFileSync(new URL("../public/data/zones.json", import.meta.url), "utf8"));
const box = (x, y, w, h) => [[[x, y], [x + w, y], [x + w, y + h], [x, y + h]]];
const inside = ([x, y], rings) => rings.reduce((on, r) => r.reduce((o, [ax, ay], i) => {
  const [bx, by] = r[(i + 1) % r.length];
  return ay > y !== by > y && x < ax + ((y - ay) / (by - ay)) * (bx - ax) ? !o : o;
}, on), false);

test("one area's frame follows its outline", () => {
  const [ring, ...rest] = regionFrame([box(1000, 1000, 400, 300)]);
  assert.equal(rest.length, 0);
  assert.ok(Math.abs(ringArea(ring) - 120000) < 8000, String(ringArea(ring)));
  for (const [x, y] of ring) assert.ok(x > 985 && x < 1415 && y > 985 && y < 1315, `${x} ${y}`);
});

test("areas a small gap apart share a frame, those far apart get one each", () => {
  const a = box(1000, 1000, 400, 300);
  const near = regionFrame([a, box(1400 + JOIN, 1000, 400, 300)]);
  assert.equal(near.length, 1);
  assert.ok(inside([1400 + JOIN / 2, 1150], near), "the gap is in the frame");
  assert.equal(regionFrame([a, box(1400 + JOIN * 3, 1000, 400, 300)]).length, 2);
});

test("where two regions meet, both frames take the line half way between them", () => {
  const a = [box(1000, 1000, 400, 300)], b = [box(1440, 1000, 400, 300)];
  const right = Math.max(...regionFrame(a, b).flat().map((p) => p[0])), left = Math.min(...regionFrame(b, a).flat().map((p) => p[0]));
  assert.ok(right <= 1424 && left >= 1416, `${right} ${left}`);
  // another region's area inside a gap is not taken in
  const split = regionFrame([box(1000, 1000, 200, 300), box(1300, 1000, 200, 300)], [box(1210, 1000, 80, 300)]);
  assert.ok(!inside([1250, 1150], split));
});

test("a region without drawn areas has no frame, and a past region is part of today's", () => {
  assert.deepEqual(regionFrame([]), []);
  assert.equal(frameRegion({ region: "The Derfland Front" }), "Derfland");
  assert.equal(frameRegion({ region: "Ronfaure" }), "Ronfaure");
  assert.equal(frameRegion({}), null);
  assert.deepEqual([...framedAreas([{ region: "Dynamis" }, { shape: box(0, 0, 9, 9) }])], []);
});

test("on the real map every region with drawn areas is framed, round the middle of each of its areas", () => {
  const areas = framedAreas(data.zones), frames = new Map(regionFrames(data.zones));
  assert.deepEqual([...frames.keys()].sort(), [...areas.keys()].sort());
  const missed = [];
  for (const [region, list] of areas) {
    assert.ok(frames.get(region).some((r) => ringArea(r) > 0), region);
    for (const z of list) if (inside(z.at, z.shape) && !inside(z.at, frames.get(region))) missed.push(z.name);
  }
  assert.deepEqual(missed, []);
});
