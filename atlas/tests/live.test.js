import { test } from "node:test";
import assert from "node:assert/strict";
import {
  campsFrom, eventLine, flatPoints, heading, heatColor, heatLevel, heatOnMap, heatOnWorld, heatPalette, heatRgba, heatStrength, HEAT_RAMP, hoursText,
  lastEvents, lastSeen, nextUp, nmChip, nmKey, pickMe, playAxis, polyPath, rangeOf, replayAt, servedByMonitor, shortTime, timeLeft, toPlay, toTime,
  trailOnMap, trailOnWorld, worldSpot, dropZoningPoints, nmJourneys, beatGroups, levelText,
  dayStarts, replayDays, RP_SPEEDS, skipStep, stepSpeed, stillSpans,
} from "../public/js/live.js";

const fitted = { id: 100, fit: [0.3, 1000, -0.3, 500], at: [1000, 500], shape: [[[900, 400], [1100, 400], [1100, 600], [900, 600]]] };
const drawn = { id: 101, at: [2000, 2000], shape: [[[1900, 1900], [2100, 1900], [2100, 2100], [1900, 2100]]] };
const marker = { id: 102, at: [3000, 3000] };
const aby = { id: 215, at: [1000, 500], layoutFit: [0.3, 1000, -0.3, 500] };
const byId = new Map([fitted, drawn, marker, aby].map((z) => [z.id, z]));

test("live mode only when the World monitor serves the atlas", () => {
  assert.equal(servedByMonitor("/atlas/"), true);
  assert.equal(servedByMonitor("/atlas/index.html"), true);
  assert.equal(servedByMonitor("/"), false);
  assert.equal(servedByMonitor(undefined), false);
  assert.equal(nmKey(100, "Leaping Lizzy"), "100:Leaping Lizzy");
});

test("a game position on the world map: exact when fitted, rough in a drawn area, else the marker", () => {
  assert.deepEqual(worldSpot(fitted, 100, 100), { at: [1030, 470], exact: true });
  assert.deepEqual(worldSpot(aby, 100, 100), { at: [1030, 470], exact: true }, "an Abyssea area uses its field's fit");
  const r = worldSpot(drawn, 50, 50, [0, 0, 100, 100]);
  assert.equal(r.exact, false);
  assert.ok(r.at[0] > 1900 && r.at[0] < 2100 && r.at[1] > 1900 && r.at[1] < 2100);
  assert.deepEqual(worldSpot(marker, 1, 2), { at: [3000, 3000], exact: false, marker: true });
  assert.equal(worldSpot(null, 1, 2), null);
  assert.deepEqual(worldSpot(drawn, 1, 2, null), { at: [2000, 2000], exact: false, marker: true }, "no extent: its anchor");
});

test("me: the saved name when logged in, else the only one, else the first by name", () => {
  const ps = [{ name: "Zed" }, { name: "Amy" }];
  assert.equal(pickMe(ps, "Zed").name, "Zed");
  assert.equal(pickMe(ps, "Bob").name, "Amy");
  assert.equal(pickMe([{ name: "Kenny" }], null).name, "Kenny");
  assert.equal(pickMe([], "Kenny"), null);
  assert.equal(pickMe(ps, null, ["Bob", "Zed"]).name, "Zed", "the one the travel history saw last");
  assert.equal(pickMe(ps, "Amy", ["Zed"]).name, "Amy", "a saved choice wins");
});

test("(monitor 2.83.0) logged out: where me was last seen, the same pick as pickMe", () => {
  const last = [{ name: "Bob", t: 900, zone: 101 }, { name: "Kenny", t: 800, zone: 100, map: 0, c: [1, 2] }];
  assert.equal(lastSeen([{ name: "Kenny" }], last, "Kenny"), null, "someone in the game: no last spot");
  assert.deepEqual(lastSeen([], last, "Kenny"), { ...last[1], seen: 800 }, "the saved character's spot");
  assert.equal(lastSeen([], last, null, ["Bob"]).name, "Bob", "else the one the history saw last");
  assert.equal(lastSeen([], [], "Kenny"), null);
  assert.equal(lastSeen(null, undefined, null), null);
});

