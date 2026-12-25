// The people on an area's map (public/js/people.js) and their marks and lists (points.js).
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { goods, PEOPLE_KINDS, personName, personNotes, personShown, rankText, roleText, tieNpcs } from "../public/js/people.js";
import { mapLists, placesOn, plainName, POINT_KINDS } from "../public/js/points.js";

const deegis = { n: "Deegis", k: "shop", r: "shop", at: [[0, 10, 20, "H-6"]], s: [[12448, 168], [12449, 1635, 2], [12450, 20206, 1]] };

test("what a person does, in words, with the craft in the names' language", () => {
  assert.equal(roleText({ k: "guild", r: "gshop", c: 55 }, "en"), "Alchemy: Guild shop");
  assert.equal(roleText({ k: "guild", r: "gshop", c: 55 }, "ja"), "錬金術: Guild shop");
  assert.equal(roleText({ k: "serv", r: "ah" }, "en"), "Auction house");
  assert.equal(roleText({ k: "folk" }, "en"), "");
  assert.equal(personName({ k: "serv", r: "guard", w: ["A", "B"] }), "Conquest guards");
});

test("when a shop sells: its hours, its region, its nation's place", () => {
  assert.deepEqual(personNotes({ k: "guild", r: "gshop", h: [8, 23, 6] }, "en"), ["Open 8:00-23:00, closed on Lightsday (game time)"]);
  assert.deepEqual(personNotes({ k: "shop", r: "region", g: [10, 1] }, "ja", (r) => `<${r}>`), ["Goods from <Qufim>. Sells only while バストゥーク holds it."]);
  assert.equal(rankText(deegis, 1), "1st place only");
  assert.equal(rankText(deegis, undefined), "");
  assert.equal(rankText(deegis, 9), "not always");
  assert.equal(goods({ k: "shop", s: [[1, 0]] }, {}, "en")[0].price, "varies");
  assert.equal(rankText({ k: "guild" }, 4), "Apprentice");
  assert.deepEqual(goods(deegis, { 12448: ["Bronze Cap", "ブロンズキャップ"] }, "ja")[0], { name: "ブロンズキャップ", price: "168", when: "" });
  assert.deepEqual(goods(deegis, {}, "en")[1], { name: "#12449", price: "1,635", when: "1st or 2nd place" });
});

test("a quest NPC who keeps a shop has one mark, with a badge; a townsperson with a quest is listed once", () => {
  const npc = [{ n: "Deegis", q: ["a.B"], at: [0, 10, 20, "H-6"] }, { n: "Old Man", m: ["c.D"], at: [0, 1, 2, "A-1"] }];
  const people = tieNpcs([deegis, { n: "Old Man", k: "folk", at: [[0, 1, 2, "A-1"]] }, { n: "Amar", k: "folk", at: [[0, 3, 4, "A-1"]] },
    { n: "Nomad Moogle", k: "serv", r: "moogle", x: "wotg", at: [[0, 5, 6, "B-1"], [1, 7, 8, "C-1"]] }], npc, plainName);
  const d = { npc, people };
  const all = Object.fromEntries(POINT_KINDS.map((k) => [k, true]));
  const at0 = placesOn(d, 0, all, new Set(["wotg"]));
  assert.deepEqual(at0.map((p) => [p.kind, p.i, p.badge]), [["folk", 2, undefined], ["shop", 0, "q"], ["serv", 3, undefined], ["m", 1, undefined]]);
  assert.deepEqual(placesOn(d, 0, { ...all, q: false, m: false }, new Set()).map((p) => [p.kind, p.badge]), [["folk", undefined], ["shop", undefined]], "no badge with quests off; no moogle before its expansion");
  assert.deepEqual(placesOn(d, 0, { q: true, m: true }).map((p) => p.kind), ["q", "m"], "shops off: the quest NPCs' own marks");
  const l = mapLists(d, 1, new Set(["wotg"]));
  assert.deepEqual(l.folk.map((r) => r.i), [2]);
  assert.deepEqual(l.serv, [{ i: 3, at: [1, 7, 8, "C-1"], here: true }]);
  assert.equal(mapLists(d, 1, new Set()).serv.length, 0);
  assert.ok(personShown({ x: "soa" }, null), "null: every expansion");
});

const dir = new URL("../public/game/people/", import.meta.url);
test("the people made from the game's data are whole", { skip: !existsSync(dir) }, () => {
  const maps = JSON.parse(readFileSync(new URL("../public/game/maps.json", import.meta.url), "utf8"));
  const index = JSON.parse(readFileSync(new URL("../public/game/people.json", import.meta.url), "utf8"));
  const files = readdirSync(dir);
  assert.equal(files.length, Object.keys(index).length);
  for (const f of files) {
    const zone = f.replace(".json", "");
    const { p, items } = JSON.parse(readFileSync(new URL(f, dir), "utf8"));
    const floors = new Set(maps[zone].map((m) => m.map));
    assert.deepEqual(index[zone], PEOPLE_KINDS.map((k) => p.filter((x) => x.k === k).length), zone);
    for (const x of p) {
      assert.ok(x.n || x.w, `${zone}: a person without a name`);
      assert.ok(x.k === "folk" || roleText(x, "en"), `${zone} ${x.n}: no words for ${x.r}`);
      assert.ok(x.at.length && x.at.every((a) => floors.has(a[0])), `${zone} ${x.n}: on no map`);
      if (x.k === "shop" || x.r === "gshop") assert.ok(x.s?.length, `${zone} ${x.n}: a shop that sells nothing`);
      for (const [id, price] of x.s || []) assert.ok(items[id]?.[0] && !items[id][0].startsWith("#") && price >= 0, `${zone} ${x.n}: item ${id}`);
    }
  }
  const mines = JSON.parse(readFileSync(new URL("234.json", dir), "utf8"));
  assert.ok(mines.p.some((x) => x.n === "Deegis" && x.k === "shop") && mines.p.some((x) => x.n === "Abd-al-Raziq" && x.r === "master" && x.c === 55));
  const jeuno = JSON.parse(readFileSync(new URL("245.json", dir), "utf8"));
  assert.ok(jeuno.p.some((x) => x.n === "Porter Moogle" && x.r === "store" && x.x === "abyssea"), "the gear storage moogle");
});
