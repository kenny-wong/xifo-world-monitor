import { test } from "node:test";
import assert from "node:assert/strict";
import { marksFor, ordinals, unlockClass, unlockState } from "../public/js/unlocks.js";

test("a mark is numbered among those of its own area and kind", () => {
  const places = [{ zone: 230, kind: "home" }, { zone: 230, kind: "guide" }, { zone: 230, kind: "home" }, { zone: 231, kind: "home" }];
  assert.deepEqual(ordinals(places, (p) => `${p.zone}:${p.kind}`), [0, 0, 1, 0]);
});

test("unlocked, not yet, or not known", () => {
  const marks = { "230:home:0": 1, "230:home:1": 0 };
  assert.deepEqual([0, 1, 2].map((n) => unlockState(marks, 230, "home", n)), [true, false, null]);
  assert.equal(unlockState(undefined, 230, "home", 0), null);
  assert.deepEqual([true, false, null].map(unlockClass), ["tp-yes", "tp-no", ""]);
});

test("the list of the character you are, else the first", () => {
  const all = { Amy: { a: 1 }, Zed: { z: 1 } };
  assert.deepEqual(marksFor(all, "Zed"), { z: 1 });
  assert.deepEqual(marksFor(all, undefined), { a: 1 });
  assert.deepEqual(marksFor(undefined, "Zed"), {});
});
