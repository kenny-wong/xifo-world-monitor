// Areas of the World monitor page: a mini map of Vana'diel's regions (a bubble per region, sized by the bots there,
// on the game's own world map when the FFXI client has it)
// and the areas table grouped by nation (city + starting region) and then by region.
import { REGION_OF, NATION_OF_REGION } from './regions.js';
import { areaJa, dual, dualText, regionJa, regionLabel } from './lang.js';
import { attachZoom, homeView, pictureTransform, project, zoomText } from './map-zoom.js';

const $ = (sel) => document.querySelector(sel);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = (n) => Number(n || 0).toLocaleString();
const SVG = 'http://www.w3.org/2000/svg';

// nation colours: the first three slots of the validated dark palette (all pairs pass, colour-blind included);
// every other region is neutral grey. Names are always written too, so colour is never the only cue.
export const NATIONS = ["San d'Oria", 'Bastok', 'Windurst'];
const NATION_CLASS = { "San d'Oria": 'n-sandy', Bastok: 'n-bastok', Windurst: 'n-windy' };

// Where each region sits on the mini map (viewBox 0 0 360 220). A sketch of Vana'diel, not a traced map:
// San d'Oria in the north-west, Bastok in the south, Windurst in the south-east, Jeuno in the middle,
// the frozen north at the top, Tavnazia off to the west. (2.25.0) Aht Urhgan lies east, across the Gugru Blue: its
// regions are on a map of their own (EAST_SKETCH), reached by the button at the main map's east edge.
export const POS = {
  "San d'Oria": [36, 50], Ronfaure: [86, 72], Norvallen: [112, 50], Zulkheim: [104, 104],
  Fauregandi: [150, 24], Valdeaunia: [118, 16], 'Qufim Island': [186, 26], Jeuno: [184, 64],
  "Li'Telor": [232, 44], "Tu'Lia": [262, 16], Derfland: [150, 92], Movalpolos: [118, 138],
  Gustaberg: [164, 146], Bastok: [122, 178], Kuzotz: [178, 194], Vollbow: [222, 204],
  Aragoneu: [258, 84], Kolshushu: [240, 126], Sarutabaruta: [282, 140], Windurst: [322, 178],
  'Elshimo Lowlands': [330, 118], 'Elshimo Uplands': [338, 82],
  'Tavnazian Archipelago': [22, 122], Tavnazia: [20, 150],
};

// Where each region sits on the game's world map (512 x 512, "menumap conquest"). Placed by hand from the map's
// landmarks: the three nations are its compass stars (San d'Oria top left, Bastok lower left, Windurst lower right),
// Qufim is the crescent north of the strait where Jeuno stands, Elshimo the island in the south-east. (2.25.0, user
// 2026-12-05) Aht Urhgan (Aradjiah, the Near East) lies east of Mindartia, off this map; it was wrongly called west.
// Its regions are on the game's own Near East map (EAST_POS), reached by the button at this map's east edge.
export const WORLD_POS = {
  "San d'Oria": [176, 158], Ronfaure: [146, 190], Norvallen: [226, 146], Zulkheim: [158, 242], Fauregandi: [232, 104],
  Valdeaunia: [284, 88], 'Qufim Island': [314, 162], Jeuno: [284, 204], "Li'Telor": [432, 196], "Tu'Lia": [335, 124],
  Derfland: [252, 238], Movalpolos: [196, 274], Gustaberg: [252, 290], Bastok: [221, 316], Kuzotz: [108, 352],
  Vollbow: [146, 402], Aragoneu: [334, 228], Kolshushu: [398, 296], Sarutabaruta: [336, 290], Windurst: [349, 332],
  'Elshimo Lowlands': [392, 402], 'Elshimo Uplands': [468, 350], 'Tavnazian Archipelago': [40, 292], Tavnazia: [30, 262],
  Promyvion: [386, 112], Dynamis: [482, 296], 'Sea routes': [262, 398], Other: [470, 40],
};

// (2.25.0, user 2026-12-05: "add another world map that can jump to and go back to main map") Aht Urhgan's map.
// EAST_POS: on the game's Near East map (512 x 512, "menumap m_ex3_rg", file EAST_FILE in world_monitor_maps.py),
// placed by hand from its landmarks: the Arrapago Islands are the big island in the north (Caedarva Mire, Nashmau),
// Mount Zhayolm (Halvung) the round island in the middle, Al Zahbi and Whitegate where the western lands meet the
// eastern mainland (with Bhaflau north of them), Wajaom and Mamook the southern lands, Alzadaal's ruins under the sea
// west of Mount Zhayolm. EAST_SKETCH: the same for the sketch drawn when the FFXI client is not there.
export const EAST_POS = {
  Arrapago: [236, 146], Alzadaal: [192, 300], Halvung: [289, 287], 'West Aht Urhgan': [376, 282],
  'Mamool Ja Savagelands': [312, 370],
};
export const EAST_SKETCH = {
  Arrapago: [160, 56], Alzadaal: [96, 128], Halvung: [178, 124], 'West Aht Urhgan': [264, 112],
  'Mamool Ja Savagelands': [222, 176],
};
export const EAST_REGIONS = Object.keys(EAST_POS);
export const isEast = (region) => Object.hasOwn(EAST_POS, region);

// Which map a tab shows: the user's choice ('main' or 'east'), else the one with your own region on it. DOM-free (tested).
export function sheetFor(choice, youRegions = []) {
  if (choice === 'main' || choice === 'east') return choice;
  return [...youRegions].some(isEast) ? 'east' : 'main';
}

