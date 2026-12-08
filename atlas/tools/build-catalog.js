// Build public/data/zones.json from tools/areas.json, tools/places.json,
// public/data/zone-shapes.json (made by tools/make_zones.py), tools/links.json (tools/build-links.js) and
// tools/map-fits.json (tools/fit_maps.py).
//
//   node tools/build-catalog.js
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { buildCatalog } from "./catalog-build.js";

const root = new URL("../", import.meta.url);
const read = (p) => JSON.parse(readFileSync(new URL(p, root), "utf8"));

const areas = read("tools/areas.json").filter((a) => !a.skip);
const links = read("tools/links.json");
const out = buildCatalog(areas, read("tools/places.json"), read("public/data/zone-shapes.json"), links.links, {
  ships: links.ships,
  entrances: [...(links.maws || []), ...read("tools/entrances.json").entrances.map((e) => e.slice(0, 5))],
  exits: links.exits,
  fits: existsSync(new URL("tools/map-fits.json", root)) ? read("tools/map-fits.json") : null,
});
writeFileSync(new URL("public/data/zones.json", root), JSON.stringify(out));

const counts = {};
for (const z of out.zones) counts[z.exp] = (counts[z.exp] || 0) + 1;
const unplaced = out.zones.filter((z) => !z.at).map((z) => z.name);
console.log(`${out.zones.length} areas (${out.zones.filter((z) => z.fit).length} fitted to the game), ${out.links.length} links, ${out.ships.length} ship routes, ${out.entrances.length} entrances`, counts);
if (unplaced.length) console.log(`not on the map (${unplaced.length}):`, unplaced.join(", "));
