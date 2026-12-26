import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { FLUSH_S, count, daysOf, trendOf } from "../lib/records.js";
import { publicId } from "../lib/status.js";
import { onRequestPost as status } from "../functions/api/status.js";
import { onRequestPost as leave } from "../functions/api/leave.js";

// Just enough of D1 over SQLite, with the real migrations.
function makeDb() {
  const db = new DatabaseSync(":memory:");
  const dir = new URL("../migrations/", import.meta.url);
  for (const f of readdirSync(dir).sort()) db.exec(readFileSync(new URL(f, dir), "utf8"));
  const prepare = (sql) => {
    let args = [];
    const run = () => {
      const st = db.prepare(sql);
      if (/^\s*SELECT/i.test(sql)) return { results: st.all(...args), meta: { changes: 0 } };
      return { results: [], meta: { changes: Number(st.run(...args).changes) } };
    };
    const s = { bind: (...a) => ((args = a), s), run: async () => run(), all: async () => run(), first: async () => run().results[0] ?? null, exec: run };
    return s;
  };
  return { raw: db, prepare, batch: async (list) => list.map((s) => s.exec()) };
}

const install = (c) => c.repeat(32);
const body = (who, more = {}) => ({ v: 1, install: install(who), name: "Ayvel", job: "RDM", sub: "WHM", lv: 24, slv: 12, zone: 103, pos: [0, 0, 0], doing: "fighting", every: 60, keep: true, stats: true, ...more });
let asked = 0; // (each from an address of its own: the flood limit goes by the real clock)
const post = (handler, env, b) => handler({ env, waitUntil: (p) => p, request: new Request("https://x.example/api", { method: "POST", headers: { "Content-Type": "application/json", "CF-Connecting-IP": String(asked++) }, body: JSON.stringify(b) }) });

test("a visit's time is counted between syncs, and written now and then", () => {
  const at = (s) => Date.parse("2026-12-26T12:00:00Z") + s * 1000;
  const prev = (more = {}) => ({ zone: 103, job: "RDM", doing: "fighting", every_s: 60, seen: new Date(at(0)).toISOString(), off: 0, stay: 0, pend: null, ...more });
  assert.deepEqual(count(null, 60, at(0)), { fresh: true, stay: 0, pend: null, book: null });
  const a = count(prev(), 60, at(60));
  assert.equal(a.stay, 60);
  assert.deepEqual(JSON.parse(a.pend), { s: 60, a: { 103: 60 }, j: { RDM: 60 }, d: { fighting: 60 } });
  const away = count(prev({ doing: "away" }), 60, at(60));
  assert.deepEqual(JSON.parse(away.pend), { s: 60, a: {}, j: {}, d: { away: 60 } }, "time away is online time, but no area or job");
  const full = count(prev({ stay: 2000, pend: JSON.stringify({ s: FLUSH_S - 60, a: { 103: 100 }, j: {} }) }), 60, at(60));
  assert.equal(full.pend, null);
  assert.deepEqual(full.book, { s: FLUSH_S, a: { 103: 160 }, j: { RDM: 60 }, d: { fighting: 60 }, stay: 2060 });
  const later = count(prev({ stay: 500, pend: JSON.stringify({ s: 120, a: {}, j: {} }) }), 60, at(4000));
  assert.deepEqual(later, { fresh: true, stay: 0, pend: null, book: { s: 120, a: {}, j: {}, d: {}, stay: 500 } }, "a long gap ends the visit");
  assert.equal(count(prev({ off: 1 }), 60, at(60)).fresh, true, "so does logging out");
  assert.equal(count(prev(), 60, at(700), 600).stay, 700, "a slower pace for everyone allows longer gaps");
});

test("the graph: an hour a value, empty hours nobody, the total carried on", () => {
  const now = Date.parse("2026-12-26T12:30:00Z");
  const since = Date.parse("2026-12-26T08:00:00Z") / 1000;
  const t = trendOf([{ hour: "2026-12-26T08", n: 3, ever: null }, { hour: "2026-12-26T10", n: 5, ever: 9 }, { hour: "2026-12-26T12", n: 4, ever: 11 }], since, now);
  assert.deepEqual(t, { age: 16200, n: [3, 0, 5, 0, 4], ever: [null, null, 9, 9, 11] });
  assert.equal(trendOf([], now / 1000 - 40 * 86400, now).n.length, 168, "seven days at most");
});

