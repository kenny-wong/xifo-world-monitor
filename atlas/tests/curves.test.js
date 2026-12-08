import { test } from "node:test";
import assert from "node:assert/strict";
import { bendPoint, crSegments, linkPath, routeChain, smoothPath } from "../public/js/curves.js";
import { borderPoint } from "../tools/catalog-build.js";

test("a bend sits beside the midpoint, to the left of the way", () => {
  assert.deepEqual(bendPoint([0, 0], [100, 0], 0.2), [50, 20]);
  assert.deepEqual(bendPoint([100, 0], [0, 0], 0.2), [50, -20]);
});

test("Catmull-Rom segments pass through every point", () => {
  const pts = [[0, 0], [10, 10], [20, 0], [30, 10]];
  const segs = crSegments(pts);
  assert.equal(segs.length, 3);
  segs.forEach(([p1, , , p2], i) => {
    assert.deepEqual(p1, pts[i]);
    assert.deepEqual(p2, pts[i + 1]);
  });
  assert.match(smoothPath(pts), /^M0 0C/);
  assert.equal((linkPath([0, 0], [100, 0], [50, 30]).match(/C/g) || []).length, 2); // through the border point
});

test("a route chain gives one path per step, through the border points", () => {
  const chain = routeChain([{ at: [0, 0] }, { at: [100, 0], via: [50, 10] }, { at: null }, { at: [200, 0] }]);
  assert.deepEqual(chain.map((c) => c.step), [1, 3]);
  assert.match(chain[0].d, /50 10/);
  assert.deepEqual(routeChain([{ at: [0, 0] }]), []);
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

test("a route step can pass through several points (both ends of a zone line)", () => {
  const chain = routeChain([{ at: [0, 0] }, { at: [100, 0], via: [[40, 5], [60, 5]] }]);
  assert.equal(chain.length, 1);
  assert.equal((chain[0].d.match(/C/g) || []).length, 3);
  assert.match(chain[0].d, /40 5C/);
  assert.match(chain[0].d, /60 5C/);
});
