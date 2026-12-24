import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { readWalk } from "../public/js/walk.js";

// walk.bin's bytes for { zone: { points: [[x, y, z, map]], edges: [[from, to, yalms, oneWay]], spots: [[x, y, z]] } }
function file(areas) {
  const bytes = [0x57, 0x4c, 0x4b, 0x31];
  const u16 = (v) => bytes.push(v & 255, (v >> 8) & 255);
  const steps = (values) => values.forEach((v, i) => u16((v - (values[i - 1] || 0)) & 65535));
  const u32 = (v) => (u16(v & 65535), u16(v >>> 16));
  const q = (v) => u16(Math.round(v * 4) & 65535);
  u16(Object.keys(areas).length);
  for (const [zone, { points, edges = [], spots = [] }] of Object.entries(areas)) {
    u16(Number(zone));
    u32(points.length), u32(edges.length), u32(spots.length);
    for (const k of [0, 1, 2]) steps(points.map((p) => p[k]));
    points.forEach((p) => bytes.push(p[3] || 0));
    steps(edges.map((e) => e[0]));
    edges.forEach((e) => u16((e[1] - e[0]) & 65535));
    edges.forEach((e) => u16(e[2]));
    edges.forEach((e) => bytes.push(e[3] ? 1 : 0));
    spots.forEach((s) => s.forEach(q));
  }
  return Uint8Array.from(bytes).buffer;
}

// a corridor that doubles back: east along z 0, up, and west again along z 40
const bend = { points: [[0, 0, 0], [100, 0, 0], [100, 0, 40], [0, 0, 40]], edges: [[0, 1, 100], [1, 2, 40], [2, 3, 100]] };
const at = (x, z, more = {}) => ({ x, z, ...more });

test("the walk goes the long way round, not through the wall", () => {
  const w = readWalk(file({ 7: bend }));
  const far = w.yalms(7, at(0, 0), at(0, 40));
  assert.ok(Math.abs(far - 240 * 0.88) < 0.5, String(far));
  assert.ok(Math.abs(w.yalms(7, at(0, 40), at(0, 0)) - far) < 0.5); // and back
});

test("two places near each other at one height are a straight line", () => {
  const w = readWalk(file({ 7: bend }));
  assert.equal(w.yalms(7, at(0, 0), at(6, 8)), 10);
});

test("no data: null; ground that does not join: Infinity", () => {
  const w = readWalk(file({ 7: { points: [[0, 0, 0], [100, 0, 0]] } }));
  assert.equal(w.yalms(8, at(0, 0), at(100, 0)), null);
  assert.equal(w.yalms(7, at(0, 0), at(900, 900)), null); // off the area's ground
  assert.equal(w.yalms(7, at(0, 0), at(100, 0)), Infinity);
  assert.equal(w.has(7), true);
});

test("a jump down goes one way only", () => {
  const w = readWalk(file({ 7: { points: [[0, -20, 0], [50, 0, 0]], edges: [[0, 1, 60, true]] } }));
  assert.ok(w.yalms(7, at(0, 0, { y: -20 }), at(50, 0, { y: 0 })) < Infinity);
  assert.equal(w.yalms(7, at(50, 0, { y: 0 }), at(0, 0, { y: -20 })), Infinity);
});

// two floors over each other, joined by stairs far away
const floors = {
  points: [[0, -30, 0, 2], [0, 0, 0, 1], [200, 0, 0, 1]],
  edges: [[1, 2, 200], [0, 1, 410]], // from the upper floor: down the stairs first
  spots: [[0, -30, 0]],
};

test("the floor comes from the height, the map, or an exit or crystal there", () => {
  const w = readWalk(file({ 7: floors }));
  const goal = at(200, 0, { y: 0 });
  assert.ok(Math.abs(w.yalms(7, at(1, 0, { y: -30 }), goal) - 610 * 0.88) < 5);
  assert.ok(Math.abs(w.yalms(7, at(1, 0, { map: 2 }), goal) - 610 * 0.88) < 5);
  assert.ok(Math.abs(w.yalms(7, at(1, 0, { y: 0 }), goal) - 199) < 2);
  assert.ok(w.yalms(7, at(1, 0), goal) > 500); // nothing told: the crystal there says the upper floor
  const open = readWalk(file({ 7: { ...floors, spots: [] } }));
  assert.ok(open.yalms(7, at(1, 0), goal) < 210); // nothing to go by: the shorter floor
});

test("the area's points are looked through once for a place, however often it is asked about", () => {
  const points = Array.from({ length: 200 }, (_, i) => [i, 0, 0]);
  const w = readWalk(file({ 7: { points, edges: points.slice(1).map((_, i) => [i, i + 1, 1]) } }));
  let reads = 0;
  const goal = { get x() { return reads++, 150; }, z: 0 };
  const first = w.yalms(7, at(0, 0), goal);
  assert.ok(reads >= 200, String(reads));
  reads = 0;
  assert.equal(w.yalms(7, at(0, 0), goal), first);
  w.yalms(7, at(20, 0), goal); // from another place too
  assert.ok(reads < 20, String(reads));
});

test("a file that is no walk file is refused", () => {
  assert.throws(() => readWalk(new ArrayBuffer(8)));
});

// Palborough Mines, the real data: the crystal is 180 yalms off in a straight line, and far round by the tunnels
test("the built data: the Mines' long way to the home point", (t) => {
  let bytes;
  try {
    bytes = gunzipSync(readFileSync(new URL("../public/game/walk.bin.gz", import.meta.url)));
  } catch {
    return t.skip("no built data here");
  }
  const w = readWalk(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length));
  const far = w.yalms(143, at(260, -50, { y: -32, map: 3 }), at(109, -147));
  assert.ok(far > 700 && far < 1000, String(far));
});