test("by the day: the most at once, and all by the day's end", () => {
  const now = Date.parse("2026-12-26T12:30:00Z");
  const d = daysOf([{ hour: "2026-12-24T01", n: 7, ever: 10 }, { hour: "2026-12-24T20", n: 4, ever: 14 }, { hour: "2026-12-26T08", n: 9, ever: null }], Date.parse("2026-12-24T01:00:00Z") / 1000, now);
  assert.deepEqual([d.n, d.ever], [[7, 0, 9], [14, 14, 14]]);
  assert.equal(d.age, 2 * 86400 + 12.5 * 3600);
  assert.equal(daysOf([], now / 1000 - 90 * 86400, now).n.length, 30, "thirty days at most");
});

test("through the routes: counted, listed, and wiped when sharing is turned off", async (t) => {
  t.mock.timers.enable({ apis: ["Date"], now: Date.parse("2026-12-27T10:00:00Z") });
  const env = { DB: makeDb() };
  const one = (sql, ...a) => env.DB.raw.prepare(sql).get(...a);
  const sync = async (who, more) => (await post(status, env, body(who, more))).json();
  const id = await publicId(install("a"));

  await sync("a");
  await sync("b", { name: "Old", stats: undefined }); // an older monitor: counted, never listed
  assert.equal(one("SELECT n FROM counters WHERE key = 'ever'").n, 2);
  for (let i = 0; i < 20; i++) {
    t.mock.timers.tick(60000);
    await sync("a");
    await sync("b", { name: "Old", stats: undefined });
  }
  assert.equal(one("SELECT n FROM counters WHERE key = 'ever'").n, 2, "counted once");
  assert.deepEqual({ ...one("SELECT board, name, s, best FROM people WHERE id = ?", id) }, { board: 1, name: "Ayvel", s: 900, best: 900 });
  assert.equal(one("SELECT s FROM tallies WHERE kind = 'a' AND key = '103'").s, 1800, "areas take everyone's time, without names");
  assert.equal(one("SELECT COUNT(*) AS n FROM people WHERE name = 'Old'").n, 0);

  t.mock.timers.tick(60000);
  await post(leave, env, { v: 1, install: install("a"), off: true }); // logged out: the rest goes in
  assert.equal(one("SELECT s FROM people WHERE id = ?", id).s, 1200);

  t.mock.timers.tick(600000);
  const reply = await sync("a");
  assert.equal(reply.ever, 2);
  assert.deepEqual(reply.records.total, [[id, "Ayvel", "RDM", 24, 1200]]);
  assert.deepEqual(reply.records.stay, [[id, "Ayvel", "RDM", 24, 1200]]);
  assert.equal(reply.records.areas[0][0], 103);
  assert.equal(reply.records.jobs[0][0], "RDM");
  assert.equal(reply.records.doing[0][0], "fighting");
  assert.ok(reply.trend.days.n.length >= 1 && reply.trend.days.ever.at(-1) === 2); // (the migration took "since" from the real clock)
  assert.equal(reply.trend.ever.at(-1), 2);
  assert.ok(reply.trend.n.at(-1) >= 1);

  await post(leave, env, { v: 1, install: install("a") }); // sharing turned off
  assert.deepEqual({ ...one("SELECT board, name, job, lv, s, best FROM people WHERE id = ?", id) }, { board: 0, name: null, job: null, lv: null, s: 0, best: 0 });
  assert.equal(one("SELECT n FROM counters WHERE key = 'ever'").n, 2, "still counted");
});

test("a monitor that stops asking to be listed is taken off", async (t) => {
  t.mock.timers.enable({ apis: ["Date"], now: Date.parse("2026-12-28T10:00:00Z") });
  const env = { DB: makeDb() };
  const id = await publicId(install("c"));
  for (let i = 0; i < 17; i++) {
    await post(status, env, body("c"));
    t.mock.timers.tick(60000);
  }
  const row = () => ({ ...env.DB.raw.prepare("SELECT board, name, s FROM people WHERE id = ?").get(id) });
  assert.equal(row().s, 900);
  await post(status, env, body("c", { stats: false }));
  assert.deepEqual(row(), { board: 0, name: null, s: 0 });
});
