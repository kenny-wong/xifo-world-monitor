// (2.10.0) EN / JA: the language game terms come first in. The page's own words and menus stay English; items,
// areas and the expansion logos are shown in both languages, the chosen one first, so a player who reads English but
// plays the Japanese client (or the other way round) can match what the game shows. NM names come from the game's
// English lists only (a client keeps them in its own language), so they stay English.
// The choice is kept per browser (localStorage), and a change is announced as a "wm-lang" window event for the tabs to
// draw again. Area names come from the game client (/api/areas).

const KEY = 'xifo:wm:lang:v1';
let current = 'en';
try { current = localStorage.getItem(KEY) === 'ja' ? 'ja' : 'en'; } catch { /* storage blocked: English */ }
const asked = typeof location === 'undefined' ? null : new URLSearchParams(location.search).get('lang'); // a link: ?lang=ja
if (asked === 'ja' || asked === 'en') {
  current = asked;
  try { localStorage.setItem(KEY, current); } catch { /* storage blocked */ }
}
let areas = {};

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
    areas = await (await fetch('/api/areas')).json();
  } catch {
    return;
  }
  window.dispatchEvent(new CustomEvent('wm-lang', { detail: current }));
}

export function areaJa(zone) {
  return (areas[String(zone)] || {}).ja || '';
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

// The Lang button in the top bar: "EN" or "JA", pressing it switches.
export function setupLangButton(button) {
  if (!button) return;
  const draw = () => {
    button.textContent = current === 'ja' ? 'JA' : 'EN';
    button.title = current === 'ja'
      ? 'Game names: Japanese first (items, areas, expansion logos). Click for English first.'
      : 'Game names: English first (items, areas, expansion logos). Click for Japanese first.';
    button.setAttribute('aria-pressed', String(current === 'ja'));
  };
  button.addEventListener('click', () => setLang(current === 'ja' ? 'en' : 'ja'));
  window.addEventListener('wm-lang', draw);
  document.documentElement.dataset.lang = current;
  draw();
}