// The button that swaps the maps (SVG markup): on the main map, at its east edge, to Aht Urhgan; on Aht Urhgan's map,
// at its top left, back to Vana'diel. real: on the game's 512 picture (else a sketch w x h); note: a count shown on
// it ("12 bots", "8 NMs, 2 up"); you: you are on the other map (a gold edge and YOU). DOM-free (tested).
export function sheetButton(to, { real = true, w = 512, h = 512, note = '', you = false } = {}) {
  const east = to === 'east';
  const big = real;
  const bw = big ? (east ? 150 : 132) : (east ? 100 : 86);
  const bh = big ? (note ? 36 : 24) : 16;
  const x = east ? w - bw - (big ? 6 : 3) : (big ? 6 : 3);
  const y = east ? h - bh - (big ? 6 : 3) : (big ? 6 : 3);
  const title = east ? 'Aht Urhgan \u2192' : "\u2190 Vana'diel";
  const tip = east ? 'Aht Urhgan lies east, across the Gugru Blue: show its map' : "Back to the map of Vana'diel";
  const fs = big ? 12 : 8;
  let out = `<g class="sheet-btn${you ? ' you' : ''}" data-sheet="${east ? 'east' : 'main'}" tabindex="0" role="button" aria-label="${esc(tip)}">`
    + `<title>${esc(tip)}${note ? ` (${esc(note)})` : ''}</title>`
    + `<rect x="${x}" y="${y}" width="${bw}" height="${bh}" rx="${big ? 7 : 4}" class="sheet-btn-bg"/>`;
  if (big && note) {
    out += `<text x="${x + bw / 2}" y="${y + 15}" class="sheet-btn-text" text-anchor="middle" style="font-size: ${fs}px">${title}</text>`
      + `<text x="${x + bw / 2}" y="${y + 29}" class="sheet-btn-note" text-anchor="middle" style="font-size: ${fs - 2}px">${esc(note)}</text>`;
  } else {
    const line = !big && note ? `${title}  ${note}` : title;
    out += `<text x="${x + bw / 2}" y="${(y + bh / 2 + fs * 0.36).toFixed(1)}" class="sheet-btn-text" text-anchor="middle" style="font-size: ${fs}px">${esc(line)}</text>`;
  }
  if (you) {
    const tw = big ? 26 : 18;
    const th = big ? 11 : 8;
    const tx = east ? x + 4 : x + bw - tw - 4;
    out += `<rect x="${tx}" y="${y - th / 2}" width="${tw}" height="${th}" rx="${th / 2}" class="w-you-pill"/>`
      + `<text x="${tx + tw / 2}" y="${y + th * 0.3}" class="w-you-tag" style="font-size: ${big ? 7.5 : 5.5}px">YOU</text>`;
  }
  return `${out}</g>`;
}
// (2.25.0) the swap button answers a click and Enter / Space; onSheet(to) redraws the tab with that map
export function bindSheetButtons(root, onSheet) {
  for (const b of root.querySelectorAll('.sheet-btn')) {
    const go = (e) => { e.stopPropagation(); onSheet(b.dataset.sheet); };
    b.addEventListener('click', go);
    b.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(e); } });
  }
}
export const SHORT = { 'West Aht Urhgan': 'W. Aht Urhgan', 'Mamool Ja Savagelands': 'Mamool Ja', 'Tavnazian Archipelago': 'Tavnazian Arch.' };

// (2.12.0, user 2026-12-04: "based on the nation, use different color for the grouping of region") whose lands each
// region counts as on the maps (both tabs): the three nations and Jeuno, each with its city and the regions around it,
// as the game's own world map draws them (San d'Oria and Bastok on Quon, Windurst on Mindartia, Jeuno on the strait).
// By where they lie and how they are reached: Zulkheim (La Theine, Valkurm, Konschtat) is San d'Oria's road south,
// Movalpolos is under Bastok's mines, Aragoneu and Li'Telor are Mindartia's interior, and the frozen north (Fauregandi,
// Valdeaunia) goes with Jeuno, which holds the line against the north. Tavnazia, Aht Urhgan and the places of no
// region stay neutral. This is the maps' grouping only: the areas table keeps NATION_OF_REGION (city + starting region).
export const NATION_LANDS = {
  "San d'Oria": ["San d'Oria", 'Ronfaure', 'Norvallen', 'Zulkheim'],
  Bastok: ['Bastok', 'Gustaberg', 'Movalpolos', 'Kuzotz', 'Vollbow'],
  Windurst: ['Windurst', 'Sarutabaruta', 'Kolshushu', 'Aragoneu', "Li'Telor", 'Elshimo Lowlands', 'Elshimo Uplands'],
  Jeuno: ['Jeuno', 'Derfland', 'Qufim Island', 'Fauregandi', 'Valdeaunia', "Tu'Lia"],
};
export const MAP_NATIONS = Object.keys(NATION_LANDS);
export const NATION_TITLE = {
  "San d'Oria": "Kingdom of San d'Oria", Bastok: 'Republic of Bastok', Windurst: 'Federation of Windurst', Jeuno: 'Grand Duchy of Jeuno',
};
const LAND_OF = Object.fromEntries(Object.entries(NATION_LANDS).flatMap(([n, rs]) => rs.map((r) => [r, n])));
const LAND_CLASS = { "San d'Oria": 'n-sandy', Bastok: 'n-bastok', Windurst: 'n-windy', Jeuno: 'n-jeuno' };
export const landOf = (region) => LAND_OF[region] || null;
export const landClass = (region) => LAND_CLASS[landOf(region)] || 'n-other';
export const isCapital = (region) => Object.hasOwn(NATION_LANDS, region);
// Where a region's name goes on the game's world map when not centred below its mark: [x, y, text-anchor], or null.
// San d'Oria's goes above its crest, as Ronfaure's bubble sits just below-left of it. (Gustaberg's stays below its
// bubble, over the top of Bastok's crest: the names are drawn over every mark, and a crest's count sits low in it.)
// (x, y): the mark's centre, r: its radius, k: the map's scale. DOM-free (tested).
export function nameAt(region, x, y, r, k) {
  if (region === "San d'Oria") return [x, y - 1.1 * r - 4 * k, 'middle'];
  return null;
}

// A crest (heater shield) centred on (x, y), s = half its width: a nation's city on the maps. DOM-free (tested).
export function shieldPath(x, y, s) {
  const f = (v) => v.toFixed(1);
  return `M${f(x - s)} ${f(y - s)} H${f(x + s)} V${f(y)} Q${f(x + s)} ${f(y + 0.8 * s)} ${f(x)} ${f(y + 1.25 * s)}`
    + ` Q${f(x - s)} ${f(y + 0.8 * s)} ${f(x - s)} ${f(y)} Z`;
}

