import { test } from "node:test";
import assert from "node:assert/strict";
import { COLS, isGone, limiter, listOf, movedTo, paceFor, peakOf, publicId, readStatus } from "../lib/status.js";

const good = { v: 1, install: "0123456789abcdef0123456789abcdef", name: "ayvel", job: "RDM", sub: "WHM", lv: 24, slv: 12, zone: 103, pos: [-14.9, 3, 226], doing: "fighting", every: 60 };

test("a good status is taken, its position rounded to 10 yalms", () => {
  const { row, install, error } = readStatus(good);
  assert.equal(error, undefined);
  assert.equal(install, good.install);
  assert.deepEqual(row, { name: "Ayvel", job: "RDM", sub: "WHM", lv: 24, slv: 12, zone: 103, x: -10, y: 0, z: 230, doing: "fighting", every: 60, keep: 0, stats: 0 });
  assert.equal(readStatus({ ...good, keep: true }).row.keep, 1);
  assert.equal(readStatus({ ...good, name: null }).row.name, null, "anonymous");
  assert.equal(readStatus({ ...good, sub: "", slv: 0 }).row.sub, "");
  assert.ok(!Object.is(readStatus({ ...good, pos: [-1, -1, -1] }).row.x, -0));
});

test("anything else is refused", () => {
  for (const bad of [{ v: 2 }, { install: "x" }, { install: null }, { name: "<b>hi</b>" }, { name: "ab" }, { name: "a b c" }, { name: 5 }, { name: "" }, { job: "GM" }, { sub: "XXX" }, { lv: 0 }, { lv: 100 },
    { lv: "24" }, { slv: -1 }, { zone: 1.5 }, { zone: -1 }, { pos: [1, 2] }, { pos: [1, 2, null] }, { pos: [1, 2, 1e9] }, { pos: "1,2,3" }, { doing: "cheating" }, { every: 5 }, { keep: 1 }]) {
    assert.ok(readStatus({ ...good, ...bad }).error, JSON.stringify(bad));
  }
  for (const b of [null, 1, "x", []]) assert.ok(readStatus(b).error);
});

test("the id others see does not give the install id away", async () => {
  const id = await publicId(good.install);
  assert.match(id, /^[0-9a-f]{16}$/);
  assert.ok(!good.install.includes(id));
  assert.equal(await publicId(good.install), id);
});

test("the pace keeps a day of everyone's syncs within the budget", () => {
  const n = (count, every = 60, age = 0) => Array(count).fill({ every, age });
  assert.equal(paceFor([]), 180, "never faster than 3 minutes: every sync writes a row");
  assert.equal(paceFor(n(83)), 180);
  assert.equal(paceFor(n(84)), 300);
  assert.equal(paceFor(n(138)), 300);
  assert.equal(paceFor(n(416)), 900);
  assert.equal(paceFor(n(1666)), 3600);
  assert.equal(paceFor(n(5000)), 3600, "never slower than an hour");
  assert.equal(paceFor(n(400, 3600)), 180, "players who sync hourly cost little");
  assert.equal(paceFor(n(84), 100000), 180, "another budget");
  for (const c of [1, 83, 84, 200, 900, 1600]) assert.ok((c * 86400) / paceFor(n(c)) <= 40000, `${c} players`);
});

test("the pace holds steady once everyone keeps to it", () => {
  for (const count of [28, 84, 139, 200, 280, 450, 900, 1600]) {
    let pace = 180;
    const seen = [];
    for (let i = 0; i < 6; i++) {
      const at = pace; // everyone synced at some time within the last interval
      pace = paceFor(Array.from({ length: count }, (_, k) => ({ every: 60, age: (k / count) * at })));
      seen.push(pace);
    }
    assert.equal(new Set(seen.slice(1)).size, 1, `${count} players: ${seen}`);
    assert.ok((count * 86400) / pace <= 40000, `${count} players at ${pace}`);
  }
});

