import { test } from "node:test";
import assert from "node:assert/strict";
import { publicId } from "../lib/status.js";
import { onRequestPost as status } from "../functions/api/status.js";
import { onRequestPost as leave } from "../functions/api/leave.js";
import { body, install, makeDb, post } from "./d1.js";

// Each test gets a day of its own and a database of its own; sync(who) is one monitor's turn.
function start(t, day) {
  t.mock.timers.enable({ apis: ["Date"], now: Date.parse(`2027-01-${day}T10:00:00Z`) });
  const env = { DB: makeDb() };
  const sync = async (who, more) => (await post(status, env, body(who, more))).json();
  const ran = (pattern) => env.DB.log.filter((sql) => pattern.test(sql)).length;
  const pass = (seconds) => t.mock.timers.tick(seconds * 1000);
  return { env, sync, ran, pass };
}

const LIST = /FROM players WHERE hidden = 0 AND \(seen > \?/;
const RECORDS = /FROM tallies WHERE kind = \?/;
const TIDY = /^DELETE FROM players WHERE hidden = 0 AND \(keep/;

test("a sync within the minute reads one row of its own and the kept copies, no more", async (t) => {
  const { env, sync, pass } = start(t, "01");
  await sync("a", { name: "Abe" });
  await sync("b", { name: "Bea" });
  pass(20);
  env.DB.log.length = 0;
  const reply = await sync("a", { name: "Abe" });
  assert.deepEqual(env.DB.log.map((sql) => sql.split(" ").slice(0, 3).join(" ")), ["SELECT name, job,", "SELECT key, at,", "INSERT INTO players"]);
  assert.equal(reply.players.length, 2);
  assert.equal(reply.held, 20, "the list says how old it is");
  assert.equal(reply.ever, 1, "the total ever is part of the graph: the newcomer is in it at the next quarter hour");
  pass(900);
  assert.equal((await sync("a", { name: "Abe" })).ever, 2);
});

test("the list is made once a minute for everyone, and someone new is in it at once", async (t) => {
  const { sync, ran, pass } = start(t, "02");
  await sync("a");
  assert.equal(ran(LIST), 1);
  pass(20);
  const b = await sync("b", { name: "Bea" });
  assert.equal(ran(LIST), 2, "made again: it did not have them");
  assert.ok(b.players.some((p) => p[0] === b.you));
  for (let i = 0; i < 6; i++) {
    pass(20);
    await sync("a");
    await sync("b", { name: "Bea" });
  }
  assert.equal(ran(LIST), 4, "twice more in two minutes");
});

test("while one sync makes the list, the others take the old one", async (t) => {
  const { env, sync, ran, pass } = start(t, "03");
  await sync("a");
  pass(61);
  env.DB.raw.prepare("UPDATE cache SET claim = ? WHERE key = 'list'").run(Date.now() - 5000); // another is at it
  const reply = await sync("a");
  assert.equal(ran(LIST), 1);
  assert.equal(reply.held, 61);
  pass(31); // it never finished
  assert.equal((await sync("a")).held, 0);
  assert.equal(ran(LIST), 2);
});

test("a hidden player does not have the list made at every sync", async (t) => {
  const { env, sync, ran, pass } = start(t, "04");
  await sync("a");
  await sync("h", { name: "Hid" });
  env.DB.raw.prepare("UPDATE players SET hidden = 1 WHERE name = 'Hid'").run();
  pass(61);
  await sync("a");
  const made = ran(LIST);
  for (let i = 0; i < 2; i++) {
    pass(20);
    await sync("h", { name: "Hid" });
  }
  assert.equal(ran(LIST), made);
});

test("the graph and the records are made every quarter of an hour", async (t) => {
  const { sync, ran, pass } = start(t, "05");
  await sync("a");
  for (let i = 0; i < 14; i++) {
    pass(60);
    await sync("a");
  }
  assert.equal(ran(RECORDS), 3, "areas, jobs and activities, once");
  pass(60);
  const reply = await sync("a");
  assert.equal(ran(RECORDS), 6);
  assert.equal(reply.aged, 0);
});

test("sharing turned off, or leaving the records: the name goes from the kept copies at once", async (t) => {
  const { env, sync, pass } = start(t, "06");
  for (let i = 0; i < 76; i++) { // (past the hourly booking and the next making of the records)
    await sync("a");
    await sync("c", { name: "Cid" });
    pass(60);
  }
  const names = (reply) => reply.records.total.map((r) => r[1]).sort();
  assert.deepEqual(names(await sync("b", { name: "Bea" })), ["Ayvel", "Cid"]);

  await post(leave, env, { v: 1, install: install("a") });
  pass(20);
  const after = await sync("b", { name: "Bea" });
  assert.deepEqual(names(after), ["Cid"]);
  const gone = await publicId(install("a"));
  assert.ok(!after.players.some((p) => p[0] === gone), "off the list too");

  pass(20);
  assert.deepEqual(names(await sync("c", { name: "Cid", stats: false })), [], "their own answer already without them");
});

test("old rows are tidied once an hour, whoever syncs", async (t) => {
  const { sync, ran, pass } = start(t, "07");
  await sync("a");
  await sync("b", { name: "Bea" });
  assert.equal(ran(TIDY), 1);
  pass(3599);
  await sync("a");
  assert.equal(ran(TIDY), 1);
  pass(1);
  await sync("b", { name: "Bea" });
  assert.equal(ran(TIDY), 2);
});