// The tint of each nation's lands under the bubbles: a circle of radius r round each of its regions (pos: region ->
// [x, y]), one group per nation, so that its circles merge into one patch (the opacity is the group's, in style.css).
export function landsSvg(pos, r) {
  let out = '<g class="lands" aria-hidden="true">';
  for (const [nation, regions] of Object.entries(NATION_LANDS)) {
    out += `<g class="land ${LAND_CLASS[nation]}">`;
    for (const region of regions) if (pos[region]) out += `<circle cx="${pos[region][0]}" cy="${pos[region][1]}" r="${r}"/>`;
    out += '</g>';
  }
  return `${out}</g>`;
}

// The legend of the maps' nation colours (HTML). A box with the class "real-map" is beside the game's parchment map,
// where Jeuno's colour is darker (style.css).
export function nationLegend() {
  return MAP_NATIONS.map((n) => `<span title="${NATION_TITLE[n]}"><i class="swatch ${LAND_CLASS[n]}"></i>${n}</span>`).join('')
    + '<span><i class="swatch n-other"></i>other regions</span>';
}

export const regionOf = (zone) => REGION_OF[String(zone)] || 'Other';
export const nationOf = (region) => NATION_OF_REGION[region] || null;
// the starting regions sit just above-right of their city on the map: their names go above the bubble
const LABEL_ABOVE = new Set(['Ronfaure', 'Gustaberg', 'Sarutabaruta', 'Jeuno', 'Kolshushu']);

// the group an area is listed under: its nation for a city or starting region, else its region
export const groupOf = (zone) => nationOf(regionOf(zone)) || regionOf(zone);

// a filter key: "g:<group>" (a nation or region group of the table) or "r:<region>" (a bubble of the map)
export function inPlace(zone, place) {
  if (!place) return true;
  const kind = place.slice(0, 2);
  const name = place.slice(2);
  if (kind === 'g:') return groupOf(zone) === name;
  if (kind === 'r:') return regionOf(zone) === name;
  return true;
}

export function placeLabel(place) {
  if (!place) return '';
  return place.slice(2);
}

// ------------------------------------------------------------------ sums
function regionTotals(zones) {
  const out = {};
  for (const z of zones) {
    const r = regionOf(z.zone);
    const t = out[r] || (out[r] = { region: r, bots: 0, hunting: 0, lvlSum: 0, players: 0, crowd: 0, field: 0, areas: [] });
    t.bots += z.bots;
    t.hunting += z.hunting;
    t.lvlSum += (z.avg_lvl || 0) * z.bots;
    t.players += z.players;
    t.crowd += z.crowd || 0;
    t.field += (z.field || []).length;
    t.areas.push(z);
  }
  return out;
}

function groupRows(zones) {
  const groups = {};
  for (const z of zones) {
    const g = groupOf(z.zone);
    const t = groups[g] || (groups[g] = { name: g, nation: NATIONS.includes(g), bots: 0, hunting: 0, lvlSum: 0, players: 0, crowd: 0, field: 0, areas: [] });
    t.bots += z.bots;
    t.hunting += z.hunting;
    t.lvlSum += (z.avg_lvl || 0) * z.bots;
    t.players += z.players;
    t.crowd += z.crowd || 0;
    t.field += (z.field || []).length;
    t.areas.push(z);
  }
  // nations first (in their usual order), then the other regions with the most bots
  return Object.values(groups).sort((a, b) => {
    const na = NATIONS.indexOf(a.name);
    const nb = NATIONS.indexOf(b.name);
    if (na !== -1 || nb !== -1) return (na === -1 ? 99 : na) - (nb === -1 ? 99 : nb);
    return b.bots - a.bots || a.name.localeCompare(b.name);
  });
}

// ------------------------------------------------------------------ mini map
function el(name, attrs = {}, parent = null) {
  const node = document.createElementNS(SVG, name);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (parent) parent.appendChild(node);
  return node;
}

function showTip(html, x, y) {
  const tip = $('#tip');
  tip.innerHTML = html;
  tip.hidden = false;
  tip.style.left = `${Math.min(window.innerWidth - tip.offsetWidth - 8, x + 14)}px`;
  tip.style.top = `${Math.max(8, y - tip.offsetHeight - 10)}px`;
}
const hideTip = () => { $('#tip').hidden = true; };

// (2.18.0) a bot's dot colour by what it is doing: the colours of the "What they are doing" bars
export const KIND_COLOR = {
  hunt: '--hunt', 'party hunt': '--party', 'your party': '--you', town: '--town', idle: '--idle', craft: '--craft',
  gather: '--craft', fish: '--craft', market: '--market', quest: '--quest', battlefield: '--quest',
};
const kindFill = (kind) => `var(${KIND_COLOR[kind] || '--idle'})`;

// (2.19.1) where to draw bots that stand (nearly) on one spot, a party for one: the first stays, the others in a small
// ring round it, so every bot has a dot of its own to see and click. points: [[x, y], ...] -> the same, moved.
// DOM-free (tested).
export function spreadDots(points, near = 6, ring = 8) {
  const groups = [];
  const out = points.map((p) => {
    const g = groups.find((gg) => Math.abs(gg.x - p[0]) <= near && Math.abs(gg.y - p[1]) <= near);
    if (!g) { groups.push({ x: p[0], y: p[1], n: 1 }); return [p[0], p[1]]; }
    const k = g.n;
    g.n += 1;
    const r = ring * (1 + Math.floor((k - 1) / 6) * 0.9); // (6 round the first, then a wider ring)
    const a = ((k - 1) % 6) * (Math.PI / 3) + Math.floor((k - 1) / 6) * (Math.PI / 6);
    return [Math.round((g.x + r * Math.cos(a)) * 10) / 10, Math.round((g.y + r * Math.sin(a)) * 10) / 10];
  });
  return out;
}

// (2.18.0) which of an area's maps (floors) the area map shows first: the one you stand on, else the one with the most
// bots, else the first. maps: [{map}], bots / players: [{map}]. DOM-free (tested).
export function firstFloor(maps, bots, players) {
  if (!maps.length) return null;
  const mine = players.find((p) => maps.some((m) => m.map === p.map));
  if (mine) return mine.map;
  const count = (m) => bots.filter((b) => b.map === m.map).length;
  return maps.reduce((best, m) => (count(m) > count(best) ? m : best), maps[0]).map;
}

// (2.83.0, user 2026-12-21: "If I am logged out, show me the last on location") the players to mark on the maps:
// those logged in, else the one seen last in the travel history (/api/world "last", newest first) with "seen" = when.
// DOM-free (tested).
export function youOrLast(players, last) {
  if (players && players.length) return players;
  const p = (last || [])[0];
  return p && p.zone != null ? [{ ...p, seen: p.t }] : [];
}

