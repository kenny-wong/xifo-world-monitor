import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { BANDS, DOING, JOBS, askAgainMs, botLook, byDoing, codeOf, countPlayers, edgePins, fanOut, isGone, isToday, jobText, listAt, listPlayers, markBoxes, nameTop, nameUp, offFold, offlineNow, placeNames, present, regionCounts, startOrder } from "../public/js/online.js";

const T = 1000000;
const row = (id, more = {}) => ({ id, name: `N${id}`, job: "WAR", sub: "", lvl: 10, slvl: 0, zone: 100, x: 0, y: 0, z: 0, doing: "town", every: 60, t: T, ...more });
const read = (p) => readFileSync(new URL(`../public/${p}`, import.meta.url), "utf8");

test("a player goes when two syncs were missed", () => {
  assert.ok(!isGone(row("a"), T + 150) && isGone(row("a"), T + 160));
  assert.ok(!isGone(row("a", { every: 3600 }), T + 5000), "judged by their own interval");
  assert.deepEqual(present([row("a"), row("b", { t: T - 500 })], T).map((r) => r.id), ["a"]);
  assert.deepEqual(present(undefined, T), []);
});

test("who is gone is judged when our list was fetched, unless our own syncs stopped", () => {
  const mine = { last: T, every: 1800, pace: 60 }, others = [row("a", { t: T - 30, keep: true })];
  assert.equal(listAt(mine, T + 1700), T, "our next sync is not due yet");
  assert.equal(present(others, listAt(mine, T + 1700)).length, 1, "who syncs every minute still plays");
  assert.equal(offlineNow(others, [], T + 1700, true, listAt(mine, T + 1700)).length, 0);
  assert.equal(listAt(mine, T + 4600), T + 4600, "two of our own syncs missed");
  assert.equal(listAt({ last: T, every: 60, pace: 600 }, T + 1000), T, "a slowed service counts");
  assert.equal(listAt({ every: 60 }, T), T, "no list yet");
  assert.match(read("js/players.js"), /present\(data\.players, listAt\(data, now\(\)\)\)/);
});

test("the page asks again soon only while the first list is on its way", () => {
  assert.equal(askAgainMs({ share: true, state: "wait" }), 500);
  assert.equal(askAgainMs({ share: true, state: "out" }), 2000, "and a little sooner until you are in the game");
  for (const d of [null, { share: false, state: "off" }, { share: false, state: "wait" }, { share: true, state: "ok" }, { share: false, state: "out" }, { share: true, state: "error" }]) assert.equal(askAgainMs(d), 5000);
});

test("your own bots: small far out, larger as you zoom in, never as large as a player", () => {
  assert.deepEqual([0.05, 0.21, 0.5, 2].map(botLook), [12, 12, 20, 20]);
  let last = 0;
  for (let s = 0.2; s < 0.6; s += 0.02) {
    const px = botLook(s);
    assert.ok(px >= last && px < 26);
    last = px;
  }
  assert.match(read("js/players.js"), /showBots: saved\.showBots !== false && !EXAMPLE/, "on until turned off");
});

test("Online only is off until you tick it", () => {
  assert.match(read("js/players.js"), /onlineOnly: saved\.onlineOnly === true && !EXAMPLE/);
  assert.doesNotMatch(read("players.html").match(/<input[^>]*id="onOnly"[^>]*>/)[0], /checked/);
});

test("offline: a day from when they were last active, the latest first", () => {
  const ids = (...a) => offlineNow(...a).map((r) => r.id).join("");
  const off = [row("a", { t: T - 9000 }), row("b", { t: T - 86400 }), row("c", { t: T - 300 })];
  assert.equal(ids([], off, T), "ca");
  assert.equal(ids(undefined, undefined, T), "");
  const quiet = [row("x", { t: T - 200, keep: true }), row("y", { t: T - 200 }), row("z", { keep: true })];
  assert.equal(ids(quiet, off, T), "xca", "news of x too old: offline until the next sync says so");
  assert.equal(ids(quiet, off, T, false), "ca", "with our own syncs failing nobody is called offline");
  const noon = new Date(2026, 11, 23, 12).getTime() / 1000;
  assert.ok(isToday(noon - 3600, noon) && !isToday(noon - 13 * 3600, noon));
});

test("jobs in words, and a code for anonymous players", () => {
  assert.equal(jobText(row("a", { sub: "NIN", slvl: 5 })), "WAR10/NIN5");
  assert.equal(jobText(row("a")), "WAR10");
  assert.equal(codeOf({ id: "ab12cd34" }), "AB12");
});

