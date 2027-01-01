// Your favourite bots (the star), kept by this browser: the Bots tab and Your team on the NMs tab share them. A change is
// announced as a "wm-favs" window event.
import { KEYS } from './site.js';

const KEY = `${KEYS}bot-favs:v1`;
export const MOST = 30;
let favs = [];
try {
  const kept = JSON.parse(localStorage.getItem(KEY));
  if (Array.isArray(kept)) favs = kept.map(String).filter((i) => /^\d+$/.test(i)).slice(0, MOST);
} catch { /* storage blocked, or not ours: none yet */ }

export const favList = () => favs;
export const isFav = (id) => favs.includes(String(id));
function keep(next) {
  favs = next.slice(0, MOST);
  try { localStorage.setItem(KEY, JSON.stringify(favs)); } catch { /* storage blocked: until the page closes */ }
  window.dispatchEvent(new Event('wm-favs'));
}
export const toggleFav = (id) => keep(isFav(id) ? favs.filter((i) => i !== String(id)) : [String(id), ...favs]);
export const addFavs = (ids) => keep([...new Set([...ids.map(String), ...favs])]);

// The star of one bot; a click anywhere on the page on one of these is taken here.
export const star = (id, cls = '') => `<button type="button" class="bw-star ${cls}${isFav(id) ? ' on' : ''}" data-star="${id}" aria-pressed="${isFav(id)}" title="${isFav(id) ? 'Remove from your favourites' : 'Add to your favourites'}" aria-label="Favourite">${isFav(id) ? '★' : '☆'}</button>`;
if (typeof document !== 'undefined') {
  document.addEventListener('click', (e) => {
    const b = e.target.closest?.('[data-star]');
    if (!b) return;
    e.preventDefault();
    e.stopPropagation();
    toggleFav(b.dataset.star);
  }, true);
}
