import { test } from "node:test";
import assert from "node:assert/strict";
import {
  capList, dropText, duration, itemName, logName, mapLists, nmKindName, nmNames, placesOn, plainName, pointKinds, span, spawnLines,
} from "../public/js/points.js";

const items = { clipeus: ["Clipeus", "クリペウス"], beetle_jaw: ["Beetle Jaw", "ビートルの顎"] };

test("times read naturally in both languages", () => {
  assert.equal(duration(90), "90 s");
  assert.equal(duration(900), "15 min");
  assert.equal(duration(3600), "1 h");
  assert.equal(duration(3600, "ja"), "1時間");
  assert.equal(span([3600, 7200]), "1-2 h");
  assert.equal(span([75600, 86400], "ja"), "21-24時間");
  assert.equal(span([900, 3600]), "15 min-1 h");
  assert.equal(span(300), "5 min");
});

test("an NM's spawn lines cover timers, lotteries, pops and conditions", () => {
  const nm = {
    t: { timer: [3600, 7200], lottery: [{ chance: 15, cooldown: 900, ph: ["Scarab_Beetle"] }], pops: [{ npc: "qm_mycophile", items: ["beetle_jaw"], kis: [] }] },
    cond: ["night only"],
  };
  assert.deepEqual(spawnLines(nm, items, "en"), [
    "Respawns every 1-2 h",
    "15% chance when Scarab Beetle is killed, then not for 15 min",
    "Pop at qm mycophile with Beetle Jaw",
    "night only",
  ]);
  // (monitor 2.43.0) JP: item names in Japanese, the words and times in English
  assert.equal(spawnLines(nm, items, "ja")[2], "Pop at qm mycophile with ビートルの顎");
  assert.equal(spawnLines(nm, items, "ja")[0], "Respawns every 1-2 h");
});

test("drops show per-mille rates as percentages, groups as one of", () => {
  assert.equal(dropText(["clipeus", 1000], items, "en"), "Clipeus 100%");
  assert.equal(dropText(["clipeus", 15], items, "ja"), "クリペウス 1.5%");
  assert.equal(dropText([null, 240, [["clipeus", 50], ["beetle_jaw", 50]]], items, "en"), "one of Clipeus / Beetle Jaw 24%");
  assert.equal(itemName("dragon_heart", items, "en"), "dragon heart");
});

test("names of kinds and logs, and long lists cut short", () => {
  assert.equal(nmKindName("lottery", "ja"), "抽選湧き（PH）");
  assert.equal(logName("AHT_URHGAN", "en"), "Aht Urhgan");
  assert.equal(logName("AHTURHGAN", "ja"), "アトルガン");
  assert.equal(logName("NEW_LOG", "en"), "NEW_LOG");
  assert.deepEqual(capList([1, 2, 3, 4], 2, "en"), [1, 2, "+2 more"]);
});

test("placesOn gives the marks of one floor for the kinds switched on", () => {
  const data = {
    nm: [{ n: "A", at: [[0, 10, 20, "B-1"], [1, 5, 5, "A-1"]] }, { n: "B" }],
    npc: [{ n: "Q", q: ["x"], at: [0, 1, 2, "A-1"] }, { n: "QM", q: ["x"], m: ["y"], at: [0, 3, 4, "A-1"] }, { n: "M", m: ["y"], at: [1, 3, 4, "A-1"] }],
  };
  const on = { nm: true, q: true, m: true };
  assert.deepEqual(placesOn(data, 0, on).map((p) => `${p.kind}:${p.i}`), ["q:0", "q m:1", "nm:0"]);
  assert.deepEqual(placesOn({ ...data, exits: [[230, 0, 1, 1, "A-1", "walk"]] }, 0, { ...on, exit: true }).map((p) => p.kind).at(-1), "exit"); // exits on top
  assert.deepEqual(placesOn(data, 1, on).map((p) => `${p.kind}:${p.i}`), ["m:2", "nm:0"]);
  assert.deepEqual(placesOn(data, 0, { nm: false, q: false, m: true }).map((p) => `${p.kind}:${p.i}`), ["m:1"]);
  assert.deepEqual(pointKinds({ q: [], m: ["y"] }, false), ["m"]);
  assert.deepEqual(placesOn(null, 0, on), []);
});

test("an NM's mark lies on top: a mark it would hide stands beside it", () => {
  const data = {
    nm: [{ n: "Vaa", at: [[0, 248.8, 451.2, "H-14"]] }],
    npc: [{ n: "???", q: ["x"], at: [0, 247.5, 451.2, "H-14"] }, { n: "Far", q: ["x"], at: [0, 100, 100, "C-3"] }],
    tp: [["home", "Home Point #1", 0, 250, 451.2, "H-14"]],
    exits: [[1, 0, 249, 451, "H-14", "walk"]],
  };
  const places = placesOn(data, 0, { nm: true, q: true, tp: true, exit: true });
  assert.deepEqual(places.map((p) => [p.kind, p.aside ?? 0]), [["q", -1], ["q", 0], ["tp", 1], ["nm", 0], ["exit", 0]]);
  assert.deepEqual(placesOn(data, 0, { q: true }).map((p) => p.aside ?? 0), [0, 0]); // the NMs switched off
});