test("heading from two positions; none when standing still or zoning", () => {
  assert.equal(heading({ zone: 1, x: 0, z: 0 }, { zone: 1, x: 0, z: 10 }), 0);
  assert.equal(heading({ zone: 1, x: 0, z: 0 }, { zone: 1, x: 10, z: 0 }), 90);
  assert.equal(heading({ zone: 1, x: 0, z: 0 }, { zone: 1, x: 0, z: -10 }), 180);
  assert.equal(heading({ zone: 1, x: 0, z: 0 }, { zone: 1, x: 0.2, z: 0.2 }), null);
  assert.equal(heading({ zone: 1, x: 0, z: 0 }, { zone: 2, x: 9, z: 9 }), null);
});

test("durations and hours in both languages", () => {
  assert.equal(shortTime(45), "45 s");
  assert.equal(shortTime(12 * 60 + 5), "12 m");
  assert.equal(shortTime(2 * 3600 + 14 * 60), "2 h 14 m");
  assert.equal(shortTime(3 * 3600), "3 h");
  assert.equal(shortTime(3 * 86400 + 4 * 3600), "3 d 4 h");
  assert.equal(shortTime(2 * 3600 + 14 * 60, "ja"), "2時間14分");
  assert.equal(shortTime(-5), "0 s");
  assert.equal(hoursText(45000), "13 h");
  assert.equal(hoursText(1800), "0.5 h");
  assert.equal(hoursText(3000 * 3600), "3,000 h");
  assert.equal(hoursText(7200, "ja"), "2時間");
});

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

test("a trail on the world map: lines within areas, jumps between them, marker areas as one point", () => {
  const segs = [[[0, 100, 0, 0], [5, 100, 100, 0], [10, 102, 1, 1], [15, 102, 2, 2], [20, 100, 100, 100]]];
  const { lines, jumps } = trailOnWorld(segs, byId, () => null);
  assert.deepEqual(lines, [[[1000, 500], [1030, 500]]]);
  assert.deepEqual(jumps, [[[1030, 500], [3000, 3000]], [[3000, 3000], [1030, 470]]]);
  assert.deepEqual(trailOnWorld([[[0, 999, 0, 0]]], byId).lines, [], "an unknown area is skipped");
});

test("a point written mid zone change (old area, next area's spot) is dropped", () => {
  // Konschtat Highlands (108) into Pashhow Marshlands (109), as a travel log from before 2.60.1 holds it.
  const segs = [[[1, 108, 550, 707, 0, 366, 122.6], [6, 108, -541, -648, 0, 147.8, 393.6], [13, 109, -541, -648, 0, 147.8, 393.6],
    [25, 109, -498, -615, 0, 156.4, 387]]];
  const out = dropZoningPoints({ name: "a", segs, ko: [] });
  assert.deepEqual(out.segs[0].map((p) => p[0]), [1, 13, 25]);
  assert.deepEqual(out.ko, [], "the other fields are kept");
  const plain = [[[1, 100, 0, 0], [6, 100, 50, 50], [13, 102, 1, 1]]];
  assert.equal(dropZoningPoints({ segs: plain }).segs[0].length, 3, "a normal change of area keeps every point");
  assert.equal(dropZoningPoints(null), null);
});