test("the list: words in names and areas, one job, four orders", () => {
  const rows = [row("a", { name: "Bob", lvl: 5, zone: 1 }), row("b", { name: "Ann", lvl: 70, job: "WHM", zone: 2, t: T - 9 }), row("c", { name: null, lvl: 70, zone: 2, t: T - 50 })];
  const name = (r) => r.name || "Anonymous", area = (r) => ({ 1: "Valkurm Dunes", 2: "Lower Jeuno" })[r.zone];
  const ids = (o) => listPlayers(rows, o, name, area).map((r) => r.id).join("");
  assert.equal(ids({}), "bca");
  assert.equal(ids({ sort: "name" }), "bca");
  assert.equal(ids({ sort: "area" }), "bca");
  assert.equal(ids({ sort: "age" }), "abc");
  assert.equal(ids({ q: "jeuno" }), "bc");
  assert.equal(ids({ q: " BOB " }), "a");
  assert.equal(ids({ job: "WHM" }), "b");
  assert.equal(ids({ q: "zzz" }), "");
});

test("online now: areas, jobs, levels and activities", () => {
  const c = countPlayers([row("a"), row("b", { lvl: 75, job: "WHM", doing: "fighting" }), row("c", { zone: 5, lvl: 99, doing: "dancing" })]);
  assert.equal(c.total, 3);
  assert.deepEqual(c.areas, [[100, 2], [5, 1]]);
  assert.deepEqual(c.jobs, [["WAR", 2], ["WHM", 1]]);
  assert.deepEqual(c.bands.map((b) => b[1]), [1, 0, 0, 0, 2]);
  assert.equal(c.doing.fighting, 1);
  assert.equal(c.doing.travelling, 1, "an activity this page does not know");
  for (let lv = 1; lv <= 99; lv++) assert.equal(BANDS.filter(([lo, hi]) => lv >= lo && lv <= hi).length, 1, `level ${lv}`);
});

test("every online name shows; an offline one only where it covers nothing", () => {
  const box = (key, x, y) => ({ key, x, y, w: 30, h: 30 });
  const tag = (key, x, y, prio = key[0] === "p" ? 1 : 0) => ({ key, x, y, w: 50, h: 20, prio });
  const names = (tags, icons) => Object.fromEntries(placeNames(tags, icons));
  assert.deepEqual(names([tag("p:a", 0, 33)], [box("p:a", 10, 0), box("o:b", 10, 35)]), { "p:a": 0 }, "over who is offline");
  assert.deepEqual(names([tag("p:a", 0, 33)], [box("p:a", 10, 0), box("p:c", 10, 35)]), { "p:a": -56 }, "above, clear of who plays");
  const same = ["a", "b", "c", "d"].map((id) => tag(`p:${id}`, 0, 33));
  const shifts = Object.values(names(same, []));
  assert.equal(shifts.length, 4);
  assert.equal(new Set(shifts).size, 4, "clear of each other");
  const many = Object.values(names(Array.from({ length: 30 }, (_, i) => tag(`p:${i}`, 0, 33)), []));
  assert.equal(new Set(many).size, 30, "thirty on one spot, all clear of each other");
  assert.equal(Object.keys(names(Array.from({ length: 80 }, (_, i) => tag(`p:${i}`, 0, 33)), [])).length, 80, "all, however packed");
  assert.deepEqual(names([tag("o:b", 0, 33)], [box("p:a", 10, 35)]), {});
  assert.deepEqual(names([tag("p:a", 0, 33), tag("o:b", 20, 33)], []), { "p:a": 0 }, "nor over an online name");
  assert.deepEqual(names([tag("o:b", 0, 33, 999)], [box("p:a", 10, 35)]), { "o:b": 0 }, "the picked one");
});

test("the level on an icon: on until turned off, and the names keep clear of it", () => {
  assert.match(read("js/players.js"), /showLevels: saved\.showLevels !== false \|\| EXAMPLE/);
  assert.match(read("players.html").match(/<input[^>]*id="onLevel"[^>]*>/)[0], /checked/);
  const hit = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
  for (const plates of [true, false]) {
    for (const key of ["p:a", "o:a"]) {
      const boxes = markBoxes(key, 100, 100, plates), tag = { key, x: 70, y: 100 + nameTop(key, plates), w: 60, h: 21, prio: 1 };
      assert.equal(boxes.length, plates ? 2 : 1);
      assert.ok(!boxes.some((b) => hit(tag, b)), `${key} its own name under it`);
      assert.ok(!boxes.some((b) => hit({ ...tag, y: tag.y + nameUp(plates) }, b)), `${key} and above it`);
    }
    const tag = { key: "p:a", x: 70, y: 100 + nameTop("p:a", plates), w: 60, h: 21, prio: 1 };
    const icons = [...markBoxes("p:a", 100, 100, plates), ...markBoxes("p:b", 100, 138, plates)];
    assert.equal(placeNames([tag], icons, nameUp(plates)).get("p:a"), nameUp(plates), "above, when someone stands under it");
  }
  assert.ok(markBoxes("me", 0, 0, true)[0].h > markBoxes("me", 0, 0, false)[0].h);
});

