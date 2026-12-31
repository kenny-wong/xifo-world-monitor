// The left panel of the NMs tab as a list: the regions with their NMs, a region opened to its areas, or the NMs found
// by name. What an NM is doing, the names and the ticks come from nms.js. DOM-free (tested in Node).
import { esc, fmt } from './me-format.js';

const LANDS = ["San d'Oria", 'Bastok', 'Windurst', 'Jeuno']; // (the nations' regions first, as the map's colours go)

// The NMs shown, by region and area: [{ region, land, nms, up, zones: [{ zone, nms: [NM], up }] }].
// regionOf(zone), landOf(region): the nation it belongs to or null, inOrder(zones): an area list sorted,
// upCount([NM]): how many of them are up (0 where that is not known).
export function areaGroups(list, { regionOf, landOf, inOrder, upCount }) {
  const byZone = new Map();
  for (const n of list) {
    if (!byZone.has(n.zone)) byZone.set(n.zone, []);
    byZone.get(n.zone).push(n);
  }
  const byRegion = new Map();
  for (const zone of byZone.keys()) {
    const region = regionOf(zone);
    if (!byRegion.has(region)) byRegion.set(region, []);
    byRegion.get(region).push(zone);
  }
  const rank = (land) => (LANDS.includes(land) ? LANDS.indexOf(land) : LANDS.length);
  return [...byRegion].map(([region, ids]) => {
    const zones = inOrder(ids).map((zone) => ({ zone, nms: byZone.get(zone), up: upCount(byZone.get(zone)) }));
    const sum = (of) => zones.reduce((total, z) => total + of(z), 0);
    return { region, land: landOf(region), nms: sum((z) => z.nms.length), up: sum((z) => z.up), zones };
  }).sort((a, b) => rank(a.land) - rank(b.land) || a.region.localeCompare(b.region));
}

// Is a region open? The picked one is, or every one while `all` (a number button is on: then the list is short);
// flipped: the regions you clicked, which are the other way round.
export const isOpen = (region, picked, flipped, all) => (all || region === picked) !== flipped.has(region);

const upText = (n) => (n ? `<span class="nl-up">${fmt(n)} up</span>` : '<span></span>');
const nmsText = (n) => `${fmt(n)} NM${n === 1 ? '' : 's'}`;

// The list. p: open(region), zone: the picked area, you: Map(area -> true, or 'last' when you logged out there),
// regionName / zoneName: the names shown, regionTitle / zoneTitle: both languages for the hover, landClass(region),
// beaten([NM]): how many are beaten.
export function areaListHtml(groups, p) {
  return groups.map((g) => {
    const open = p.open(g.region);
    const here = g.zones.map((z) => p.you.get(z.zone)).find(Boolean); // (a closed region says that you are in it)
    return `<button type="button" class="nl-region ${p.landClass(g.region)}${open ? ' open' : ''}" data-list-region="${esc(g.region)}" aria-expanded="${open}" title="${esc(p.regionTitle(g.region))}: ${nmsText(g.nms)}">`
      + `<i aria-hidden="true"></i><span class="nl-name">${esc(p.regionName(g.region))}${open ? '' : youTag(here)}</span>${upText(g.up)}<span class="nl-n">${fmt(g.nms)}</span></button>`
      + (open ? g.zones.map((z) => zoneRow(z, p)).join('') : '');
  }).join('');
}

const youTag = (you) => (!you ? '' : you === 'last'
  ? ' <span class="you away" title="You were here when you logged out">you</span>' : ' <span class="you" title="You are here">you</span>');

function zoneRow(z, p) {
  const beaten = p.beaten(z.nms);
  const all = beaten === z.nms.length;
  const picked = z.zone === p.zone;
  return `<button type="button" class="nl-zone${picked ? ' sel' : ''}" data-zone="${z.zone}"${picked ? ' aria-current="true"' : ''} title="${esc(p.zoneTitle(z.zone))}: ${nmsText(z.nms.length)}${beaten ? `, ${fmt(beaten)} beaten` : ''}">`
    + `<span class="nl-name">${esc(p.zoneName(z.zone))}${youTag(p.you.get(z.zone))}</span>${upText(z.up)}`
    + `<span class="nl-n${all ? ' all' : ''}">${all ? '&#10003; ' : ''}${fmt(z.nms.length)}</span></button>`;
}

// What the World map is told of the areas: { area: [NMs your filters show, all its NMs] }, without the ones that never
// spawn, and without areas that have none.
export function zoneCounts(nms, fits) {
  const out = {};
  for (const n of nms) {
    if (n.kind === 'unused') continue;
    const c = out[n.zone] || (out[n.zone] = [0, 0]);
    c[1] += 1;
    if (fits(n)) c[0] += 1;
  }
  return out;
}