// (2.83.0) where you were last, on an area map at screen spot x, y: the gold dot in a still dashed ring (no pulse),
// "Last seen" and how long ago. DOM-free (tested).
export function youMarkAway(x, y, p, now) {
  const when = agoText(p.seen, now);
  return `<g class="you-mark away"><circle cx="${x}" cy="${y}" r="12" class="you-ring"/><circle cx="${x}" cy="${y}" r="6.5" class="you-dot"/>`
    + `<text x="${x}" y="${y - 12}" class="you-label">Last seen ${esc(when)}</text>`
    + `<title>${esc(p.name)} was last seen here${p.grid ? ` (${p.grid})` : ''}, ${esc(when)}${p.lvl ? ` (Lv${p.lvl} ${esc(p.job || '')})` : ''}</title></g>`;
}

// How long ago a time was, short: "just now", "12 min ago", "3 h ago", "2 days ago". DOM-free (tested).
export function agoText(t, now = Date.now() / 1000) {
  const s = Math.max(0, now - t);
  if (s < 60) return 'just now';
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  const d = Math.floor(s / 86400);
  return `${d} day${d === 1 ? '' : 's'} ago`;
}

// (2.18.0) the open area's map: its maps, bots and players from /api/area, fetched again at most every few seconds
const AREA = { zone: null, data: null, at: 0, map: null, busy: false, key: null };
const AREA_EVERY_MS = 4000;

// (2.19.3, user: "add zoom and drag to the area map like NMs tab") the area map's zoom, as on the NMs tab
// (map-zoom.js): the picture moves with a CSS transform and the dots are drawn again at their places in the view, so
// they keep their size. Back to the whole map when another picture is shown. AREA_PAINT draws the dots for AVIEW.
const AVIEW = { file: null, ...homeView() };
const APAINTED = homeView(); // the view the dots were last drawn for
let AREA_PAINT = null;
let areaZoomOn = false;
let areaPaintAsked = false;
let areaSliding = false;
// (while a drag goes on, the picture and the dots only slide; the drag's end draws them again)
function setAreaView(v, moving = false) {
  Object.assign(AVIEW, v);
  areaSliding = moving && AVIEW.z === APAINTED.z;
  if (areaPaintAsked) return;
  areaPaintAsked = true;
  requestAnimationFrame(() => {
    areaPaintAsked = false;
    const box = $('#am-pic .nm-mapbox');
    if (areaSliding && box) {
      box.querySelector('img').style.transform = pictureTransform(AVIEW);
      box.querySelector('svg').style.transform = `translate(${((AVIEW.x - APAINTED.x) / 512) * 100}%, ${((AVIEW.y - APAINTED.y) / 512) * 100}%)`;
    } else {
      AREA_PAINT?.();
    }
  });
}

// (2.20.0) the area column (Bots tab layout C): shown while an area is picked, the grid getting a fourth column
function showAreaColumn(on) {
  const col = $('#am-col');
  if (!col || col.hidden === !on) return;
  col.hidden = !on;
  col.closest('.layout')?.classList.toggle('has-area', on);
}

// Who is in an area (2.20.0, the Bots tab's "Who is here"): how many bots, their average level, how many at each level
// (one bar per level, or per band of levels when they spread over more than 15) and how many of each main job, most
// first. bots: the /api/area bots ({ lvl, job }). DOM-free (tested).
export function whoIsHere(bots) {
  const lv = bots.map((b) => Number(b.lvl) || 0).filter((v) => v > 0);
  const out = { n: bots.length, avg: lv.length ? Math.round((10 * lv.reduce((a, v) => a + v, 0)) / lv.length) / 10 : null, levels: [], jobs: [] };
  if (lv.length) {
    const lo = Math.min(...lv);
    const hi = Math.max(...lv);
    const step = Math.max(1, Math.ceil((hi - lo + 1) / 15));
    for (let from = lo; from <= hi; from += step) {
      const to = Math.min(hi, from + step - 1);
      out.levels.push({ from, to, n: lv.filter((v) => v >= from && v <= to).length });
    }
  }
  const jobs = {};
  for (const b of bots) if (b.job) jobs[b.job] = (jobs[b.job] || 0) + 1;
  out.jobs = Object.entries(jobs).map(([job, n]) => ({ job, n })).sort((a, b) => b.n - a.n || a.job.localeCompare(b.job));
  return out;
}

function drawWho(bots, opts) {
  const box = $('#am-who');
  if (!box) return;
  if (!bots) { box.innerHTML = '<p class="muted">Loading...</p>'; $('#am-who-note').textContent = ''; return; }
  const w = whoIsHere(bots);
  $('#am-who-note').textContent = w.n ? `${fmt(w.n)} bot${w.n === 1 ? '' : 's'}${w.avg != null ? `, average Lv ${w.avg}` : ''}` : '';
  if (!w.n) { box.innerHTML = '<p class="muted">No bots online here.</p>'; return; }
  const top = Math.max(1, ...w.levels.map((l) => l.n));
  const lvTitle = (l) => (l.from === l.to ? `Level ${l.from}` : `Levels ${l.from}-${l.to}`);
  const most = Math.max(1, ...w.jobs.map((j) => j.n));
  box.innerHTML = '<h3>Levels here</h3><div class="hist">'
    + w.levels.map((l) => `<div class="h-col" title="${lvTitle(l)}: ${fmt(l.n)} bot${l.n === 1 ? '' : 's'}"><span class="h-bar" style="height:${(100 * l.n) / top}%"><span class="h-n${l.n ? '' : ' zero'}">${fmt(l.n)}</span></span>`
      + `<span class="h-label">${l.from}</span></div>`).join('')
    + '</div><h3>Jobs here</h3><div class="bars">'
    + w.jobs.map((j) => `<button type="button" class="bar${opts.job === j.job ? ' sel' : ''}" data-job="${esc(j.job)}" title="${opts.job === j.job ? 'Show every job again' : `Show only ${esc(j.job)} in the bot list`}">`
      + `<span class="b-label">${esc(j.job)}</span><span class="b-track"><i class="k-town" style="width:${(100 * j.n) / most}%"></i></span>`
      + `<span class="b-value">${fmt(j.n)}</span></button>`).join('')
    + '</div>';
  box.onclick = (e) => {
    const b = e.target.closest('[data-job]');
    if (b && opts.onPickJob) opts.onPickJob(b.dataset.job);
  };
}