test("the list: old news left out, newest first, in the order of the columns", () => {
  const now = Date.parse("2026-12-23T12:00:00Z");
  const row = (id, ago, every_s = 60) => ({ id, name: "Abc", job: "WAR", sub: "", lv: 5, slv: 0, zone: 100, x: 0, y: 0, z: 0, doing: "town", every_s, seen: new Date(now - ago * 1000).toISOString() });
  const { players, pace } = listOf([row("old", 500), row("b", 100), row("a", 10), row("hourly", 8000, 3600)], now);
  assert.deepEqual(players.map((p) => p[0]), ["a", "b", "hourly"]);
  assert.equal(players[0].length, COLS.length);
  assert.equal(players[0][COLS.indexOf("age")], 10);
  assert.equal(pace, 180);
  // when everyone is asked to slow down, a row stays as long as the slower pace needs
  const many = Array.from({ length: 200 }, (_, i) => row(`p${i}`, i < 150 ? 10 : 400));
  const slow = listOf(many, now);
  assert.equal(slow.pace, 600);
  assert.equal(slow.players.length, 200);
  assert.equal(slow.players[0][COLS.indexOf("every")], 600);
  assert.ok(isGone(156, 60) && !isGone(150, 60) && !isGone(400, 60, 600));
});

test("who logged out or went quiet: a list of their own for a day, only when their monitor asked for it", () => {
  const now = Date.parse("2026-12-23T12:00:00Z");
  const row = (id, ago, more = {}) => ({ id, name: "Abc", job: "WAR", sub: "", lv: 5, slv: 0, zone: 100, x: 0, y: 0, z: 0, doing: "town", every_s: 60, keep: 1, off: 0, seen: new Date(now - ago * 1000).toISOString(), ...more });
  const { players, offline } = listOf([row("on", 10), row("quiet", 5000), row("left", 130, { off: 1 }), row("dayago", 86400, { off: 1 }), row("almost", 86300), row("older", 5000, { keep: 0 })], now);
  assert.deepEqual(players.map((p) => p[0]), ["on"]);
  assert.deepEqual(offline.map((p) => p[0]), ["left", "quiet", "almost"]);
  assert.equal(offline[0].length, COLS.length);
  assert.equal(listOf(Array.from({ length: 200 }, (_, i) => row(`p${i}`, 10, { off: 1 })), now).pace, 180, "they do not slow anyone down");
});

test("too many requests from one address in a minute are refused, then allowed again", () => {
  let t = 1e6;
  const allow = limiter(3, 60000, () => t);
  assert.deepEqual([1, 2, 3, 4].map(() => allow("a")), [true, true, true, false]);
  assert.equal(allow("b"), true);
  t += 60000;
  assert.equal(allow("a"), true);
});

test("monitors are only sent to another plain https address", () => {
  assert.equal(movedTo("https://new.example/", "old.example"), "https://new.example");
  assert.equal(movedTo(" https://new.example ", "old.example"), "https://new.example");
  for (const bad of ["", undefined, "http://new.example", "https://old.example", "https://new.example/x", "https://u:p@new.example", "new.example"]) assert.equal(movedTo(bad, "old.example"), null, String(bad));
});

test("how many play is counted for the most-at-once, past what the list holds", () => {
  const now = Date.parse("2026-12-24T12:00:00Z");
  const row = (i, more) => ({ id: `p${i}`, every_s: 60, seen: "2026-12-24T11:59:50Z", off: 0, keep: 1, ...more });
  const rows = Array.from({ length: 2005 }, (_, i) => row(i));
  const all = listOf([...rows, row("off", { off: 1 }), row("old", { seen: "2026-12-24T09:00:00Z" })], now);
  assert.equal(all.count, 2005, "not the logged out, not the gone quiet");
  assert.equal(all.players.length, 2000);
});

test("the most at once goes out as a number and how long ago", () => {
  const now = Date.parse("2026-12-24T12:00:00Z");
  assert.deepEqual(peakOf({ n: 3, at: "2026-12-24T11:00:00Z" }, { n: 9, at: "2026-12-23T12:00:00Z" }, now), { day: [3, 3600], ever: [9, 86400] });
  assert.deepEqual(peakOf(undefined, undefined, now), { day: null, ever: null });
});