test("who is out of view gets a tag at the edge, towards them", () => {
  const view = { w: 1000, h: 600 };
  const who = (key, px, py, prio = 1) => ({ key, px, py, w: 100, prio });
  assert.deepEqual(edgePins([who("in", 500, 300), who("corner", 2, 2)], view), [], "who is in view has none");
  const [right] = edgePins([who("r", 3000, 300)], view);
  assert.deepEqual([right.x, right.y, right.angle, right.more], [944, 300, 0, []]);
  const [up] = edgePins([who("u", 500, -900)], view);
  assert.ok(up.y < 40 && Math.abs(up.angle + 90) < 1);
  const box = (p) => ({ x: p.x - 50, y: p.y - 13 });
  const apart = (pins) => pins.every((a, i) => pins.slice(i + 1).every((b) => Math.abs(box(a).x - box(b).x) >= 100 || Math.abs(box(a).y - box(b).y) >= 26));
  const five = edgePins(["a", "b", "c", "d", "e"].map((k) => who(k, 3000, 300)), view);
  assert.equal(five.length, 5);
  assert.ok(apart(five), "clear of each other");
  const crowd = edgePins(Array.from({ length: 200 }, (_, i) => who(`p${i}`, 3000, 300)), view);
  assert.ok(apart(crowd));
  assert.equal(crowd.reduce((n, p) => n + 1 + p.more.length, 0), 200, "all counted when there is no room");
  const [kept] = edgePins([who("z", 3000, 300)], view, [{ x: 880, y: 280, w: 120, h: 40 }]);
  assert.ok(Math.abs(kept.y - 300) > 25, "clear of the buttons");
  assert.deepEqual(edgePins([who("x", 3000, 300)], { w: 0, h: 0 }), []);
});

test("region counts sit in the middle of their players", () => {
  const g = regionCounts([{ r: row("a"), at: [0, 0], region: "Ronfaure" }, { r: row("b"), at: [10, 20], region: "Ronfaure" }, { r: row("c"), at: [5, 5], region: "Jeuno" }]);
  assert.deepEqual(g.map((x) => [x.region, x.n, x.at]), [["Ronfaure", 2, [5, 10]], ["Jeuno", 1, [5, 5]]]);
});

test("players on one spot stand beside each other, always the same way", () => {
  const at = [10, 10], spots = ["c", "a", "b"].map((id) => ({ r: row(id), at }));
  const out = fanOut([...spots, { r: row("alone"), at: [500, 500] }]);
  assert.equal(out.size, 3);
  assert.equal(new Set([...out.values()].map(String)).size, 3);
  assert.deepEqual(fanOut([...spots].reverse()), out);
  const many = [...fanOut(Array.from({ length: 40 }, (_, i) => ({ r: row(`p${i}`), at }))).values()];
  for (let i = 0; i < many.length; i++) for (let j = i + 1; j < many.length; j++) assert.ok(Math.hypot(many[i][0] - many[j][0], many[i][1] - many[j][1]) > 12, "far enough apart");
});

test("the list under what they are doing: DOING's order, nobody's group left out, the given order kept", () => {
  const rows = [row("a", { doing: "town" }), row("b", { doing: "fighting" }), row("c", { doing: "town" }), row("d", { doing: "dancing" })];
  assert.deepEqual(byDoing(rows).map(([d, of]) => [d, of.map((r) => r.id).join("")]), [["fighting", "b"], ["travelling", "d"], ["town", "ac"]]);
  assert.deepEqual(byDoing([]), []);
  assert.match(read("players.html"), /<option value="doing" data-i18n="onSortDoing">/);
});

test("the list starts grouped by what people are doing, unless another order was chosen", () => {
  assert.equal(startOrder({}), "doing");
  assert.equal(startOrder({ sort: "lv" }), "doing", "written by 2.121.0 and older, chosen or not");
  assert.equal(startOrder({ sort: "name" }), "name");
  assert.equal(startOrder({ sort: "lv", order: "lv" }), "lv");
  assert.equal(startOrder({ order: "zzz" }), "doing");
});

