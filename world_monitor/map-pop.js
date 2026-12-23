// The popup a quest guide's map square opens: that area's map with the spot ringed, over the page you are on. A button
// in it opens the same spot on the World map (app.js hears 'wm-map-spot').
import { areaJa, dual } from './lang.js';

const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

let box = null;
let shown = null;   // the spot in the popup

function make() {
  box = document.createElement('dialog');
  box.id = 'map-pop';
  box.className = 'map-pop';
  box.innerHTML = '<div class="mp-head"><h2 class="mp-title"></h2>'
    + '<button type="button" class="btn small mp-world" title="Show this spot on the World map tab">World map</button>'
    + '<button type="button" class="btn small mp-close" title="Close (Esc)" autofocus>Close</button></div>'
    + '<div class="mp-map"><img alt=""><span class="mp-pin"><b></b></span><p class="mp-none" hidden>Could not read the map picture</p></div>';
  box.addEventListener('click', (e) => {
    // the button, or a click beside the box (on the dialog itself)
    if (e.target === box || e.target.closest('.mp-close')) box.close();
    else if (e.target.closest('.mp-world')) {
      box.close();
      window.dispatchEvent(new CustomEvent('wm-map-spot', { detail: shown }));
    }
  });
  const img = box.querySelector('img');
  img.addEventListener('error', () => {
    box.querySelector('.mp-none').hidden = false;
    box.querySelector('.mp-map').classList.add('failed');
  });
  document.body.append(box);
}

// spot: { zone, map, x, y (on the 512 picture), grid, name, area }
export function showMapPop(spot) {
  if (!box) make();
  shown = spot;
  const grid = spot.grid ? ` (${esc(spot.grid)})` : '';
  box.querySelector('.mp-title').innerHTML = `${esc(spot.name)}${grid} <span class="muted">${spot.area ? dual(spot.area, areaJa(spot.zone)) : ''}</span>`;
  box.querySelector('.mp-none').hidden = true;
  box.querySelector('.mp-map').classList.remove('failed');
  const img = box.querySelector('img');
  img.src = `/atlas/game/maps/${spot.zone}-${spot.map}.webp`;
  img.alt = `Map of ${spot.area || 'the area'}`;
  const pin = box.querySelector('.mp-pin');
  pin.className = `mp-pin${spot.y < 70 ? ' below' : ''}${spot.x < 100 ? ' left' : spot.x > 412 ? ' right' : ''}`;
  pin.style.left = `${(spot.x / 512) * 100}%`;
  pin.style.top = `${(spot.y / 512) * 100}%`;
  pin.querySelector('b').textContent = `${spot.name}${spot.grid ? ` (${spot.grid})` : ''}`;
  if (!box.open) box.showModal();
}

export const mapPopOpen = () => Boolean(box?.open);
export const closeMapPop = () => { if (box?.open) box.close(); };
