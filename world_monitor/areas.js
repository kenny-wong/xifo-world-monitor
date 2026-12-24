// The regions of Vana'diel, for the pages' two world maps: where each region sits, whose lands it is, the button between
// the maps, and where you are (or were last).
import { REGION_OF } from './regions.js';

const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// Where each region sits on the sketch map (viewBox 0 0 360 220), drawn when the game's own map is not there. A sketch
// of Vana'diel, not a traced map: San d'Oria in the north-west, Bastok in the south, Windurst in the south-east, Jeuno in
// the middle, the frozen north at the top, Tavnazia off to the west. Aht Urhgan lies east, across the Gugru Blue: its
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
// Qufim is the crescent north of the strait where Jeuno stands, Elshimo the island in the south-east.
// Aht Urhgan (Aradjiah, the Near East) lies east of Mindartia, off this map. Its regions are on the game's own
// Near East map (EAST_POS), reached by the button at this map's east edge.
export const WORLD_POS = {
  "San d'Oria": [176, 158], Ronfaure: [146, 190], Norvallen: [226, 146], Zulkheim: [158, 242], Fauregandi: [232, 104],
  Valdeaunia: [284, 88], 'Qufim Island': [314, 162], Jeuno: [284, 204], "Li'Telor": [432, 196], "Tu'Lia": [335, 124],
  Derfland: [252, 238], Movalpolos: [196, 274], Gustaberg: [252, 290], Bastok: [221, 316], Kuzotz: [108, 352],
  Vollbow: [146, 402], Aragoneu: [334, 228], Kolshushu: [398, 296], Sarutabaruta: [336, 290], Windurst: [349, 332],
  'Elshimo Lowlands': [392, 402], 'Elshimo Uplands': [468, 350], 'Tavnazian Archipelago': [40, 292], Tavnazia: [30, 262],
  Promyvion: [386, 112], Dynamis: [482, 296], 'Sea routes': [262, 398], Other: [470, 40],
};

// Aht Urhgan's map. EAST_POS: on the game's Near East map (512 x 512, "menumap m_ex3_rg", file EAST_FILE in
// world_monitor_maps.py), placed by hand from its landmarks: the Arrapago Islands are the big island in the north (Caedarva Mire, Nashmau),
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
// it ("8 NMs"); you: you are on the other map (a gold edge and YOU). DOM-free (tested).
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

// the swap button answers a click and Enter / Space; onSheet(to) redraws the tab with that map
export function bindSheetButtons(root, onSheet) {
  for (const b of root.querySelectorAll('.sheet-btn')) {
    const go = (e) => { e.stopPropagation(); onSheet(b.dataset.sheet); };
    b.addEventListener('click', go);
    b.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(e); } });
  }
}
export const SHORT = { 'West Aht Urhgan': 'W. Aht Urhgan', 'Mamool Ja Savagelands': 'Mamool Ja', 'Tavnazian Archipelago': 'Tavnazian Arch.' };

// Whose lands each region counts as on the maps: the three nations and Jeuno, each with its city and the regions around
// it, as the game's own world map draws them (San d'Oria and Bastok on Quon, Windurst on Mindartia, Jeuno on the strait).
// By where they lie and how they are reached: Zulkheim (La Theine, Valkurm, Konschtat) is San d'Oria's road south,
// Movalpolos is under Bastok's mines, Aragoneu and Li'Telor are Mindartia's interior, and the frozen north (Fauregandi,
// Valdeaunia) goes with Jeuno, which holds the line against the north. Tavnazia, Aht Urhgan and the places of no
// region stay neutral.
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

// The players to mark on the maps: those logged in, else the one seen last in the travel history (/api/world "last",
// newest first) with "seen" = when. DOM-free (tested).
export function youOrLast(players, last) {
  if (players && players.length) return players;
  const p = (last || [])[0];
  return p && p.zone != null ? [{ ...p, seen: p.t }] : [];
}

// Where you were last, on an area map at screen spot x, y: the gold dot in a still dashed ring (no pulse),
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
