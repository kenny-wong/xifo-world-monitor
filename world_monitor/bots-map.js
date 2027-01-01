// Watch view: the world map with what happens where. A bubble a region (how many bots, in red how many fight), a ring round the
// one the camera is in, gold and red marks where a bot levels up or falls, and a dot that crosses the map when a bot goes to
// another region. A click on a region sends the camera to its liveliest place.
import { WORLD_POS, isEast, regionOf } from './areas.js';
import { NATION_OF_REGION } from './regions.js';
import { dualText, regionJa, regionLabel } from './lang.js';
import { $, esc } from './me-format.js';
import { W } from './bots-watch.js';

const EAST = 'Aht Urhgan'; // (off this map: one bubble at its east edge)
const POS = { ...WORLD_POS, [EAST]: [484, 250] };
const placeOf = (zone) => { const r = regionOf(zone); return isEast(r) ? EAST : r; };
const SVG = 'http://www.w3.org/2000/svg';
const CLS = { "San d'Oria": 'sandy', Bastok: 'bastok', Windurst: 'windy' };
const landCls = (r) => CLS[NATION_OF_REGION[r]] || (r === 'Jeuno' ? 'jeuno' : 'other');
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const add = (name, attrs) => {
  const e = document.createElementNS(SVG, name);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  $('#bw-wm-fx').append(e);
  return e;
};

let picture = null;
export function drawWorld(zone) {
  const w = W.world;
  const url = w?.world_file != null ? `/api/map?file=${w.world_file}&v=${encodeURIComponent(w.map_v)}` : '';
  if (picture !== url) {
    picture = url;
    $('#bw-wm-img').hidden = !url;
    if (url) $('#bw-wm-img').src = url;
  }
  const n = {}, f = {};
  for (const p of W.all.values()) {
    if (p.zone == null) continue;
    const r = placeOf(p.zone);
    n[r] = (n[r] || 0) + 1;
    f[r] = (f[r] || 0) + (p.fight ? 1 : 0);
  }
  const here = zone == null ? null : placeOf(zone);
  const rows = Object.entries(n).filter(([r]) => POS[r]).sort((a, b) => b[1] - a[1]).map(([r, c]) => ({ r, c, x: POS[r][0], y: POS[r][1], rad: 8 + Math.sqrt(c) * 1.7 }));
  const html = rows.map(({ r, c, x, y, rad }) => `<g class="bw-rg" data-region="${esc(r)}"><title>${esc(dualText(r, regionJa(r)))}: ${c} out, ${f[r]} fighting. Click to watch</title>`
    + (r === here ? `<circle class="bw-at" cx="${x}" cy="${y}" r="${rad + 6}"/><circle class="bw-at2" cx="${x}" cy="${y}" r="${rad + 6}"/>` : '')
    + `<circle class="b ${landCls(r)}" cx="${x}" cy="${y}" r="${rad.toFixed(1)}"/><text x="${x}" y="${y + 4}">${c}</text>`
    + (f[r] ? `<circle class="f" cx="${(x + rad * 0.8).toFixed(1)}" cy="${(y - rad * 0.8).toFixed(1)}" r="7.5"/><text class="fg" x="${(x + rad * 0.8).toFixed(1)}" y="${(y - rad * 0.8 + 3.3).toFixed(1)}">${f[r]}</text>` : '') + '</g>').join('')
    + rows.map(({ r, x, y, rad }) => `<text class="nm" x="${clamp(x, 30, 474)}" y="${(r === "San d'Oria" ? y - rad - 5 : y + rad + 11).toFixed(1)}">${esc(regionLabel(r))}</text>`).join('');
  const el = $('#bw-wm-base');
  if (el.drawn !== html) { el.innerHTML = html; el.drawn = html; }
}

const lastPop = {};
export function popOnWorld(e) {
  const r = placeOf(e.zone), p = POS[r];
  if (!p) return;
  const cls = e.type === 'up' ? 'up' : 'ko';
  const c = add('circle', { class: `bw-rip ${cls}`, cx: p[0], cy: p[1], r: 15 });
  setTimeout(() => c.remove(), 2400);
  const t = performance.now();
  if (t - (lastPop[r] ?? -9999) < 4000) return; // (one line at a time over a region)
  lastPop[r] = t;
  const text = `${e.n} ${e.type === 'up' ? `is level ${e.lvl}` : 'is down'}`, w = text.length * 5.7 + 14, x = clamp(p[0], w / 2 + 4, 508 - w / 2);
  const g = add('g', { class: `bw-wpop ${cls}` });
  g.innerHTML = `<rect x="${x - w / 2}" y="${p[1] - 41}" width="${w}" height="18" rx="5"/><text x="${x}" y="${p[1] - 28}">${esc(text)}</text>`;
  setTimeout(() => g.remove(), 5000);
}

const flights = [];
export function travel(from, to) {
  const a = placeOf(from), b = placeOf(to);
  if (a === b || !POS[a] || !POS[b] || flights.length > 14) return;
  flights.push({ p: POS[a], q: POS[b], t: 0, line: add('path', { class: 'bw-way' }), el: add('circle', { class: 'bw-fly', r: 4.5 }) });
}
export function fly(dt) {
  for (const f of flights.slice()) {
    f.t += dt / 3.5;
    const k = Math.min(1, f.t), mx = (f.p[0] + f.q[0]) / 2, my = (f.p[1] + f.q[1]) / 2 - 40;
    const b = (a, m, c) => (1 - k) ** 2 * a + 2 * (1 - k) * k * m + k * k * c;
    f.el.setAttribute('cx', b(f.p[0], mx, f.q[0]));
    f.el.setAttribute('cy', b(f.p[1], my, f.q[1]));
    f.line.setAttribute('d', `M${f.p}Q${mx} ${my} ${f.q}`);
    if (f.t > 1.3) {
      f.el.remove();
      f.line.remove();
      flights.splice(flights.indexOf(f), 1);
    }
  }
}

export function setupMap(onRegion) {
  $('#bw-wm').addEventListener('click', (e) => {
    const g = e.target.closest('.bw-rg');
    if (g) onRegion(g.dataset.region, placeOf);
  });
}
