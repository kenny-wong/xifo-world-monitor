import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { BANDS, DOING, JOBS, codeOf, countPlayers, fanOut, isGone, isStale, jobText, listPlayers, present, regionCounts } from "../public/js/online.js";

const T = 1000000;
const row = (id, more = {}) => ({ id, name: `N${id}`, job: "WAR", sub: "", lvl: 10, slvl: 0, zone: 100, x: 0, y: 0, z: 0, doing: "town", every: 60, t: T, ...more });
const read = (p) => readFileSync(new URL(`../public/${p}`, import.meta.url), "utf8");

test("a player fades when a sync is late and goes when two were missed", () => {
  assert.ok(!isStale(row("a"), T + 90) && isStale(row("a"), T + 100));
  assert.ok(!isGone(row("a"), T + 150) && isGone(row("a"), T + 160));
  assert.ok(!isStale(row("a", { every: 3600 }), T + 5000), "judged by their own interval");
  assert.deepEqual(present([row("a"), row("b", { t: T - 500 })], T).map((r) => r.id), ["a"]);
  assert.deepEqual(present(undefined, T), []);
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

test("every job has a symbol, every activity a colour and words", async () => {
  const { STRINGS } = await import("../public/js/i18n.js");
  const svg = read("img/jobs.svg"), css = read("style.css");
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

test("sharing starts off on the page", () => {
  assert.match(read("index.html"), /data-share="off" aria-pressed="true"/);
});