test("NMs you beat: a journey from the kill before, the session's start or entering the area, to the kill", () => {
  // walk in area 100, cross into 102 at t=20, kill A at 40, walk on, kill B at 70; a knockout at 50; B drops twice
  const seg = [[0, 100, 0, 0, 0, 1, 1], [10, 100, 30, 40, 0, 2, 2], [20, 102, 0, 0, 0, 3, 3], [30, 102, 3, 4, 0, 4, 4],
    [40, 102, 6, 8, 0, 5, 5], [55, 102, 6, 20, 1, 6, 6], [70, 102, 6, 30, 1, 7, 7]];
  const nm = [
    { t: 40, e: "death", zone: 102, name: "A", x: 6, z: 8, by: "Me", who: "you", mine: true },
    { t: 45, e: "death", zone: 102, name: "Other", x: 0, z: 0, by: "Bot", who: "", mine: false },
    { t: 70, e: "death", zone: 102, name: "B", x: 6, z: 30, by: "Me", who: "you", mine: true },
    { t: 71, e: "drop", zone: 102, name: "B", mine: true, item: 12, itemName: "Thing" },
    { t: 72, e: "drop", zone: 102, name: "B", mine: true, item: 13 },
    { t: 72, e: "drop", zone: 102, name: "B", mine: false, item: 14 },
    { t: 400, e: "drop", zone: 102, name: "B", mine: true, item: 15 },
  ];
  const js = nmJourneys({ segs: [seg], ko: [{ t: 50 }], nm });
  assert.deepEqual(js.map((j) => [j.n, j.name, j.start, j.dur]), [[1, "A", 20, 20], [2, "B", 40, 30]],
    "A from entering the area (not the walk before), B from A; others' kills are left out");
  assert.deepEqual(js[0].pts.map((p) => p[0]), [20, 30, 40]);
  assert.equal(js[0].dist, 10, "3-4-5 steps within the area");
  assert.deepEqual(js[0].spot, [0, 5, 5], "the area map spot: the trail point at the kill");
  assert.deepEqual(js[1].spot, [1, 7, 7], "on the floor the kill was on");
  assert.equal(js[0].kos, 0);
  assert.equal(js[1].kos, 1, "the knockout on the way to B");
  assert.deepEqual(js[1].drops, [{ item: 12, itemName: "Thing" }, { item: 13, itemName: null }], "your drops within 2 minutes");
  assert.deepEqual(nmJourneys({ segs: [[[0, 100, 0, 0]]], nm: [{ t: 999, e: "death", mine: true, name: "C", zone: 100 }] })[0].pts, [],
    "a kill outside the trail still counts, without a line");
  assert.deepEqual(nmJourneys(null), []);
});

test("NMs you beat: one trophy per NM, at its last kill; level text for the badge", () => {
  const j = (t, zone, name, x) => ({ t, zone, name, x, z: 0 });
  const gs = beatGroups([j(1, 147, "A", 1), j(2, 147, "B", 2), j(3, 147, "A", 3), j(4, 148, "A", 4)]);
  assert.deepEqual(gs.map((g) => [g.key, g.kills.length, g.last.x]), [["147:B", 1, 2], ["147:A", 2, 3], ["148:A", 1, 4]],
    "same name in another area is another NM; ordered by each one's last kill");
  assert.deepEqual(beatGroups(null), []);
  assert.equal(levelText([45, 45]), "Lv45");
  assert.equal(levelText([25, 27]), "Lv25-27");
  assert.equal(levelText(null), "");
});

test("a trail on an area's map: one floor's points, split where it left the floor", () => {
  const segs = [[[0, 100, 0, 0, 0, 10, 10], [5, 100, 0, 0, 0, 20, 20], [10, 100, 0, 0, 1, 30, 30], [15, 100, 0, 0, 0, 40, 40], [20, 100, 0, 0, 0, 50, 50]]];
  assert.deepEqual(trailOnMap(segs, 100, 0), [[[10, 10], [20, 20]], [[40, 40], [50, 50]]]);
  assert.deepEqual(trailOnMap(segs, 100, 1), [[[30, 30]]], "a single point alone is kept (you are here)");
  assert.deepEqual(trailOnMap(segs, 101, 0), []);
  assert.equal(polyPath([[1, 2], [3.14159, 4]]), "M1 2L3.1 4");
  assert.equal(polyPath([]), "");
});

