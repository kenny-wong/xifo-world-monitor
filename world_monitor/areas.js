// Areas of the World monitor page: a mini map of Vana'diel's regions (a bubble per region, sized by the bots there)
// and the areas table grouped by nation (city + starting region) and then by region.
import { REGION_OF, NATION_OF_REGION } from './regions.js';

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

function drawMap(zones, place, onPick) {
  const box = $('#minimap');
  box.innerHTML = '';
  const totals = regionTotals(zones);
  const max = Math.max(1, ...Object.values(totals).map((t) => t.bots));
  const svg = el('svg', { viewBox: '0 0 360 220', class: 'mapsvg', role: 'img', 'aria-label': 'Mini map: bot players by region' }, box);
  el('text', { x: 4, y: 216, class: 'm-note' }, svg).textContent = 'sketch, not to scale';
  el('text', { x: 10, y: 166, class: 'm-group' }, svg).textContent = 'Aht Urhgan';

  // empty regions first (small grey dots), then the busy ones on top, biggest last
  const names = Object.keys(POS).sort((a, b) => (totals[a]?.bots || 0) - (totals[b]?.bots || 0));
  for (const name of names) {
    const [x, y] = POS[name];
    const t = totals[name];
    const bots = t ? t.bots : 0;
    const nation = nationOf(name);
    const r = bots ? 3 + 15 * Math.sqrt(bots / max) : 2.5;
    const selected = place === `r:${name}` || (place === `g:${nation || name}`);
    const g = el('g', { class: `m-region ${nation ? NATION_CLASS[nation] : 'n-other'} ${bots ? '' : 'empty'} ${selected ? 'sel' : ''}`, tabindex: bots ? 0 : -1 }, svg);
    el('circle', { cx: x, cy: y, r, class: 'm-bubble' }, g);
    if (t && t.players) el('circle', { cx: x, cy: y, r: r + 4, class: 'm-you' }, g);
    if (bots) {
      const ly = LABEL_ABOVE.has(name) ? y - r - 4 : y + r + 9;
      el('text', { x, y: ly, class: 'm-label', 'text-anchor': 'middle' }, g).textContent = name;
      if (r >= 9) el('text', { x, y: y + 3.5, class: 'm-count', 'text-anchor': 'middle' }, g).textContent = fmt(bots);
    }
    // a hit target larger than the bubble
    const hit = el('circle', { cx: x, cy: y, r: Math.max(10, r + 3), class: 'm-hit' }, g);
    hit.addEventListener('mousemove', (e) => {
      const areas = t ? t.areas.slice().sort((a, b) => b.bots - a.bots).slice(0, 5)
        .map((a) => `${esc(a.area)}: ${fmt(a.bots)}${a.players ? ' (you)' : ''}`).join('<br>') : '';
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
  if (other && other.bots) {
    el('text', { x: 356, y: 216, class: 'm-note', 'text-anchor': 'end' }, svg).textContent = `${fmt(other.bots)} elsewhere`;
  }
}

// ------------------------------------------------------------------ the grouped table
export function drawAreas(zones, view, onPickPlace, onPickZone) {
  drawMap(zones, view.place, onPickPlace);
  const rows = [];
  for (const g of groupRows(zones)) {
    const open = view.place === `g:${g.name}`;
    const cls = g.nation ? NATION_CLASS[g.name] : 'n-other';
    rows.push(`<tr class="grp ${open ? 'sel' : ''}" data-place="g:${esc(g.name)}">
      <td><span class="swatch ${cls}"></span>${esc(g.name)}${g.players ? ' <span class="you" title="You are here">you</span>' : ''}</td>
      <td class="num">${g.bots || ''}</td><td class="num">${g.hunting || ''}</td>
      <td class="num">${g.bots ? (g.lvlSum / g.bots).toFixed(1) : ''}</td><td class="num">${g.crowd || ''}</td><td class="num">${g.field || ''}</td></tr>`);
    for (const z of g.areas.sort((a, b) => b.bots - a.bots || a.area.localeCompare(b.area))) {
      const field = (z.field || []).map((p) => `Lv${p.lvl} ${p.jobs} (${p.alive} up, ${p.kills} kills, ${p.state})`).join('\n');
      rows.push(`<tr data-zone="${z.zone}" class="sub ${view.zone === z.zone ? 'sel' : ''}">
        <td>${esc(z.area)}${z.players ? ' <span class="you" title="You are here">you</span>' : ''}</td><td class="num">${z.bots || ''}</td><td class="num">${z.hunting || ''}</td>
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