test("every job has a symbol, every activity a colour and words", async () => {
  const { STRINGS } = await import("../public/js/i18n.js");
  const svg = read("img/jobs.svg"), css = read("players.css");
  for (const j of JOBS) assert.ok(svg.includes(`<symbol id="j-${j}"`), j);
  assert.doesNotMatch(svg, /class=|style=|<style/, "a strict CSP blocks styles in it");
  for (const d of DOING) assert.ok(css.includes(`[data-do="${d}"] { --do:`) && STRINGS[`act_${d}`], d);
});

test("the page, the monitor and the service know the same jobs and activities", async () => {
  const service = await import("../../online-service/lib/status.js");
  assert.deepEqual(service.JOBS, JOBS);
  assert.deepEqual(service.DOING, DOING);
  const py = readFileSync(new URL("../../world_monitor_online.py", import.meta.url), "utf8");
  assert.deepEqual([...py.match(/^JOBS = \(([\s\S]*?)\)/m)[1].matchAll(/"(\w+)"/g)].map((m) => m[1]), JOBS);
  assert.deepEqual(py.match(/^EVERY = \(([^)]*)\)/m)[1].split(",").map(Number), service.EVERY);
});

test("sharing starts off on the page, and the World map has no players page", () => {
  assert.match(read("players.html"), /data-share="off" aria-pressed="true"/);
  assert.doesNotMatch(read("index.html"), /data-share|data-ptab="online"/);
});

test("the Live Players page: known words, tooltips, nothing the CSP would block", async () => {
  const { STRINGS } = await import("../public/js/i18n.js");
  const html = read("players.html");
  const keys = [...html.matchAll(/data-i18n(?:-ph|-title|-aria)?="(\w+)"/g)].map((m) => m[1]);
  assert.ok(keys.length > 20);
  for (const k of keys) assert.ok(STRINGS[k], `unknown key ${k}`);
  for (const k of [...read("js/players.js").matchAll(/\btr\("(\w+)"/g)].map((m) => m[1])) assert.ok(STRINGS[k], `unknown key ${k}`);
  for (const [, attrs] of html.matchAll(/<label([^>]*)>\s*<input type="checkbox"/g)) assert.match(attrs, /data-i18n-title="\w+"/);
  assert.doesNotMatch(html, /\sstyle="|<script(?![^>]*\bsrc=)/);
  assert.doesNotMatch(read("js/players.js"), /style="/);
  // every element the script asks for is on the page
  for (const id of new Set([...read("js/players.js").matchAll(/\$\("(\w+)"\)/g)].map((m) => m[1]))) assert.ok(html.includes(`id="${id}"`), id);
});

test("the example: made-up players on real areas, the same each time, moving inside their area", async () => {
  const { exampleWorld } = await import("../public/js/players-example.js");
  const zones = JSON.parse(read("game/mobs.json")).zones, byId = new Set(JSON.parse(read("data/zones.json")).zones.map((z) => z.id));
  const boxOf = (id) => zones[id]?.ext || null;
  const w = exampleWorld(boxOf, T);
  assert.equal(w.rows.length, 46);
  assert.deepEqual(exampleWorld(boxOf, T).rows, w.rows);
  assert.equal(new Set(w.rows.map((r) => r.id)).size, 46);
  assert.ok(w.offline.length > 3 && w.offline.every((r) => byId.has(r.zone) && boxOf(r.zone) && r.t < T - 1000));
  const before = JSON.stringify(w.rows.map((r) => [r.x, r.z]));
  for (let i = 1; i <= 200; i++) w.step(T + i * 2);
  assert.notEqual(JSON.stringify(w.rows.map((r) => [r.x, r.z])), before, "they move");
  for (const r of [...w.rows, w.me]) {
    const [x0, z0, x1, z1] = boxOf(r.zone);
    assert.ok(byId.has(r.zone) && JOBS.includes(r.job) && DOING.includes(r.doing));
    assert.ok(r.x >= Math.min(x0, x1) && r.x <= Math.max(x0, x1) && r.z >= Math.min(z0, z1) && r.z <= Math.max(z0, z1), `${r.zone} inside`);
  }
  assert.equal(present(w.rows, T + 400).length, 46, "nobody goes");
});

test("Offline now is open when there is room under Online now, else folded unless asked for", () => {
  assert.deepEqual(offFold(400.6, 160), { open: true, fits: true, max: 400 });
  assert.deepEqual(offFold(100, 160), { open: false, fits: false, max: null });
  assert.deepEqual(offFold(-500, 160, true), { open: true, fits: false, max: null }, "opened by hand: its usual share");
  assert.equal(offFold(400, 160, false).open, false, "folded by hand");
});