test("the heatmap's colours: deep red to white, and its levels (log scale)", () => {
  assert.deepEqual(heatRgba(0), [90, 0, 0, 0], "nothing: clear");
  assert.deepEqual(heatRgba(1), [255, 255, 235, 1], "the most: white");
  assert.deepEqual(heatRgba(2), heatRgba(1));
  const mid = heatRgba(0.5);
  assert.ok(mid[0] > 200 && mid[1] < 60 && mid[2] === 0 && mid[3] === 1, `half way is red (${mid})`);
  assert.equal(heatColor(0.5), `rgb(${mid[0]}, ${mid[1]}, ${mid[2]})`);
  for (let i = 1; i < HEAT_RAMP.length; i++) assert.notEqual(HEAT_RAMP[i], HEAT_RAMP[i - 1]);
  const pal = heatPalette();
  assert.equal(pal.length, 1024);
  assert.equal(pal[3], 0, "strength 0 is see-through");
  assert.deepEqual([...pal.slice(1020)], [255, 255, 235, 255]);
  for (let i = 1; i < 256; i++) assert.ok(pal[i * 4] >= pal[(i - 1) * 4], "red only grows");
  assert.equal(heatLevel(0, 10), 0);
  assert.equal(heatLevel(10, 10), 1);
  assert.ok(heatLevel(1, 1000) > 0.09 && heatLevel(1, 1000) < 0.2, "a short stay still shows");
  assert.equal(heatStrength(0, 10), 0);
  assert.ok(heatStrength(0.2, 36000) > 0.2 && heatStrength(0.2, 36000) < 0.25, "a spot run through once is a faint red");
  assert.equal(heatStrength(36000, 36000), 1);
});

test("the heatmap on the world map: every spot where it is, by time or visits", () => {
  const heat = {
    zones: { 100: [3600, 2], 101: [60, 5], 102: [30, 1], 999: [10, 1] },
    g: { 100: [[0, 0, 600, 1], [1, 0, 60, 3]], 101: [[0, 0, 5, 1]], 102: [[2, 2, 30, 1]] }, cell_g: 8,
  };
  const ext = (id) => (id === 101 ? [-100, -100, 100, 100] : null);
  const w = heatOnWorld(heat, byId, "time", ext);
  assert.deepEqual(w.areas.map((a) => a.zone), [100, 101, 102], "unknown areas left out");
  assert.equal(w.cmax, 600);
  const f = w.groups.find((g) => g.zone === 100);
  assert.deepEqual(f.pts.map((p) => [p[0], p[1]]), [[1001.2, 498.8], [1003.6, 498.8]], "fitted: each spot's middle exactly");
  assert.equal(f.pts[0][2], 1);
  assert.ok(f.pts[1][2] > 0.6 && f.pts[1][2] < 0.9);
  assert.ok(Math.abs(f.r - 8 * 0.3 * 0.9) < 1e-9, "a spot's radius on the world map");
  assert.ok(f.box.x < 1001.2 - f.r && f.box.x + f.box.w > 1003.6 + f.r, "the box holds every spot with room for its glow");
  const d = w.groups.find((g) => g.zone === 101);
  assert.ok(d && d.pts.length === 1 && d.pts[0][0] > 1900 && d.pts[0][0] < 2100, "a drawn area: spread over its outline");
  assert.deepEqual(w.dots, [{ zone: 102, at: [3000, 3000], v: 30, level: heatLevel(30, 3600) }], "an area shown as a marker: a dot");
  assert.equal(heatOnWorld(heat, byId).groups.some((g) => g.zone === 101), false, "a drawn area without its size: no spots");
  assert.equal(heatOnWorld(heat, byId).dots.some((x) => x.zone === 101), true, "but a dot");
  const v = heatOnWorld(heat, byId, "visits", ext);
  assert.equal(v.areas.find((a) => a.zone === 101).level, 1, "by visits the busiest is another");
  assert.equal(v.groups.find((g) => g.zone === 100).pts[1][2], 1);
  assert.deepEqual(heatOnWorld(null, byId), { areas: [], groups: [], dots: [], max: 0, cmax: 0 });
});

test("the heatmap on an area's map, one floor", () => {
  const heat = { m: { 100: [[0, 1, 2, 600, 1], [0, 3, 3, 6, 9], [1, 3, 3, 10, 4]] }, cell_m: 4 };
  const m = heatOnMap(heat, 100, 0);
  assert.deepEqual(m.pts.map((p) => [p[0], p[1]]), [[6, 10], [14, 14]], "each spot's middle in the picture's pixels");
  assert.equal(m.max, 600);
  assert.equal(m.pts[0][2], 1);
  assert.equal(heatOnMap(heat, 100, 0, "visits").pts[1][2], 1, "by visits");
  assert.equal(heatOnMap(heat, 100, 1).pts[0][2], 1, "against the floor's own busiest spot");
  assert.deepEqual(heatOnMap(heat, 555, 0).pts, []);
});

