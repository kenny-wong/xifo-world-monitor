// The My stats tab's small formats, for me.js and what each program has of its own there (me-own.js).
import { regionOf } from './areas.js';
import { areaJa, dual, regionJa } from './lang.js';

export const $ = (sel) => document.querySelector(sel);
export const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const fmt = (n) => Number(n || 0).toLocaleString();

export function hours(s) {
  const h = Number(s || 0) / 3600;
  if (h < 1) return `${Math.round(Number(s || 0) / 60)} min`;
  return `${h < 10 ? h.toFixed(1) : Math.round(h).toLocaleString()} h`;
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
export function when(t, withTime = true) {
  if (!t) return '';
  const d = new Date(t * 1000);
  const day = `${d.getDate()} ${MONTHS[d.getMonth()]}`;
  const year = d.getFullYear() !== new Date().getFullYear() ? ` ${d.getFullYear()}` : '';
  if (!withTime) return day + year;
  return `${day}${year} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

export function share(part, whole) {
  return whole > 0 ? `${Math.round((100 * part) / whole)}%` : '';
}

export const area = (zone, en) => dual(en, areaJa(zone));
export const region = (zone) => { const r = regionOf(zone); return dual(r, regionJa(r)); };

// a number with its label and a note under it
export function tile(label, value, note = '', title = '') {
  return `<div class="tile"${title ? ` title="${esc(title)}"` : ''}><span class="t-label">${esc(label)}</span>`
    + `<span class="t-value">${value}</span><span class="t-note">${note}</span></div>`;
}
