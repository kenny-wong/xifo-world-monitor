// Areas of the World monitor page: a mini map of Vana'diel's regions (a bubble per region, sized by the bots there,
// on the game's own world map when the FFXI client has it)
// and the areas table grouped by nation (city + starting region) and then by region.
import { REGION_OF, NATION_OF_REGION } from './regions.js';
import { areaJa, dual, dualText, regionJa, regionLabel } from './lang.js';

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
// the frozen north at the top, Aht Urhgan off to the west.
export const POS = {
  "San d'Oria": [36, 50], Ronfaure: [86, 72], Norvallen: [112, 50], Zulkheim: [104, 104],
  Fauregandi: [150, 24], Valdeaunia: [118, 16], 'Qufim Island': [186, 26], Jeuno: [184, 64],
  "Li'Telor": [232, 44], "Tu'Lia": [262, 16], Derfland: [150, 92], Movalpolos: [118, 138],
  Gustaberg: [164, 146], Bastok: [122, 178], Kuzotz: [178, 194], Vollbow: [222, 204],
  Aragoneu: [258, 84], Kolshushu: [240, 126], Sarutabaruta: [282, 140], Windurst: [322, 178],
  'Elshimo Lowlands': [330, 118], 'Elshimo Uplands': [338, 82],
  'Tavnazian Archipelago': [22, 122], Tavnazia: [20, 150],
  'West Aht Urhgan': [30, 186], 'Mamool Ja Savagelands': [62, 204], Halvung: [84, 186], Arrapago: [22, 208], Alzadaal: [56, 172],
};

// Where each region sits on the game's world map (512 x 512, "menumap conquest"). Placed by hand from the map's
// landmarks: the three nations are its compass stars (San d'Oria top left, Bastok lower left, Windurst lower right),
// Qufim is the crescent north of the strait where Jeuno stands, Elshimo the island in the south-east. Aht Urhgan lies
// far to the west, off the map: its regions sit in a framed box in the open southern sea.
export const WORLD_POS = {
  "San d'Oria": [176, 158], Ronfaure: [146, 190], Norvallen: [226, 146], Zulkheim: [158, 242], Fauregandi: [232, 104],
  Valdeaunia: [284, 88], 'Qufim Island': [314, 162], Jeuno: [284, 204], "Li'Telor": [432, 196], "Tu'Lia": [335, 124],
  Derfland: [252, 238], Movalpolos: [196, 274], Gustaberg: [252, 290], Bastok: [221, 316], Kuzotz: [108, 352],
  Vollbow: [146, 402], Aragoneu: [334, 228], Kolshushu: [398, 296], Sarutabaruta: [336, 290], Windurst: [349, 332],
  'Elshimo Lowlands': [392, 402], 'Elshimo Uplands': [468, 350], 'Tavnazian Archipelago': [40, 292], Tavnazia: [30, 262],
  'West Aht Urhgan': [214, 458], 'Mamool Ja Savagelands': [264, 478], Halvung: [314, 458], Arrapago: [364, 478],
  Alzadaal: [414, 458], Promyvion: [386, 112], Dynamis: [482, 296], 'Sea routes': [262, 398], Other: [470, 40],
};
export const SHORT = { 'West Aht Urhgan': 'W. Aht Urhgan', 'Mamool Ja Savagelands': 'Mamool Ja', 'Tavnazian Archipelago': 'Tavnazian Arch.' };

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

