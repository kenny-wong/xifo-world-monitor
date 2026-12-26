import { test } from "node:test";
import assert from "node:assert/strict";
import { linePath, niceTop, spanOf, trendShape, xAt } from "../public/js/trend.js";

test("the top of a scale is a round number", () => {
  assert.deepEqual([0, 4, 6, 21, 49, 51, 130, 900].map(niceTop), [5, 5, 10, 25, 50, 100, 200, 1000]);
});

test("one scale for both lines, two strips once the total dwarfs the online count", () => {
  const one = trendShape({ t: 7200, n: [3, 21], ever: [null, 49] });
  assert.deepEqual(one.hours, [{ t: 7200, n: 3, ever: null }, { t: 10800, n: 21, ever: 49 }]);
  assert.equal(one.split, false);
  assert.equal(one.top, 50);
  const two = trendShape({ t: 0, n: [20, 21], ever: [380, 400] });
  assert.deepEqual([two.split, two.top, two.everTop], [true, 25, 500]);
  assert.deepEqual(trendShape(null).hours, []);
});

test("a line, broken where there is no value", () => {
  assert.equal(linePath([0, 5, 10], 10, 100, 50), "M0 50L50 25L100 0");
  assert.equal(linePath([null, null, 10], 10, 100, 50), "M100 0");
  assert.equal(xAt(0, 1, 100), 100);
});

test("how long, in the two biggest parts", () => {
  assert.deepEqual(spanOf(59), ["recMins", { m: 0 }]);
  assert.deepEqual(spanOf(3 * 3600 + 120), ["recHours", { h: 3, m: 2 }]);
  assert.deepEqual(spanOf(2 * 86400 + 5 * 3600 + 59), ["recDays", { d: 2, h: 5 }]);
});
