// Build tools/quest-npcs.json: the NPCs that quests and missions use, with where they stand, from a LandSandBoat
// server tree (scripts/quests, scripts/missions, scripts/zones/*/npcs, data/zones/*/npcs.yaml).
//
//   node tools/build-quest-npcs.js [server folder]     (default: XIFO_SERVER, else the kit's config.json server_dir)
//
// Then `python tools/extract_points.py` puts them (and the NMs) on each area's in-game map.
import { existsSync, readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { basename, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { serverFolder } from "./server-folder.js";
import { parseZoneEnum } from "./links-build.js";
import { npcRefs, parseInteraction, parseNpcsYaml, prettyEnum } from "./quests-build.js";

const here = fileURLToPath(new URL(".", import.meta.url));
const server = resolve(serverFolder(process.argv[2]) || ".");
if (!existsSync(join(server, "data/zones"))) {
  console.error(`No data/zones in ${server}: pass the server folder.`);
  process.exit(1);
}
const read = (p) => readFileSync(p, "utf8");
const walk = (dir) => readdirSync(dir).flatMap((f) => {
  const p = join(dir, f);
  return statSync(p).isDirectory() ? walk(p) : p.endsWith(".lua") ? [p] : [];
});
const ids = parseZoneEnum(read(join(server, "scripts/enum/zone.codegen.lua"))); // lower-case enum key -> id

// every NPC with a position, by zone id
const npcs = new Map();
for (const dir of readdirSync(join(server, "data/zones"))) {
  const f = join(server, "data/zones", dir, "npcs.yaml");
  if (!existsSync(f) || !(dir in ids)) continue;
  npcs.set(ids[dir], parseNpcsYaml(read(f)).filter((n) => n.at));
}

const quests = {}, missions = {};
const uses = new Map(); // "zone|npc script" -> { q: Set, m: Set }
const use = (zone, npc, kind, id) => {
  const k = `${zone}|${npc}`;
  if (!uses.has(k)) uses.set(k, { q: new Set(), m: new Set() });
  uses.get(k)[kind].add(id);
};

// interaction-framework scripts: each names its NPCs per zone
for (const f of [...walk(join(server, "scripts/quests")), ...walk(join(server, "scripts/missions"))]) {
  const it = parseInteraction(read(f));
  if (!it) continue;
  const book = it.kind === "quest" ? quests : missions;
  book[it.id] = { t: it.title, log: it.log, ...(it.num ? { num: it.num } : {}) };
  for (const [zone, names] of Object.entries(it.zones)) {
    const z = ids[zone.toLowerCase()];
    if (z == null) continue;
    for (const n of names) use(z, n, it.kind === "quest" ? "q" : "m", it.id);
  }
}

// old-style NPC scripts that check quests or missions themselves
for (const zdir of readdirSync(join(server, "scripts/zones"))) {
  const z = ids[zdir.toLowerCase()];
  const dir = join(server, "scripts/zones", zdir, "npcs");
  if (z == null || !existsSync(dir)) continue;
  for (const f of readdirSync(dir).filter((x) => x.endsWith(".lua"))) {
    const refs = npcRefs(read(join(dir, f)));
    const npc = basename(f, ".lua");
    for (const id of refs.quests) {
      quests[id] ||= { t: prettyEnum(id.split(".")[1]), log: id.split(".")[0].toUpperCase() };
      use(z, npc, "q", id);
    }
    for (const id of refs.missions) {
      missions[id] ||= { t: prettyEnum(id.split(".")[1]), log: id.split(".")[0].toUpperCase() };
      use(z, npc, "m", id);
    }
  }
}

// match the names to the zone's NPCs (by script name, else by shown name)
const zones = {};
let placed = 0, missing = 0;
for (const [k, u] of uses) {
  const [zs, name] = k.split("|");
  const list = npcs.get(Number(zs)) || [];
  const loose = (s) => s.toLowerCase().replace(/[\s_'.-]/g, "");
  let hits = list.filter((n) => n.script === name);
  if (!hits.length) hits = list.filter((n) => loose(n.name) === loose(name) || loose(n.script) === loose(name));
  if (!hits.length) {
    missing++;
    continue;
  }
  for (const n of hits) {
    (zones[zs] ||= []).push({ id: n.id, n: n.name || n.script, at: n.at.map((v) => Math.round(v * 10) / 10), q: [...u.q].sort(), m: [...u.m].sort() });
    placed++;
  }
}
for (const list of Object.values(zones)) list.sort((a, b) => a.id - b.id);
writeFileSync(join(here, "quest-npcs.json"), JSON.stringify({
  _about: "NPCs that quests and missions use, with their position [x, y, z] in the area, from LandSandBoat scripts and data/zones/*/npcs.yaml. Made by tools/build-quest-npcs.js.",
  quests, missions, zones,
}) + "\n");
console.log(`${Object.keys(quests).length} quests, ${Object.keys(missions).length} missions, ${placed} NPCs placed in ${Object.keys(zones).length} areas (${missing} names not found)`);
