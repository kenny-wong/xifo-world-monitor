// EN / JP: the language game terms come first in. The page's own words and menus stay English; items,
// areas and the expansion logos are shown in both languages, the chosen one first, so a player who reads English but
// plays the Japanese client (or the other way round) can match what the game shows. NM names come from the game's
// English lists only (a client keeps them in its own language), so they stay English.
// The choice is kept per browser (localStorage), and a change is announced as a "wm-lang" window event for the tabs to
// draw again. Area names come from the game client (/api/areas).

import { KEYS } from './site.js';

const KEY = `${KEYS}lang:v1`;
let current = 'en';
try { current = localStorage.getItem(KEY) === 'ja' ? 'ja' : 'en'; } catch { /* storage blocked: English */ }
const asked = typeof location === 'undefined' ? null : new URLSearchParams(location.search).get('lang'); // a link: ?lang=ja
if (asked === 'ja' || asked === 'en') {
  current = asked;
  try { localStorage.setItem(KEY, current); } catch { /* storage blocked */ }
}
let areas = {};
let regions = {};

const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export function lang() { return current; }

export function setLang(value) {
  current = value === 'ja' ? 'ja' : 'en';
  try { localStorage.setItem(KEY, current); } catch { /* storage blocked: this visit only */ }
  document.documentElement.dataset.lang = current;
  window.dispatchEvent(new CustomEvent('wm-lang', { detail: current }));
}

// The area names in both languages (once per page): the tabs draw again when they arrive.
export async function loadAreas() {
  try {
    [areas, regions] = await Promise.all([(await fetch('/api/areas')).json(), (await fetch('/api/regions')).json()]);
  } catch {
    return;
  }
  window.dispatchEvent(new CustomEvent('wm-lang', { detail: current }));
}

export function areaEn(zone) {
  return (areas[String(zone)] || {}).en || `Area ${zone}`;
}

export function areaJa(zone) {
  return (areas[String(zone)] || {}).ja || '';
}

// a region's Japanese name (the client's conquest regions), '' when unknown
export function regionJa(name) {
  return regions[name] || '';
}

// The usual short Japanese forms for map labels, where the full name (a nation's title, "...territory") is too long
// for its place on the map; headings and tooltips keep the full name.
const JA_SHORT = {
  'サンドリア王国': 'サンドリア', 'バストゥーク共和国': 'バストゥーク', 'ウィンダス連邦': 'ウィンダス', 'ジュノ大公国': 'ジュノ',
  'ハルブーン傭兵団領': 'ハルブーン', 'アルザダール文明遺跡群': 'アルザダール', 'マムージャ蕃国': 'マムージャ',
  '西アトルガン地方': '西アトルガン', 'タブナジア侯国': 'タブナジア',
};

// A region's label on a map: one name only, in the chosen language (short: the English short form, if any).
export function regionLabel(name, short = null) {
  if (current === 'ja' && regions[name]) return JA_SHORT[regions[name]] || regions[name];
  return short || name;
}

// Both names, the chosen language first (DOM-free: the order alone): [first, second], second '' when there is no
// other name or it is the same.
export function order(en, ja, which = current) {
  const a = String(en ?? ''), b = String(ja ?? '');
  if (!b || b === a) return [a, ''];
  if (!a) return [b, ''];
  return which === 'ja' ? [b, a] : [a, b];
}

// The same as HTML: the first name, then the second one smaller (class "alt").
export function dual(en, ja) {
  const [first, second] = order(en, ja);
  return second ? `${esc(first)} <span class="alt">${esc(second)}</span>` : esc(first);
}

// The same as plain text, for titles and tooltips.
export function dualText(en, ja) {
  const [first, second] = order(en, ja);
  return second ? `${first} / ${second}` : first;
}

// The language switch in the top bar (two buttons, EN | JP, like the World map's).
// The World map tab's atlas follows it: it reads the same storage key, and app.js tells its frame of each change.
export function setupLangButton(group) {
  if (!group) return;
  const buttons = [...group.querySelectorAll('[data-wm-lang]')];
  const draw = () => {
    for (const b of buttons) b.setAttribute('aria-pressed', String(b.dataset.wmLang === current));
  };
  for (const b of buttons) b.addEventListener('click', () => { if (b.dataset.wmLang !== current) setLang(b.dataset.wmLang); });
  window.addEventListener('wm-lang', draw);
  document.documentElement.dataset.lang = current;
  draw();
}
