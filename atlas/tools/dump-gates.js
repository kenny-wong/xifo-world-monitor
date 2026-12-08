// Write .cache/gate-pairs.json: every way between two areas as the page places it (gates.js gateLinks, the same calls
// app.js makes), for tools/make_roads.py: { "a-b": [[ax, ay, bx, by, anchorA, anchorB, sureA, sureB], ...] }
// (sure: 2 = the area's fit to the game is checked or at the usual scale, 1 = fitted but unchecked, 0 = placed roughly)..
// Needs public/game/mobs.json (the areas' extents) to match the page exactly; without it only fitted areas match.
//
//   node tools/dump-gates.js
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { gateLinks } from "../public/js/gates.js";
import { EXP_BY_KEY } from "../public/js/catalog.js";

const root = new URL("../", import.meta.url);
const read = (p) => JSON.parse(readFileSync(new URL(p, root), "utf8"));
const data = read("public/data/zones.json");
const mobs = existsSync(new URL("public/game/mobs.json", root)) ? read("public/game/mobs.json") : null;
const extOf = (id) => mobs?.zones?.[id]?.ext || null;
const fits = existsSync(new URL("tools/map-fits.json", root)) ? read("tools/map-fits.json") : {};
// a fit can be trusted when it was checked by hand or sits at the base map's usual scale (tools/fit_maps.py)
// (a past area placed on its present-day twin's drawing counts as unchecked: the land differs a little in the past)
const sure = (z, spot) => (!spot.exact ? 0 : !z.fit ? 1 : fits.manual?.[z.id] || Math.abs(z.fit[0] - 0.2915) < 0.009 ? 2 : 1);
const byId = new Map(data.zones.filter((z) => EXP_BY_KEY[z.exp]).map((z) => [z.id, z]));
const out = {};
const add = (a, b, kinds) => {
  const za = byId.get(a), zb = byId.get(b);
  if (!za?.at || !zb?.at || out[`${a}-${b}`] || out[`${b}-${a}`]) return;
  const pairs = gateLinks(za, zb, kinds, extOf);
  if (pairs) out[`${a}-${b}`] = pairs.map((p) => [...p.a.at, ...p.b.at, p.a.anchor ? 1 : 0, p.b.anchor ? 1 : 0, sure(za, p.a), sure(zb, p.b)]);
};
const WALK = new Set(["walk"]);
for (const [a, b] of data.links || []) add(a, b, WALK);
for (const [a, b, kind] of data.ships || []) add(a, b, new Set([kind]));
for (const [a, b, kind] of data.entrances || []) add(a, b, new Set([kind]));
mkdirSync(new URL(".cache/", root), { recursive: true });
writeFileSync(new URL(".cache/gate-pairs.json", root), JSON.stringify(out));
console.log(`${Object.keys(out).length} links, ${Object.values(out).reduce((n, l) => n + l.length, 0)} ways${mobs ? "" : " (no game/mobs.json: unfitted areas not placed as on the page)"}`);