// The mini map: the game's own world map when the FFXI client has it (worldFile, as on the NMs tab), else a sketch.
function drawMap(zones, place, onPick, worldFile) {
  const box = $('#minimap');
  box.innerHTML = '';
  const real = worldFile != null;
  const pos = real ? WORLD_POS : POS;
  const k = real ? 1.35 : 1; // (bubbles and words a little larger on the bigger map)
  const totals = regionTotals(zones);
  const max = Math.max(1, ...Object.values(totals).map((t) => t.bots));
  const svg = el('svg', { viewBox: real ? '0 0 512 512' : '0 0 360 220', class: `mapsvg${real ? ' real' : ''}`, role: 'img',
    'aria-label': 'Mini map: bot players by region' }, box);
  if (real) {
    el('image', { href: `/api/map?file=${worldFile}`, x: 0, y: 0, width: 512, height: 512 }, svg);
    el('rect', { x: 190, y: 430, width: 250, height: 74, rx: 6, class: 'm-inset' }, svg);
    el('text', { x: 196, y: 441, class: 'm-group' }, svg).textContent = 'Aht Urhgan (far to the west, off this map)';
  } else {
    el('text', { x: 4, y: 216, class: 'm-note' }, svg).textContent = 'sketch, not to scale';
    el('text', { x: 10, y: 166, class: 'm-group' }, svg).textContent = 'Aht Urhgan';
  }

  // empty regions first (small dots), then the busy ones on top, biggest last; on the real map the extra places
  // (Dynamis, Promyvion, sea routes, elsewhere) only when bots are there
  const names = Object.keys(pos).filter((n) => POS[n] || (real && totals[n]?.bots))
    .sort((a, b) => (totals[a]?.bots || 0) - (totals[b]?.bots || 0));
  for (const name of names) {
    const [x, y] = pos[name];
    const t = totals[name];
    const bots = t ? t.bots : 0;
    const nation = nationOf(name);
    const r = (bots ? 3 + 15 * Math.sqrt(bots / max) : 2.5) * k;
    const selected = place === `r:${name}` || (place === `g:${nation || name}`);
    const g = el('g', { class: `m-region ${nation ? NATION_CLASS[nation] : 'n-other'} ${bots ? '' : 'empty'} ${selected ? 'sel' : ''}`, tabindex: bots ? 0 : -1 }, svg);
    el('circle', { cx: x, cy: y, r, class: 'm-bubble' }, g);
    if (t && t.players) el('circle', { cx: x, cy: y, r: r + 4 * k, class: 'm-you' }, g);
    if (bots) {
      if (real) {
        // (names near the edges are anchored inwards, so they are never cut off)
        const anchor = x < 72 ? 'start' : x > 440 ? 'end' : 'middle';
        const tx = anchor === 'start' ? Math.max(2, x - r) : anchor === 'end' ? Math.min(510, x + r) : x;
        el('text', { x: tx, y: y + r + 9 * k, class: 'm-label', 'text-anchor': anchor }, g).textContent = regionLabel(name, SHORT[name]);
      } else {
        const ly = LABEL_ABOVE.has(name) ? y - r - 4 : y + r + 9;
        el('text', { x, y: ly, class: 'm-label', 'text-anchor': 'middle' }, g).textContent = name;
      }
      if (r >= 9 * k) el('text', { x, y: y + 3.5 * k, class: 'm-count', 'text-anchor': 'middle' }, g).textContent = fmt(bots);
    }
    // a hit target larger than the bubble
    const hit = el('circle', { cx: x, cy: y, r: Math.max(10 * k, r + 3), class: 'm-hit' }, g);
    hit.addEventListener('mousemove', (e) => {
      const areas = t ? t.areas.slice().sort((a, b) => b.bots - a.bots).slice(0, 5)
        .map((a) => `${esc(dualText(a.area, areaJa(a.zone)))}: ${fmt(a.bots)}${a.players ? ' (you)' : ''}`).join('<br>') : '';
      showTip(`<b>${esc(name)}</b>${nation ? ` <span class="muted">(${esc(nation)})</span>` : ''}<br>${fmt(bots)} bots online${t && t.hunting ? `, ${fmt(t.hunting)} hunting` : ''}${t && t.bots ? `<br>average level ${(t.lvlSum / t.bots).toFixed(1)}` : ''}${t && t.crowd ? `<br>crowd ${fmt(t.crowd)}` : ''}${t && t.field ? `, ${t.field} field part${t.field === 1 ? 'y' : 'ies'}` : ''}${areas ? `<br><span class="muted">${areas}</span>` : ''}`, e.clientX, e.clientY);
    });
    hit.addEventListener('mouseleave', hideTip);
    if (bots) {
      const pick = () => onPick(place === `r:${name}` ? null : `r:${name}`);
      hit.addEventListener('click', pick);
      g.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(); } });
    }
  }
  const other = totals.Other;
  if (!real && other && other.bots) {
    el('text', { x: 356, y: 216, class: 'm-note', 'text-anchor': 'end' }, svg).textContent = `${fmt(other.bots)} elsewhere`;
  }
}

// How much a count changed over the last `windowS` seconds: samples are { t, v } oldest first (the page keeps one
// per answer of the World monitor). 0 with fewer than two samples in the window. DOM-free (tested).
export function trendOf(samples, now, windowS = 60) {
  const recent = samples.filter((s) => s.t >= now - windowS && s.t <= now);
  if (recent.length < 2) return 0;
  return recent[recent.length - 1].v - recent[0].v;
}

// ------------------------------------------------------------------ the grouped table
export function drawAreas(zones, view, onPickPlace, onPickZone, worldFile = null) {
  drawMap(zones, view.place, onPickPlace, worldFile);
  const rows = [];
  for (const g of groupRows(zones)) {
    const open = view.place === `g:${g.name}`;
    const cls = g.nation ? NATION_CLASS[g.name] : 'n-other';
    rows.push(`<tr class="grp ${open ? 'sel' : ''}" data-place="g:${esc(g.name)}">
      <td><span class="swatch ${cls}"></span>${dual(g.name, regionJa(g.name))}${g.players ? ' <span class="you" title="You are here">you</span>' : ''}</td>
      <td class="num">${g.bots || ''}</td><td class="num">${g.hunting || ''}</td>
      <td class="num">${g.bots ? (g.lvlSum / g.bots).toFixed(1) : ''}</td><td class="num">${g.crowd || ''}</td><td class="num">${g.field || ''}</td></tr>`);
    for (const z of g.areas.sort((a, b) => b.bots - a.bots || a.area.localeCompare(b.area))) {
      const field = (z.field || []).map((p) => `Lv${p.lvl} ${p.jobs} (${p.alive} up, ${p.kills} kills, ${p.state})`).join('\n');
      rows.push(`<tr data-zone="${z.zone}" class="sub ${view.zone === z.zone ? 'sel' : ''}">
        <td>${dual(z.area, areaJa(z.zone))}${z.players ? ' <span class="you" title="You are here">you</span>' : ''}</td><td class="num">${z.bots || ''}</td><td class="num">${z.hunting || ''}</td>
        <td class="num">${z.avg_lvl || ''}</td><td class="num">${z.crowd || ''}</td>
        <td class="num" title="${esc(field)}">${(z.field || []).length || ''}</td></tr>`);
    }
  }
  $('#areas tbody').innerHTML = rows.join('') || '<tr><td colspan="6" class="empty">No one online</td></tr>';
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
