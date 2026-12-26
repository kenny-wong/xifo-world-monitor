import { test } from "node:test";
import assert from "node:assert/strict";
import { busyHours, linePath, newSince, niceTop, pick, spanOf, tidy, trendShape, xAt } from "../public/js/trend.js";

test("the top of a scale is a round number", () => {
  assert.deepEqual([0, 4, 6, 21, 49, 51, 130, 900].map(niceTop), [5, 5, 10, 25, 50, 100, 200, 1000]);
});

test("one scale for both lines, two strips once the total dwarfs the online count", () => {
  const one = trendShape({ t: 7200, n: [3, 21], ever: [null, 49] });
  assert.deepEqual(one.points, [{ t: 7200, n: 3, ever: null }, { t: 10800, n: 21, ever: 49 }]);
  assert.equal(one.split, false);
  assert.equal(one.top, 50);
  const two = trendShape({ t: 0, n: [20, 21], ever: [380, 400] });
  assert.deepEqual([two.split, two.top, two.everTop], [true, 25, 500]);
  assert.deepEqual(trendShape(null).points, []);
});

test("the last day and week by the hour, the month by the day", () => {
  const n = Array.from({ length: 100 }, (_, i) => i);
  const trend = tidy({ t: 36001, n, ever: n, days: { t: 86399, n: [3, 4], ever: [null, 9] } });
  assert.equal(trend.t, 36000, "a second off is put right");
  const hourOf = (t) => Math.floor(t / 3600) % 24, day = pick(trend, "24h", hourOf);
  assert.deepEqual([day.n.length, day.t, pick(trend, "7d").n.length], [24, 36000 + 76 * 3600, 100]);
  assert.equal(pick(trend, "7d").usual, undefined, "only the day view says what is usual");
  assert.deepEqual(pick(trend, "30d"), { t: 86400, n: [3, 4], ever: [null, 9], step: 86400 });
  assert.equal(trendShape(pick(trend, "30d")).points[1].t, 172800);
  assert.equal(pick(tidy({ t: 0, n: [1], ever: [1], days: null }), "30d").n.length, 1, "no days sent: the hours");
  assert.equal(tidy(null), null);
});

test("the day view: what is usual at each of its hours, and the busiest hour", () => {
  const hourOf = (t) => Math.floor(t / 3600) % 24;
  const n = Array.from({ length: 72 }, (_, i) => (i % 24 === 20 ? 30 : 2));
  const day = pick({ t: 0, n, ever: n.map(() => null) }, "24h", hourOf);
  assert.equal(day.best, 20);
  assert.deepEqual([day.usual.length, day.usual[20], day.usual[3]], [24, 30, 2]);
  assert.equal(trendShape(day).points[20].usual, 30);
  assert.equal(trendShape({ t: 0, n: [1], ever: [null], usual: [40] }).top, 50, "the bars fit under the top");
  assert.equal(pick({ t: 0, n: [1, 2], ever: [1, 1] }, "24h", hourOf).usual, undefined, "not before a day is known");
});

test("the best hour of the day, once there is a day of them", () => {
  const hourOf = (t) => Math.floor(t / 3600) % 24;
  assert.equal(busyHours({ t: 0, n: Array(24).fill(5) }, hourOf), null, "the hour going on does not count");
  const n = Array.from({ length: 49 }, (_, i) => (i % 24 === 20 ? 10 + i / 24 : 2));
  const b = busyHours({ t: 0, n }, hourOf);
  assert.equal(b.best, 20);
  assert.equal(b.avg[3], 2);
  assert.equal(b.days, 2);
});

test("new since this morning", () => {
  const trend = { t: 0, n: [1, 1, 1, 1], ever: [null, 40, 44, 47] };
  assert.equal(newSince(trend, 49, 2 * 3600), 9, "less those by the end of the hour before");
  assert.equal(newSince(trend, 49, 3 * 3600 + 1800), 5, "a morning that begins inside an hour (half-hour time zones)");
  assert.equal(newSince(trend, 49, 3600), null, "not counted then");
  assert.equal(newSince(trend, 49, -7200), null);
  assert.equal(newSince(trend, null, 7200), null);
});

test("a line, broken where there is no value", () => {
  assert.equal(linePath([0, 5, 10], 10, 100, 50), "M0 50L50 25L100 0");
  assert.equal(linePath([null, null, 10], 10, 100, 50), "M100 0");
  assert.equal(xAt(0, 1, 100), 100);
  assert.equal(linePath([10, 10], 10, 100, 50, true), "M25 0L75 0", "in the middle of the columns");
});

test("how long, in the two biggest parts", () => {
  assert.deepEqual(spanOf(59), ["recMins", { m: 0 }]);
  assert.deepEqual(spanOf(3 * 3600 + 120), ["recHours", { h: 3, m: 2 }]);
  assert.deepEqual(spanOf(2 * 86400 + 5 * 3600 + 59), ["recDays", { d: 2, h: 5 }]);
});
