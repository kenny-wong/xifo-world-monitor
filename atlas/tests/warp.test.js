import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { MANY_BOTS, nextAreas, scatter, warpEvents } from "../public/js/warp.js";

const read = (p) => readFileSync(new URL(`../public/${p}`, import.meta.url), "utf8");
const next = nextAreas(JSON.parse(read("data/zones.json")));
const rows = (...list) => new Map(list.map(([id, zone, off]) => [id, { id, zone, off: !!off }]));
const said = (was, is) => warpEvents(was, is, next).map((e) => `${e.id} ${e.dir} ${e.why}`);

test("next areas: zone lines, boats and airships and their rides, never a maw", () => {
  const near = (a, b) => next.get(a)?.has(b) === true && next.get(b)?.has(a) === true;
  assert.ok(near(230, 100), "Southern San d'Oria and West Ronfaure");
  assert.ok(near(248, 249) && near(248, 220), "Selbina, Mhaura and the ship between them");
  assert.ok(near(246, 236) && near(246, 224), "the Bastok airship");
  assert.ok(!near(230, 246), "no way on foot from San d'Oria to Jeuno's port");
  assert.ok(!near(105, 84), "a maw is a warp");
});

test("walking into the next area or staying in one shows nothing", () => {
  assert.deepEqual(said(rows(["a", 230]), rows(["a", 230])), []);
  assert.deepEqual(said(rows(["a", 230]), rows(["a", 100])), []);
  assert.deepEqual(said(rows(["a", 248]), rows(["a", 220])), [], "on the ship");
});

test("turning up in an area that does not connect: away at the old spot, here at the new one", () => {
  const events = warpEvents(rows(["a", 103]), rows(["a", 243]), next);
  assert.deepEqual(events.map((e) => [e.dir, e.why, e.row.zone]), [["out", "moved", 103], ["in", "moved", 243]]);
});

test("logging in, logging out, sharing off", () => {
  assert.deepEqual(said(rows(), rows(["a", 100])), ["a in online"]);
  assert.deepEqual(said(rows(["a", 100, true]), rows(["a", 243])), ["a in online"], "back from offline, wherever that is");
  assert.deepEqual(said(rows(["a", 100]), rows(["a", 100, true])), ["a out loggedOut"]);
  assert.deepEqual(said(rows(["a", 100]), rows()), ["a out left"]);
  assert.deepEqual(said(rows(["a", 100, true]), rows()), [], "an offline row that goes is not news");
  assert.deepEqual(said(rows(["a", 100, true]), rows(["a", 100, true])), []);
});

test("a wave is scattered over 1.3 seconds, the same each time", () => {
  const all = Array.from({ length: MANY_BOTS * 5 }, (_, i) => scatter(i));
  assert.ok(all.every((d) => d >= 0 && d <= 1.3));
  assert.ok(new Set(all).size > 50);
  assert.equal(scatter(7), scatter(7));
});

test("the page: no light in the example or with animations off, none of it in style attributes", () => {
  const page = read("js/players.js");
  assert.match(page, /EXAMPLE \|\| window\.matchMedia\("\(prefers-reduced-motion: reduce\)"\)/);
  assert.doesNotMatch(page, /style="/);
});