// The Bots tab's area map (2.18.1: a panel of its own above the bot list, the world map stays): the picked area's own
// game map with every online bot at its real spot (a dot in its activity's colour; the mouse on it names the bot, a
// click opens it) and you (as on the NMs tab). Beside it: a button per floor when the area has more than one, and the
// bots on the shown floor by activity (the mouse on one picks out its dots).
function drawAreaMap(zone, areaName, opts) {
  const col = $('#am-col');
  if (!col) return;
  showAreaColumn(true);
  if (AREA.zone !== zone) Object.assign(AREA, { zone, data: null, at: 0, map: null, key: null });
  if (!AREA.busy && Date.now() - AREA.at > AREA_EVERY_MS) {
    AREA.busy = true;
    fetch(`/api/area?zone=${zone}`).then((r) => r.json()).then((d) => {
      if (AREA.zone !== zone) return;
      Object.assign(AREA, { data: d, at: Date.now() });
      d.players = youOrLast(d.players, d.last); // (2.83.0) logged out: where you were last
      if (AREA.map == null || !d.maps.some((m) => m.map === AREA.map)) AREA.map = firstFloor(d.maps, d.bots, d.players);
      if (!col.hidden) drawAreaMap(zone, areaName, opts);
    }).catch(() => {}).finally(() => { AREA.busy = false; });
  }
  const d = AREA.data;
  const maps = d ? d.maps : [];
  const m = maps.find((mm) => mm.map === AREA.map);
  const placed = d ? d.bots.filter((b) => b.c) : [];
  const onMap = m ? placed.filter((b) => b.map === m.map) : [];
  const all = d ? d.bots.length : 0;
  $('#am-name').innerHTML = `${esc(areaName)}${opts.mine ? ' <span class="you" title="Shown because you are here: pick an area in the table to see another">your area</span>' : ''}`;
  $('#am-note').textContent = !d ? 'Loading...'
    : `${fmt(onMap.length)} of ${fmt(all)} bot${all === 1 ? '' : 's'} on this map${all - placed.length ? `, ${all - placed.length} without a position` : ''}`;
  $('#am-close').onclick = opts.onClose;

  const floors = $('#am-floors');
  floors.hidden = maps.length < 2;
  floors.innerHTML = maps.length > 1 ? maps.map((mm, k) => {
    const n = placed.filter((b) => b.map === mm.map).length;
    const you = d.players.some((p) => p.map === mm.map);
    return `<button type="button" data-map="${mm.map}" class="${mm.map === AREA.map ? 'on' : ''}">Map ${esc(mm.label ?? String(k + 1))}${n ? ` <span class="muted">${n}</span>` : ''}${you ? ` <span class="you${d.players[0].seen ? ' away' : ''}">${d.players[0].seen ? 'last seen' : 'you'}</span>` : ''}</button>`;
  }).join('') : '';
  floors.onclick = (e) => {
    const btn = e.target.closest('button[data-map]');
    if (btn) { AREA.map = Number(btn.dataset.map); drawAreaMap(zone, areaName, opts); }
  };

  // the bots on this floor by activity, most first, in the dots' colours
  const counts = {};
  for (const b of onMap) counts[b.kind || 'online'] = (counts[b.kind || 'online'] || 0) + 1;
  const kinds = $('#am-kinds');
  kinds.innerHTML = Object.entries(counts).sort((a, b) => b[1] - a[1]).map(([k, n]) => `<div class="am-kind" data-kind="${esc(k)}">`
    + `<i class="am-sw" style="background: ${kindFill(k)}"></i><span>${esc(opts.kindLabel ? opts.kindLabel(k) : k)}</span><b>${fmt(n)}</b></div>`).join('')
    + (d && d.players.some((p) => p.c && m && p.map === m.map) ? `<div class="am-kind"><i class="am-sw am-sw-you${d.players[0].seen ? ' away' : ''}"></i><span>${d.players[0].seen ? `You, last seen ${esc(agoText(d.players[0].seen))}` : 'You'}</span></div>` : '')
    + (d && !onMap.length && m ? '<p class="muted">No bot with a position on this map.</p>' : '');
  kinds.onmouseover = (e) => {
    const row = e.target.closest('.am-kind[data-kind]');
    const svg = $('#am-pic svg');
    if (!svg) return;
    AREA.picked = row ? row.dataset.kind : null; // (kept, so a redraw of the dots keeps the picked ones)
    svg.classList.toggle('picking', !!row);
    svg.querySelectorAll('.am-bot').forEach((c) => c.classList.toggle('picked', !!row && c.dataset.kind === row.dataset.kind));
  };
  kinds.onmouseleave = () => { AREA.picked = null; $('#am-pic svg')?.classList.remove('picking'); };
  drawWho(d ? d.bots : null, opts);

  // (the picture is put in once per area and map; each refresh changes only the dots, so it never flickers)
  const pic = $('#am-pic');
  const key = `${zone}:${m ? `${m.file}:${d.map_v}` : d ? 'none' : 'wait'}`;
  if (AREA.key !== key || !pic.firstChild) {
    AREA.key = key;
    if (!d) pic.innerHTML = '<p class="am-empty">Loading the map...</p>';
    else if (!m) pic.innerHTML = `<p class="am-empty">${d.maps_ok ? 'The game has no map of this area.' : 'Area maps need the FFXI client folder (ffxi_client_dir in the kit config).'}</p>`;
    else {
      // (2.19.2, user: "why the mini map quality look bad") the small picture first (quick, and the NMs tab's cards
      // may have it already), then the full one (2048 x 2048 from an HD map pack) as soon as it has come: the panel
      // is wider than 512 pixels, so the small one alone looked blurred
      pic.innerHTML = `<div class="am-box nm-mapbox" title="Scroll to zoom, drag to move, double-click for the whole map">`
        + `<img src="${mapSrc(m.file, true, d.map_v)}" data-file="${m.file}" alt="" width="512" height="512"><svg viewBox="0 0 512 512"></svg>`
        + '<div class="nm-zoombar"><button type="button" data-zoom="out" title="Zoom out" aria-label="Zoom out">&minus;</button>'
        + '<span class="nm-zoom-level"></span><button type="button" data-zoom="in" title="Zoom in" aria-label="Zoom in">+</button>'
        + '<button type="button" data-zoom="reset" title="The whole map">Reset</button></div></div>';
      if (AVIEW.file !== m.file) Object.assign(AVIEW, homeView(), { file: m.file });
      const full = new Image();
      full.onload = () => {
        const shown = pic.querySelector('img');
        if (shown && shown.dataset.file === String(m.file)) shown.src = full.src;
      };
      full.src = mapSrc(m.file, false, d.map_v);
    }
    const svg = pic.querySelector('svg');
    if (svg && opts.onPickBot) svg.onclick = (e) => { const c = e.target.closest('.am-bot'); if (c) opts.onPickBot(Number(c.dataset.id)); };
    if (!areaZoomOn) { attachZoom(pic, () => AVIEW, setAreaView); areaZoomOn = true; } // (#am-pic stays; its box is replaced)
  }
  // the dots and you at their places in the zoomed view (bots on one spot fanned out on screen, so a zoom splits them)
  AREA_PAINT = () => {
    const box = pic.querySelector('.nm-mapbox');
    if (!box || !m) return;
    const P = (c) => project(AVIEW, c);
    const at = spreadDots(onMap.map((b) => P(b.c)));
    const dots = onMap.map((b, i) => `<circle cx="${at[i][0]}" cy="${at[i][1]}" r="5.5" class="am-bot${AREA.picked === (b.kind || 'online') ? ' picked' : ''}" data-id="${b.id}" data-kind="${esc(b.kind || 'online')}" style="fill: ${kindFill(b.kind)}">`
      + `<title>${esc(b.name)}  Lv${b.lvl} ${esc(b.job)}${b.sub ? `/${esc(b.sub)}` : ''}${b.doing ? `: ${esc(b.doing)}` : ''}${b.hpp != null ? ` (${b.hpp}% HP)` : ''}${b.grid ? `  ${b.grid}` : ''}</title></circle>`).join('');
    const many = d.players.length > 1;
    const yous = d.players.filter((p) => p.c && p.map === m.map).map((p) => {
      const [x, y] = P(p.c);
      return p.seen ? youMarkAway(x, y, p) : `<g class="you-mark"><circle cx="${x}" cy="${y}" r="12" class="you-pulse"/><circle cx="${x}" cy="${y}" r="6.5" class="you-dot"/>`
        + `<text x="${x}" y="${y - 12}" class="you-label">${esc(many ? p.name : 'You')}</text></g>`;
    }).join('');
    const svg = box.querySelector('svg');
    svg.innerHTML = dots + yous;
    svg.style.transform = '';
    Object.assign(APAINTED, { z: AVIEW.z, x: AVIEW.x, y: AVIEW.y });
    box.querySelector('img').style.transform = pictureTransform(AVIEW);
    box.classList.toggle('zoomed', AVIEW.z > 1);
    box.querySelector('.nm-zoom-level').textContent = zoomText(AVIEW);
  };
  AREA_PAINT();
}