test("replay: where the player was at a time, moved between close points of one floor", () => {
  const pts = flatPoints([[[10, 100, 0, 0, 0, 0, 0], [20, 100, 10, 20, 0, 100, 200]], [[200, 100, 50, 50, 1, 5, 5], [210, 101, 0, 0, 0, 1, 1]]]);
  assert.equal(replayAt(pts, 5), null);
  assert.deepEqual(replayAt(pts, 15), { zone: 100, x: 5, z: 10, floor: 0, px: 50, py: 100, i: 0 });
  assert.equal(replayAt(pts, 100).x, 10, "a gap: stays at the last point");
  assert.equal(replayAt(pts, 205).x, 50, "another floor next: no moving between");
  assert.equal(replayAt(pts, 999).zone, 101);
  assert.equal(replayAt([], 1), null);
});

test("replay everything: the breaks between sessions cut short", () => {
  const seg = (a, b) => [[a, 100, 0, 0, 0, 0, 0], [b, 100, 0, 0, 0, 0, 0]];
  const axis = playAxis([seg(5000, 5600), seg(1000, 2000), seg(90000, 90100)], 5);
  assert.deepEqual(axis.spans, [[1000, 2000, 0], [5000, 5600, 1005], [90000, 90100, 1610]], "oldest first, 5 s per break");
  assert.equal(axis.total, 1710);
  assert.equal(toPlay(axis, 1500), 500);
  assert.equal(toPlay(axis, 3000), 1005, "a time in a break: the next session's start");
  assert.equal(toPlay(axis, 5100), 1105);
  assert.equal(toPlay(axis, 999999), 1710);
  assert.equal(toTime(axis, 500), 1500);
  assert.equal(toTime(axis, 1002), 5000, "inside a cut break: the next session's start");
  assert.equal(toTime(axis, 1105), 5100);
  assert.equal(toTime(axis, 1710), 90100);
  assert.equal(toTime(axis, 5000), 90100);
  for (const t of [1000, 1999, 5000, 5300, 90050]) assert.equal(toTime(axis, toPlay(axis, t)), t, "there and back");
  const one = playAxis([seg(100, 400)]);
  assert.deepEqual(one, { spans: [[100, 400, 0]], total: 300 }, "one session: its own length");
  assert.deepEqual(playAxis([seg(100, 400), seg(300, 600)]).spans, [[100, 600, 0]], "overlaps join");
  assert.deepEqual(playAxis([]), { spans: [], total: 0 });
  assert.equal(toTime(playAxis([]), 10), 0);
});

test("the trail's time range", () => {
  const now = 1_800_000_000;
  assert.deepEqual(rangeOf("session", [{ start: 100, end: 200, open: false }], now), [100, 200]);
  assert.deepEqual(rangeOf("session", [{ start: 100, end: 200, open: true }], now), [100, now + 60]);
  assert.deepEqual(rangeOf("week", [], now), [now - 7 * 86400, now + 60]);
  assert.deepEqual(rangeOf("all", [], now), [0, now + 60]);
  const [a] = rangeOf("today", [], now);
  assert.ok(now - a < 86400 && now >= a);
});

test("camping places: the top ranks with how many areas away", () => {
  const ranked = [{ zone: 1 }, { zone: 2 }, { zone: 3 }];
  const route = (a, b) => (b === 3 ? null : Array.from({ length: b + 1 }, (_, i) => ({ id: i })));
  assert.deepEqual(campsFrom(ranked, 7, route, 2), [{ zone: 1, n: 1, hops: 1 }, { zone: 2, n: 2, hops: 2 }]);
  assert.equal(campsFrom(ranked, 7, route)[2].hops, null);
  assert.equal(campsFrom(ranked, null, route)[0].hops, null);
});

