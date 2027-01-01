// Fame on the Character page of My stats: a row for each place that keeps its own, with its rank out of 9 as a bar and,
// where the points are known, how far the next rank is. A row not known yet says who in the game tells it; a click on
// that person shows where they stand. character.js draws it with the rest of the page.
import { dual } from './lang.js';
import { showMapPop } from './map-pop.js';
import { esc, fmt, when } from './me-format.js';

const $ = (sel) => document.querySelector(sel);
export const TOP = 9;

// ------------------------------------------------------------------ the parts (DOM-free)
// how much of each of the nine steps of the bar is filled, 0 to 1: a rank is a whole step, the points begin the next
export function steps(r) {
  const into = r.rank && r.next ? (r.points - r.start) / (r.next - r.start) : 0;
  return Array.from({ length: TOP }, (_, i) => (i < (r.rank || 0) ? 1 : i === r.rank ? Math.min(1, Math.max(0, into)) : 0));
}

// the line under the bar
export function fameNote(r) {
  if (!r.rank) return '';
  if (r.points == null) return r.rank >= TOP ? 'the highest rank' : '';
  return r.next ? `${fmt(r.points)} points, ${fmt(r.next - r.points)} more to rank ${r.rank + 1}` : `${fmt(r.points)} points, the highest rank`;
}

// ------------------------------------------------------------------ drawing
function teller(r) {
  const w = r.who;
  if (!w) return '';
  const grid = w.grid ? ` (${esc(w.grid)})` : '';
  const spot = w.map != null ? { zone: w.zone, map: w.map, x: w.x, y: w.y, grid: w.grid, name: w.name, area: w.area } : null;
  const name = spot
    ? `<button type="button" class="fm-who" data-spot="${esc(JSON.stringify(spot))}" title="Click to see where on the map">${esc(w.name)}</button>`
    : `<b>${esc(w.name)}</b>`;
  return r.rank ? `<span>${name} told you${r.at ? ` on ${when(r.at, false)}` : ''}</span>`
    : `<span>Not known yet: talk to ${name} in ${esc(w.area)}${grid}</span>`;
}

function row(r) {
  const bar = steps(r).map((f) => `<i><b style="width:${Math.round(f * 100)}%"></b></i>`).join('');
  const notes = [fameNote(r) && `<span>${fameNote(r)}</span>`, teller(r)].filter(Boolean).join('');
  return `<li class="fm-row${r.rank ? '' : ' none'}"><div class="fm-top"><span class="fm-name">${dual(r.en, r.ja)}</span>`
    + `<span class="fm-rank">${r.rank ? `Rank <b>${r.rank}</b>` : '?'}</span></div>`
    + `<div class="fm-bar" role="img" aria-label="${r.rank ? `Rank ${r.rank} of ${TOP}` : 'Not known yet'}">${bar}</div>`
    + `<div class="fm-note">${notes}${r.also ? `<span class="fm-also">${esc(r.also)}</span>` : ''}</div></li>`;
}

// rows: the character's "fame"; none (an older program) hides the panel
export function drawFame(rows) {
  const box = $('#ch-fame');
  if (!box) return;
  box.closest('.panel').hidden = !rows?.length;
  box.innerHTML = (rows || []).map(row).join('');
}

export function setupFame() {
  $('#ch-fame')?.addEventListener('click', (e) => {
    const b = e.target.closest('[data-spot]');
    if (b) showMapPop(JSON.parse(b.dataset.spot));
  });
}