// (2.20.2) a map picture's address, as nms.js mapUrl: small for the 512 copy, and v the mark of the HD packs in use
// (/api/world and /api/area map_v), so the browser's day-long copy of a picture goes when a pack changes. DOM-free.
export const mapSrc = (file, small, v) => `/api/map?file=${file}${small ? '&size=512' : ''}&v=${encodeURIComponent(v ?? 'game')}`;

// The mini map: the game's own world map when the FFXI client has it (worldFile, as on the NMs tab), else a sketch.
// (2.25.0) two maps: Vana'diel, and Aht Urhgan's (the game's Near East map, eastFile) behind the button at its east
// edge. botsSheet is the one the user picked (null: the one where you are), kept while the page is open.
let botsSheet = null;
function drawMap(zones, place, onPick, worldFile, mapV, eastFile = null) {
  const box = $('#minimap');
  box.innerHTML = '';
  const totals = regionTotals(zones);
  const youRegions = Object.keys(totals).filter((r) => totals[r].players);
  const sheet = sheetFor(botsSheet, youRegions);
  const east = sheet === 'east';
  const real = east ? eastFile != null : worldFile != null;
  const pos = east ? (real ? EAST_POS : EAST_SKETCH) : (real ? WORLD_POS : POS);
  const k = real ? 1.35 : 1; // (bubbles and words a little larger on the bigger map)
  const max = Math.max(1, ...Object.values(totals).map((t) => t.bots));
  const svg = el('svg', { viewBox: real ? '0 0 512 512' : '0 0 360 220', class: `mapsvg${real ? ' real' : ''}${east ? ' east' : ''}`, role: 'img',
    'aria-label': east ? 'Mini map of Aht Urhgan: bot players by region' : 'Mini map: bot players by region' }, box);
  if (real) el('image', { href: mapSrc(east ? eastFile : worldFile, false, mapV), x: 0, y: 0, width: 512, height: 512 }, svg);
  else {
    el('text', { x: 4, y: 216, class: 'm-note' }, svg).textContent = 'sketch, not to scale';
    if (east) el('text', { x: 356, y: 14, class: 'm-group', 'text-anchor': 'end' }, svg).textContent = 'Aht Urhgan (Near East)';
  }
  // (2.12.0) each nation's lands tinted in its colour under the bubbles (none in Aht Urhgan)
  if (!east) svg.insertAdjacentHTML('beforeend', landsSvg(pos, real ? 34 : 22));
  box.closest('.panel')?.classList.toggle('real-map', real); // (its legend and table swatches in the map's colours)
  // the button to the other map, with what is there: Aht Urhgan's bots on the main map, the rest on Aht Urhgan's
  const there = Object.entries(totals).filter(([r]) => isEast(r) !== east);
  const thereBots = there.reduce((n, [, t]) => n + t.bots, 0);
  const swap = () => sheetButton(east ? 'main' : 'east', { real, w: real ? 512 : 360, h: real ? 512 : 220,
    note: thereBots ? `${fmt(thereBots)} bot${thereBots === 1 ? '' : 's'}` : '', you: there.some(([, t]) => t.players) });
  const redraw = (to) => { botsSheet = to; drawMap(zones, place, onPick, worldFile, mapV, eastFile); };

  // empty regions first (small dots), then the busy ones on top, biggest last; on the real map the extra places
  // (Dynamis, Promyvion, sea routes, elsewhere) only when bots are there
  const names = Object.keys(pos).filter((n) => east || POS[n] || (real && totals[n]?.bots))
    .sort((a, b) => isCapital(b) - isCapital(a) || (totals[a]?.bots || 0) - (totals[b]?.bots || 0)); // (cities first: no crest hides a name)
  // (2.12.0) the names in a layer of their own over every mark, so that no bubble or crest hides one
  const labels = el('g', { class: 'm-labels', 'aria-hidden': 'true' });
  const youSpots = []; // (2.17.9) where you are: [x, y, outer radius of the bubble], marked over every bubble below
  for (const name of names) {
    const [x, y] = pos[name];
    const t = totals[name];
    const bots = t ? t.bots : 0;
    const nation = nationOf(name);
    const capital = isCapital(name);
    // (2.12.0) a nation's city is a crest in its colour, there even with no bots, and named after its nation
    const r = Math.max(capital ? 7 : 0, bots ? 3 + 15 * Math.sqrt(bots / max) : 2.5) * k;
    const selected = place === `r:${name}` || (place === `g:${nation || name}`);
    const g = el('g', { class: `m-region ${landClass(name)} ${bots ? '' : 'empty'} ${capital ? 'capital' : ''} ${selected ? 'sel' : ''}`, tabindex: bots ? 0 : -1 }, svg);
    if (capital) el('path', { d: shieldPath(x, y - 0.12 * r, r), class: 'm-bubble' }, g);
    else el('circle', { cx: x, cy: y, r, class: 'm-bubble' }, g);
    if (t && t.players) youSpots.push([x, y, r + (capital ? 0.25 * r : 0)]);
    // (2.25.0) Aht Urhgan's map has only five regions on an unfamiliar map: their names show even with no bots
    if (east && !bots) {
      el('text', { x, y: y + r + 9 * k, class: 'm-label m-empty', 'text-anchor': 'middle' }, labels).textContent = real ? regionLabel(name, SHORT[name]) : name;
    }
    if (capital && !bots) {
      const [tx, ty, anchor] = (real && nameAt(name, x, y, r, k)) || [x, y + r * 1.1 + 9 * k, 'middle'];
      el('text', { x: tx, y: ty, class: 'm-label m-nation', 'text-anchor': anchor }, labels).textContent = regionLabel(name);
    }
    if (bots) {
      if (real) {
        // (names near the edges are anchored inwards, so they are never cut off)
        const edge = x < 72 ? 'start' : x > 440 ? 'end' : 'middle';
        const [tx, ty, anchor] = nameAt(name, x, y, r, k)
          || [edge === 'start' ? Math.max(2, x - r) : edge === 'end' ? Math.min(510, x + r) : x, y + r * (capital ? 1.1 : 1) + 9 * k, edge];
        el('text', { x: tx, y: ty, class: `m-label${capital ? ' m-nation' : ''}`, 'text-anchor': anchor }, labels).textContent = regionLabel(name, SHORT[name]);
      } else {
        const ly = LABEL_ABOVE.has(name) && !capital ? y - r - 4 : y + r * (capital ? 1.1 : 1) + 9;
        el('text', { x, y: ly, class: `m-label${capital ? ' m-nation' : ''}`, 'text-anchor': 'middle' }, labels).textContent = name;
      }
      if (r >= 9 * k) el('text', { x, y: y + (capital ? 0.25 * r : 0) + 3.5 * k, class: 'm-count', 'text-anchor': 'middle' }, g).textContent = fmt(bots);
    }
    // a hit target larger than the bubble
    const hit = el('circle', { cx: x, cy: y, r: Math.max(10 * k, r + 3), class: 'm-hit' }, g);
    hit.addEventListener('mousemove', (e) => {
      const areas = t ? t.areas.slice().sort((a, b) => b.bots - a.bots).slice(0, 5)
        .map((a) => `${esc(dualText(a.area, areaJa(a.zone)))}: ${fmt(a.bots)}${a.players ? ' (you)' : ''}`).join('<br>') : '';
      showTip(`<b>${esc(name)}</b>${landOf(name) ? ` <span class="muted">(${esc(NATION_TITLE[landOf(name)])})</span>` : ''}<br>${fmt(bots)} bots online${t && t.hunting ? `, ${fmt(t.hunting)} hunting` : ''}${t && t.bots ? `<br>average level ${(t.lvlSum / t.bots).toFixed(1)}` : ''}${t && t.crowd ? `<br>crowd ${fmt(t.crowd)}` : ''}${t && t.field ? `, ${t.field} field part${t.field === 1 ? 'y' : 'ies'}` : ''}${areas ? `<br><span class="muted">${areas}</span>` : ''}`, e.clientX, e.clientY);
    });
    hit.addEventListener('mouseleave', hideTip);
    if (bots) {
      const pick = () => onPick(place === `r:${name}` ? null : `r:${name}`);
      hit.addEventListener('click', pick);
      g.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(); } });
    }
  }
  // (2.17.9, user 2026-12-04: "highlight me in Bots world map, same as NMs tab") the NMs tab's mark: a turning gold
  // dashed ring round your region's bubble with a gold YOU tag at its upper right, drawn over every bubble
  const rings = el('g', { class: 'm-rings', 'aria-hidden': 'true' }, svg);
  for (const [x, y, out] of youSpots) {
    const ry = out + 7 * k;
    const w = 22 * k;
    const h = 10 * k;
    const tx = x + ry * 0.72;
    const ty = y - ry * 0.72;
    el('circle', { cx: x, cy: y, r: ry, class: 'w-you-halo' }, rings);
    el('circle', { cx: x, cy: y, r: ry, class: 'w-you' }, rings);
    el('rect', { x: tx - w / 2, y: ty - h / 2, width: w, height: h, rx: h / 2, class: 'w-you-pill' }, rings);
    el('text', { x: tx, y: ty + h * 0.3, class: 'w-you-tag', style: `font-size: ${(7 * k).toFixed(1)}px` }, rings).textContent = 'YOU';
  }
  svg.appendChild(labels);
  svg.insertAdjacentHTML('beforeend', swap());
  bindSheetButtons(svg, redraw);
  const other = totals.Other;
  if (!real && !east && other && other.bots) {
    el('text', { x: 356, y: 216, class: 'm-note', 'text-anchor': 'end' }, svg).textContent = `${fmt(other.bots)} elsewhere`;
  }
}