test("NM names: one a spot, once for an NM with many spots, none twice side by side", () => {
  const data = { nm: [
    { n: "Two", at: [[0, 10, 10, "A-1"], [0, 100, 100, "B-2"], [1, 5, 5, "A-1"]] },
    { n: "Many", at: [[0, 0, 0, "A-1"], [0, 200, 0, "D-1"], [0, 210, 0, "D-1"], [0, 400, 0, "G-1"]] },
    { n: "Twin", at: [[0, 300, 300, "F-9"]] }, { n: "Twin", at: [[0, 310, 300, "F-9"]] },
    { n: "Void", vw: [1, "clear", 3], at: [[0, 50, 50, "A-1"]] }, { n: "Nowhere" },
  ] };
  assert.deepEqual(nmNames(data, 0).map((n) => `${n.name}@${n.x},${n.y}:${n.i}`), ["Two@10,10:0", "Two@100,100:0", "Many@200,0:1", "Twin@300,300:2"]);
  assert.deepEqual(nmNames(data, 1).map((n) => n.name), ["Two"]);
  assert.deepEqual(nmNames(null, 0), []);
});

test("an area's Voidwalker spots are drawn once as their own kind, not once per Voidwalker NM", async () => {
  const { voidSpots, POINT_KINDS } = await import("../public/js/points.js");
  const spots = [[0, 10, 10, "A-1"], [0, 20, 20, "B-2"], [1, 5, 5, "A-1"]];
  const data = { nm: [{ n: "HNM", at: [[0, 1, 1, "A-1"]] }, { n: "VW1", vw: [1, "clear", 3], at: spots }, { n: "VW2", vw: [3, "blue", 3], at: spots }] };
  assert.ok(POINT_KINDS.includes("vw"));
  assert.deepEqual(voidSpots(data), spots);
  assert.deepEqual(placesOn(data, 0, { nm: true }).map((p) => `${p.kind}:${p.i}`), ["nm:0"]);
  assert.deepEqual(placesOn(data, 0, { nm: true, vw: true }).map((p) => `${p.kind}:${p.i}`), ["nm:0", "vw:0", "vw:1"]);
  assert.deepEqual(placesOn(data, 1, { vw: true }).map((p) => `${p.kind}:${p.i}`), ["vw:2"]);
  assert.deepEqual(voidSpots({ nm: [{ n: "x" }] }), []);
});

test("each kind of teleport (home point, survival guide...) has its own switch on the area map", async () => {
  const { TP_KINDS, tpShown } = await import("../public/js/points.js");
  assert.deepEqual(TP_KINDS.slice(0, 2), ["home", "guide"]);
  const data = { tp: [["home", "Home Point #1", 0, 1, 1, "A-1"], ["guide", "Survival Guide", 0, 2, 2, "B-2"], ["home", "Home Point #2", 1, 3, 3, "C-3"]] };
  const marks = (on) => placesOn(data, 0, on).map((p) => `${p.tk}:${p.i}`);
  assert.deepEqual(marks({ tp: true }), ["home:0", "guide:1"]);
  assert.deepEqual(marks({ tp: true, tp_guide: false }), ["home:0"]);
  assert.deepEqual(marks({ tp: false, tp_guide: true }), []); // the Teleports switch of older settings still turns them all off
  assert.equal(tpShown({ tp: true }, "guide"), true);
  assert.equal(tpShown({ tp: true, tp_home: false }, "home"), false);
});

test("the big map's side list: this floor first, then the other floors, then what has no spot", () => {
  const d = {
    npc: [{ n: "Far", at: [2, 1, 1, "A-1"] }, { n: "Nowhere" }, { n: "Near", at: [3, 5, 6, "B-2"] }],
    tp: [["home", "Home Point #1", 3, 7, 8, "C-3"], ["guide", "No spot", null]],
    exits: [[107, 1, 9, 9, "D-4", "walk"]],
    nm: [{ n: "Roams", at: [[1, 1, 1, "E-5"], [3, 2, 2, "F-6"]] }],
  };
  const l = mapLists(d, 3);
  assert.deepEqual(l.npc.map((r) => [d.npc[r.i].n, r.here]), [["Near", true], ["Far", false], ["Nowhere", false]]);
  assert.deepEqual(l.npc[0].at, [3, 5, 6, "B-2"]);
  assert.equal(l.npc[2].at, null);
  assert.deepEqual(l.tp, [{ i: 0, at: [3, 7, 8, "C-3"], here: true }], "a teleport with no spot is left out");
  assert.deepEqual(l.exit, [{ i: 0, at: [1, 9, 9, "D-4"], here: false }]);
  assert.equal(l.nm[0].at[3], "F-6", "an NM on several floors: its spot on this one");
  assert.ok(Object.values(mapLists(null, 0)).every((l) => l.length === 0), "no data: every list empty");
});

test("one NM's name written two ways is the same name", () => {
  assert.equal(plainName("Be'Hya Hundredwall"), plainName("BeHya Hundredwall"));
  assert.notEqual(plainName("ノートリアス"), "");
});
