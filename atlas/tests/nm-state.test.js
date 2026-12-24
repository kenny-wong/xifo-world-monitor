import { test } from "node:test";
import assert from "node:assert/strict";
import { campsFrom, nextUp, nmChip, timeLeft } from "../public/js/nm-state.js";

test("NM timers count down from when the monitor answered; the chip says what comes next", () => {
  assert.equal(timeLeft({ left: 100 }, 1000, 1030), 70);
  assert.equal(timeLeft({ left: 100, paused: true }, 1000, 1030), 100, "a paused timer (server off) stays");
  assert.equal(timeLeft({ left: 10 }, 1000, 1030), 0);
  assert.equal(timeLeft({}, 1000, 1030), null);
  assert.deepEqual(nmChip({ s: "up" }, 0, 0), { cls: "up", key: "nmUp", left: null });
  assert.deepEqual(nmChip({ s: "respawn", left: 7200 }, 0, 0), { cls: "respawn", key: "nmRespawn", left: 7200 });
  assert.deepEqual(nmChip({ s: "respawn", left: 7200 }, 0, 7200 - 600), { cls: "soon", key: "nmRespawn", left: 600 });
  assert.deepEqual(nmChip({ s: "respawn", left: 60 }, 0, 100), { cls: "soon", key: "nmDue", left: 0 });
  assert.deepEqual(nmChip({ s: "cooldown", left: 3600 }, 0, 0), { cls: "cooldown", key: "nmCooldown", left: 3600 });
  assert.equal(nmChip({ s: "ready" }, 0, 0).key, "nmReady");
  // (monitor 2.67.0) outside its game hours: counts down to when they start
  assert.deepEqual(nmChip({ s: "hours", left: 600, hours: [18, 6] }, 0, 100), { cls: "waiting", key: "nmHours", left: 500 });
  assert.equal(nmChip({ s: "waiting" }, 0, 0).key, "nmWaiting");
  assert.equal(nmChip({ s: "down" }, 0, 0).key, "nmDown");
  assert.equal(nmChip({ s: "unknown" }, 0, 0), null);
  assert.equal(nmChip(null, 0, 0), null);
});

test("next up: up NMs first, then the timers ending soonest", () => {
  const rows = [{ name: "a", s: "respawn", left: 500 }, { name: "b", s: "up" }, { name: "c", s: "cooldown", left: 100 },
    { name: "d", s: "down" }, { name: "e", s: "respawn", left: 50, zone: 9 }];
  assert.deepEqual(nextUp(rows, 0, 0).map((r) => r.row.name), ["b", "e", "c", "a"]);
  assert.deepEqual(nextUp(rows, 0, 0, (r) => r.zone !== 9, 2).map((r) => r.row.name), ["b", "c"]);
});

test("camping places: the top ranks with how many areas away", () => {
  const ranked = [{ zone: 1 }, { zone: 2 }, { zone: 3 }];
  const route = (a, b) => (b === 3 ? null : Array.from({ length: b + 1 }, (_, i) => ({ id: i })));
  assert.deepEqual(campsFrom(ranked, 7, route, 2), [{ zone: 1, n: 1, hops: 1 }, { zone: 2, n: 2, hops: 2 }]);
  assert.equal(campsFrom(ranked, 7, route)[2].hops, null);
  assert.equal(campsFrom(ranked, null, route)[0].hops, null);
});