// (2.20.1) How fast a count changes, per minute, over the last `windowS` seconds: samples are { t, v } oldest first
// (the page keeps one per answer of the World monitor). Returns { rate, span } with span the seconds the samples
// cover (less than the window just after the page opens); rate 0 when they cover under 30 s, since one bot more in
// one 5 s step would read as 12 a minute. DOM-free (tested).
export function rateOf(samples, now, windowS = 300) {
  const recent = samples.filter((s) => s.t >= now - windowS && s.t <= now);
  if (recent.length < 2) return { rate: 0, span: 0 };
  const span = recent[recent.length - 1].t - recent[0].t;
  if (span < 30) return { rate: 0, span };
  return { rate: ((recent[recent.length - 1].v - recent[0].v) * 60) / span, span };
}

// ------------------------------------------------------------------ the grouped table
// (2.17.9) the region picked on the map that the table follows: the rows are sorted by bots and move at each refresh,
// so the table keeps the region's first row at its top until the user scrolls the table themselves
const follow = { region: null, on: false };
let mineClosed = null; // (2.21.0) the area whose "your area" map was closed (shown again once you are elsewhere)
// opts: onPickBot(id) for a dot on the area map, kindLabel(kind) for its activity names, job (the bot list's job
// filter) and onPickJob(job) for a job in Who is here
export function drawAreas(zones, view, onPickPlace, onPickZone, worldFile = null, opts = {}) {
  drawMap(zones, view.place, onPickPlace, worldFile, opts.mapV, opts.eastFile ?? null);
  // (2.18.0) an area picked in the table: its own map with every bot at its spot (2.18.1: in its own panel)
  const open = view.zone != null ? zones.find((z) => z.zone === view.zone) : null;
  // (2.21.0, user: "by default show the mini map of where user in") nothing picked: your own area's map, without
  // filtering the bot list. Its Close hides it until you go to another area.
  const mine = !open && opts.myZone != null && opts.myZone !== mineClosed ? zones.find((z) => z.zone === opts.myZone) : null;
  if (opts.myZone !== mineClosed) mineClosed = null;
  if (open) drawAreaMap(view.zone, open.area, { ...opts, onClose: () => onPickZone(view.zone) });
  else if (mine) drawAreaMap(mine.zone, mine.area, { ...opts, mine: true, onClose: () => { mineClosed = mine.zone; showAreaColumn(false); } });
  else showAreaColumn(false);
  const rows = [];
  const region = view.place && view.place.startsWith('r:') ? view.place.slice(2) : null;
  for (const g of groupRows(zones)) {
    const open = view.place === `g:${g.name}`;
    const cls = g.nation ? NATION_CLASS[g.name] : landClass(g.name); // (2.12.0) a region group in its nation's map colour
    rows.push(`<tr class="grp ${open ? 'sel' : ''}${g.name === region ? ' in-place' : ''}" data-place="g:${esc(g.name)}">
      <td><span class="swatch ${cls}"></span>${dual(g.name, regionJa(g.name))}${g.players ? ' <span class="you" title="You are here">you</span>' : ''}</td>
      <td class="num">${g.bots || ''}</td><td class="num">${g.hunting || ''}</td>
      <td class="num">${g.bots ? (g.lvlSum / g.bots).toFixed(1) : ''}</td><td class="num">${g.crowd || ''}</td><td class="num">${g.field || ''}</td></tr>`);
    for (const z of g.areas.sort((a, b) => b.bots - a.bots || a.area.localeCompare(b.area))) {
      const field = (z.field || []).map((p) => `Lv${p.lvl} ${p.jobs} (${p.alive} up, ${p.kills} kills, ${p.state})`).join('\n');
      const zr = regionOf(z.zone);
      rows.push(`<tr data-zone="${z.zone}" data-region="${esc(zr)}" class="sub ${view.zone === z.zone ? 'sel' : ''}${zr === region ? ' in-place' : ''}">
        <td>${dual(z.area, areaJa(z.zone))}${z.players ? ' <span class="you" title="You are here">you</span>' : ''}</td><td class="num">${z.bots || ''}</td><td class="num">${z.hunting || ''}</td>
        <td class="num">${z.avg_lvl || ''}</td><td class="num">${z.crowd || ''}</td>
        <td class="num" title="${esc(field)}">${(z.field || []).length || ''}</td></tr>`);
    }
  }
  $('#areas tbody').innerHTML = rows.join('') || '<tr><td colspan="6" class="empty">No one online</td></tr>';
  // (2.17.9, user 2026-12-04: "when I click on the region, the below area should jump to that area") a region picked
  // on the map scrolls the table to its first row (its group's row when the region is a group of its own)
  if (region !== follow.region) Object.assign(follow, { region, on: !!region, smooth: true });
  const first = follow.on && $('#areas tbody tr.in-place');
  const box = first && first.closest('.scroll');
  if (box && !box.dataset.follow) {
    // (the user's own scrolling, by wheel, touch, drag or keys, ends the following)
    box.dataset.follow = '1';
    for (const ev of ['wheel', 'touchstart', 'pointerdown', 'keydown']) box.addEventListener(ev, () => { follow.on = false; }, { passive: true });
  }
  if (box && box.scrollHeight > box.clientHeight + 1) {
    const head = $('#areas thead')?.getBoundingClientRect().height || 0;
    const top = Math.max(0, box.scrollTop + first.getBoundingClientRect().top - box.getBoundingClientRect().top - head);
    if (Math.abs(top - box.scrollTop) > 1) box.scrollTo({ top, behavior: follow.smooth ? 'smooth' : 'auto' });
  } else if (first && follow.smooth) first.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  follow.smooth = false;
  $('#areas tbody').onclick = (e) => {
    const grp = e.target.closest('tr[data-place]');
    if (grp) {
      onPickPlace(view.place === grp.dataset.place ? null : grp.dataset.place);
      return;
    }
    const tr = e.target.closest('tr[data-zone]');
    if (tr) onPickZone(Number(tr.dataset.zone));
  };
}
