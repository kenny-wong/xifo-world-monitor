import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { EXP_KEYS, KINDS, filterZones } from "../public/js/catalog.js";
import { EXP_NAMES, KIND_NAMES, LANGS, STRINGS, areaName, expName, kindName, pickLang, regionName, t } from "../public/js/i18n.js";
import { OWN_WORDS } from "../public/js/words.js";

test("every page string, expansion and kind has English and Japanese", () => {
  for (const [k, v] of Object.entries(STRINGS)) for (const l of LANGS) assert.ok(v[l] && v[l].trim(), `${k}.${l} missing`);
  for (const k of EXP_KEYS) for (const l of LANGS) assert.equal(EXP_NAMES[k][l].length, 2, `${k}.${l}`);
  for (const k of Object.keys(KINDS)) for (const l of LANGS) assert.ok(KIND_NAMES[k]?.[l], `kind ${k}.${l}`);
});

test("placeholders match between the languages", () => {
  const holes = (s) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort().join();
  for (const [k, v] of Object.entries(STRINGS)) assert.equal(holes(v.en), holes(v.ja), `${k} placeholders differ`);
});

test("t fills placeholders and falls back sensibly", () => {
  assert.equal(t("reached", "en", { n: 3 }), "Reached from here (3)");
  assert.equal(t("reached", "ja", { n: 3 }), "ここから行けるエリア（3）");
  assert.equal(t("nope", "ja"), "nope");
  assert.equal(t("today", "fr"), "today");
});

test("every static data-i18n key in the page exists", () => {
  const html = readFileSync(new URL("../public/index.html", import.meta.url), "utf8");
  const keys = [...html.matchAll(/data-i18n(?:-ph|-title|-aria)?="(\w+)"/g)].map((m) => m[1]);
  assert.ok(keys.length > 20);
  for (const k of keys) assert.ok(STRINGS[k], `index.html uses unknown key ${k}`);
});

test("the language: saved choice first, else the browser's", () => {
  assert.equal(pickLang("ja", ["en-GB"]), "ja");
  assert.equal(pickLang(undefined, ["ja-JP", "en"]), "ja");
  assert.equal(pickLang("xx", ["en-US"]), "en");
  assert.equal(pickLang(null, []), "en");
});

test("names come from the client in Japanese, the catalogue in English", () => {
  const names = { zones: { 100: { en: "West Ronfaure", ja: "西ロンフォール" } }, regions: { Ronfaure: "ロンフォール" } };
  const z = { id: 100, name: "West Ronfaure" };
  assert.equal(areaName(z, names, "ja"), "西ロンフォール");
  assert.equal(areaName(z, names, "en"), "West Ronfaure");
  assert.equal(areaName({ id: 5, name: "Uleguerand Range" }, names, "ja"), "Uleguerand Range");
  assert.equal(areaName(z, null, "ja"), "West Ronfaure");
  assert.equal(regionName("Ronfaure", names, "ja"), "ロンフォール");
  assert.equal(regionName("Ulbuka", names, "ja"), "Ulbuka");
  assert.equal(expName("cop", "ja"), "プロマシアの呪縛");
  assert.equal(expName("cop", "en", true), "Promathia");
  assert.equal(kindName("dungeon", "ja"), "ダンジョン");
});

test("search finds areas by either language's name", () => {
  const zones = [
    { id: 9, name: "ソ・ジヤ", aka: ["Pso'Xja"], exp: "cop" },
    { id: 100, name: "西ロンフォール", aka: ["West Ronfaure"], exp: "original" },
  ];
  assert.deepEqual(filterZones(zones, { query: "ソジヤ" }).map((z) => z.id), [9]);
  assert.deepEqual(filterZones(zones, { query: "psoxja" }).map((z) => z.id), [9]);
  assert.deepEqual(filterZones(zones, { query: "ロンフォール" }).map((z) => z.id), [100]);
  assert.deepEqual(filterZones(zones, { query: "west" }).map((z) => z.id), [100]);
});

test("the other language's name, and English back after the page swapped names", async () => {
  const { otherName } = await import("../public/js/i18n.js");
  const names = { zones: { 9: { en: "Pso'Xja", ja: "ソ・ジヤ" } } };
  const z = { id: 9, name: "Pso'Xja", en: "Pso'Xja" };
  assert.equal(otherName(z, names, "en"), "ソ・ジヤ");
  assert.equal(otherName(z, names, "ja"), "Pso'Xja");
  z.name = "ソ・ジヤ"; // the page shows Japanese names, then goes back to English
  assert.equal(areaName(z, names, "en"), "Pso'Xja");
  assert.equal(otherName({ id: 5, name: "Uleguerand Range" }, names, "ja"), "");
});

test("(monitor 2.43.0) the language choice is for game names and terms; the page's words stay English", async () => {
  const { WORDS, TERM_KEYS, wordsFor, startLang, namePair, LANG_KEY } = await import("../public/js/i18n.js");
  assert.equal(WORDS, "en");
  assert.equal(wordsFor("liveFind", "ja"), "en");
  for (const k of TERM_KEYS) {
    assert.ok(STRINGS[k], `${k} is a page string`);
    assert.equal(wordsFor(k, "ja"), "ja", `${k} follows the choice`);
  }
  const lang = readFileSync(new URL("../../world_monitor/lang.js", import.meta.url), "utf8");
  const keys = readFileSync(new URL("../../world_monitor/site.js", import.meta.url), "utf8");
  const start = keys.match(/KEYS = '([^']+)'/)[1];
  assert.equal(LANG_KEY, `${start}lang:v1`, "the World monitor's key (world_monitor/lang.js)");
  assert.match(lang, /lang:v1/);
  assert.equal(startLang("ja", "en", ["en"]), "ja", "the shared choice first");
  assert.equal(startLang(null, "ja", ["en"]), "ja", "on its own: the older setting");
  assert.equal(startLang(null, "ja", ["ja-JP"], true), "en", "in the World monitor with no choice yet: its English");
  assert.deepEqual(namePair("Western Altepa Desert", "西アルテパ砂漠", "ja"), ["西アルテパ砂漠", "Western Altepa Desert"]);
  assert.deepEqual(namePair("Western Altepa Desert", "西アルテパ砂漠", "en"), ["Western Altepa Desert", "西アルテパ砂漠"]);
  assert.deepEqual(namePair("Pso'Xja", "", "ja"), ["Pso'Xja", ""]);
  assert.deepEqual(namePair("Same", "Same", "ja"), ["Same", ""]);
});

test("a word is this page's own (words.js) or shared, never both", () => {
  const shared = readFileSync(new URL("../public/js/i18n.js", import.meta.url), "utf8");
  for (const k of Object.keys(OWN_WORDS)) assert.doesNotMatch(shared, new RegExp(`^  ${k}: `, "m"), k);
});