test("the NM log: newest event per NM, and each as a line", () => {
  const ev = [{ zone: 1, name: "A", e: "spawn", t: 1 }, { zone: 1, name: "A", e: "death", t: 2, by: "Kenny", mine: true }, { zone: 1, name: "A", e: "spawn", t: 3 }];
  const last = lastEvents(ev);
  assert.equal(last["1:A"].spawn.t, 3);
  assert.equal(last["1:A"].death.by, "Kenny");
  assert.deepEqual(eventLine(ev[1]), { key: "evKillMine", vars: { n: "A", by: "Kenny" } });
  assert.deepEqual(eventLine({ e: "death", name: "A", by: "Bob" }), { key: "evKill", vars: { n: "A", by: "Bob" } });
  assert.equal(eventLine({ e: "drop", name: "A", itemName: "Ring", mine: true }).key, "evDropMine");
  assert.equal(eventLine({ e: "ko", by: "Lizzy" }).vars.by, "Lizzy");
  assert.equal(eventLine({ e: "ph" }), null);
});

test("the replay's time standing still, on its own clock (2.68.0)", () => {
  // moving every 5 s for a minute, then standing (a line a minute) for 3 minutes, then moving again
  const seg = [];
  for (let t = 0; t <= 60; t += 5) seg.push([1000 + t, 100, t, 0, 0, null, null]);
  for (let t = 120; t <= 240; t += 60) seg.push([1000 + t, 100, 61, 1, 0, null, null]);
  seg.push([1245, 100, 80, 1, 0, null, null]);
  const axis = playAxis([seg]);
  const still = stillSpans([seg], axis);
  assert.equal(still.length, 1);
  assert.deepEqual(still[0].slice(2), [1060, 1240], "from the last move to the last standing line");
  assert.deepEqual(still[0].slice(0, 2), [60, 240]);
  assert.equal(stillSpans([seg], axis, { least: 200 }).length, 0, "short stops are left out");
  // another area is never standing, nor the time between two segments
  const hop = [[0, 100, 5, 5, 0], [70, 101, 5, 5, 0]];
  assert.equal(stillSpans([hop], playAxis([hop])).length, 0);
  const a = [[0, 100, 5, 5, 0]], b = [[5000, 100, 5, 5, 0]];
  assert.equal(stillSpans([a, b], playAxis([a, b])).length, 0);
});

test("the replay's days and the travel line's date badges (2.68.0)", () => {
  const dayOf = (t) => `d${Math.floor(t / 86400)}`;
  const s1 = [[86400 - 100, 1], [86400 - 50, 1], [86400 + 10, 1]];
  const s2 = [[3 * 86400 + 5, 1], [3 * 86400 + 105, 1]];
  const pts = flatPoints([s1, s2]);
  assert.deepEqual(dayStarts(pts, dayOf).map((d) => [d.key, d.pt[0]]), [["d0", 86300], ["d1", 86410], ["d3", 259205]]);
  const days = replayDays(pts, playAxis([s1, s2]), dayOf);
  assert.deepEqual(days.map((d) => [d.key, d.p, d.play]), [["d0", 0, 110], ["d1", 110, 5], ["d3", 115, 100]], "time away cut to 5 s");
});

test("the replay's speeds and arrow-key steps (2.68.0)", () => {
  assert.equal(stepSpeed(60, 1), 120);
  assert.equal(stepSpeed(60, -1), 30);
  assert.equal(stepSpeed(1, -1), 1, "never below the slowest");
  assert.equal(stepSpeed(RP_SPEEDS.at(-1), 1), RP_SPEEDS.at(-1), "nor above the fastest");
  assert.equal(stepSpeed(45, 1), 60, "between two steps: the next one up");
  assert.equal(stepSpeed(45, -1), 30, "or down");
  for (const old of [1, 10, 60, 300]) assert.ok(RP_SPEEDS.includes(old), "the old buttons' speeds are still steps");
  assert.equal(skipStep(60), 600);
  assert.equal(skipStep(60, true), 3600);
  assert.equal(skipStep(1), 10);
});
