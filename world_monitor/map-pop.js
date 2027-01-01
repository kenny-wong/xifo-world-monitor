// The popup a quest guide's map square or a point of the Teleports page opens: that area's map with the spot ringed, over
// the page you are on. It zooms (wheel, pinch, double-click, the buttons, + - 0) and moves (drag, arrows); the ring and
// its name keep their size. A button in it opens the same spot on the World map (app.js hears 'wm-map-spot'). A
// walkthrough's picture opens in it too, with no ring (showPicture). zoomAt and panBy are DOM-free (tested).
import { areaJa, dual } from './lang.js';

const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

const MOST = 6;        // times the whole map
const STEP = 1.5;      // one press of + or -

// A view of the map: s times as big as the whole, its top left at (x, y) in widths of the box (0 or less). The map
// always covers the box.
const clamp = (v, low, high) => Math.min(high, Math.max(low, v));
const held = (s, x, y) => ({ s, x: clamp(x, 1 - s, 0), y: clamp(y, 1 - s, 0) });

// k times closer, the point under (px, py) of the box (0 to 1) staying there
export function zoomAt(view, k, px, py) {
  const s = clamp(view.s * k, 1, MOST);
  const r = s / view.s;
  return held(s, px - (px - view.x) * r, py - (py - view.y) * r);
}

export const panBy = (view, dx, dy) => held(view.s, view.x + dx, view.y + dy);

const WHOLE = { s: 1, x: 0, y: 0 };
let box = null;
let shown = null;      // the spot in the popup
let view = WHOLE;

const $ = (sel) => box.querySelector(sel);

function draw() {
  const frame = $('.mp-frame');
  frame.style.transform = `translate(${view.x * 100}%, ${view.y * 100}%) scale(${view.s})`;
  frame.style.setProperty('--inv', String(1 / view.s));
  $('.mp-map').classList.toggle('zoomed', view.s > 1);
  $('[data-mp="0"]').textContent = `${Math.round(view.s * 100)}%`;
  $('[data-mp="-1"]').disabled = view.s <= 1;
  $('[data-mp="1"]').disabled = view.s >= MOST;
}

const set = (next) => {
  view = next;
  draw();
};

// The buttons and keys zoom about the spot while it is in sight, else about the middle
function step(dir) {
  if (!dir) return set(WHOLE);
  const px = view.x + (shown.x / 512) * view.s;
  const py = view.y + (shown.y / 512) * view.s;
  const inside = px > 0 && px < 1 && py > 0 && py < 1;
  return set(zoomAt(view, dir > 0 ? STEP : 1 / STEP, inside ? px : 0.5, inside ? py : 0.5));
}

function setupMoves() {
  const map = $('.mp-map');
  const at = new Map();   // pointer id -> where it is, in widths of the box
  const where = (e) => {
    const r = map.getBoundingClientRect();
    return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height];
  };
  // the middle of the fingers and, with two, how far apart they are
  const hold = () => {
    const [a, b = a] = [...at.values()];
    return { x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2, far: Math.hypot(a[0] - b[0], a[1] - b[1]) };
  };
  map.addEventListener('wheel', (e) => {
    e.preventDefault();
    set(zoomAt(view, Math.exp(-e.deltaY * 0.0018), ...where(e)));
  }, { passive: false });
  map.addEventListener('dblclick', (e) => set(view.s >= MOST ? WHOLE : zoomAt(view, 2, ...where(e))));
  map.addEventListener('pointerdown', (e) => {
    e.preventDefault();
    map.setPointerCapture(e.pointerId);
    at.set(e.pointerId, where(e));
  });
  map.addEventListener('pointermove', (e) => {
    if (!at.has(e.pointerId)) return;
    const before = hold();
    at.set(e.pointerId, where(e));
    const now = hold();
    const moved = panBy(view, now.x - before.x, now.y - before.y);
    set(before.far && now.far ? zoomAt(moved, now.far / before.far, now.x, now.y) : moved);
  });
  const lift = (e) => at.delete(e.pointerId);
  map.addEventListener('pointerup', lift);
  map.addEventListener('pointercancel', lift);
}

const KEYS = { '+': [1], '=': [1], '-': [-1], 0: [0] };
const ARROWS = { ArrowLeft: [0.1, 0], ArrowRight: [-0.1, 0], ArrowUp: [0, 0.1], ArrowDown: [0, -0.1] };

function make() {
  box = document.createElement('dialog');
  box.id = 'map-pop';
  box.className = 'map-pop';
  box.innerHTML = '<div class="mp-head"><h2 class="mp-title"></h2>'
    + '<div class="seg mp-zoom" role="group" aria-label="Zoom">'
    + '<button type="button" data-mp="-1" title="Zoom out">&minus;</button>'
    + '<button type="button" data-mp="0" title="The whole map">100%</button>'
    + '<button type="button" data-mp="1" title="Zoom in">+</button></div>'
    + '<button type="button" class="btn small mp-world" title="Show this spot on the World map tab">World map</button>'
    + '<button type="button" class="btn small mp-close" title="Close (Esc)" autofocus>Close</button></div>'
    + '<div class="mp-map"><div class="mp-frame"><img alt="" draggable="false"><span class="mp-pin"><b></b></span></div>'
    + '<p class="mp-none" hidden>Could not read the map picture</p></div>';
  box.addEventListener('click', (e) => {
    const zoom = e.target.closest('[data-mp]');
    // the button, or a click beside the box (on the dialog itself)
    if (e.target === box || e.target.closest('.mp-close')) box.close();
    else if (zoom) step(Number(zoom.dataset.mp));
    else if (e.target.closest('.mp-world')) {
      box.close();
      window.dispatchEvent(new CustomEvent('wm-map-spot', { detail: shown }));
    }
  });
  box.addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;   // the browser's own zoom
    if (KEYS[e.key]) step(...KEYS[e.key]);
    else if (ARROWS[e.key]) set(panBy(view, ...ARROWS[e.key]));
    else return;
    e.preventDefault();
  });
  $('img').addEventListener('error', () => {
    const img = $('img');
    if (shown.small && img.getAttribute('src') !== shown.small) {
      img.src = shown.small;
      return;
    }
    $('.mp-none').hidden = false;
    $('.mp-map').classList.add('failed');
  });
  setupMoves();
  document.body.append(box);
}

function setPicture(src, alt, plain) {
  $('.mp-none').hidden = true;
  $('.mp-map').classList.remove('failed');
  $('.mp-pin').hidden = plain;
  $('.mp-world').hidden = plain;
  const img = $('img');
  img.src = src;
  img.alt = alt;
}

// spot: { zone, map, x, y (on the 512 picture), grid, name, area }
export function showMapPop(spot) {
  if (!box) make();
  shown = spot;
  const grid = spot.grid ? ` (${esc(spot.grid)})` : '';
  $('.mp-title').innerHTML = `${esc(spot.name)}${grid} <span class="muted">${spot.area ? dual(spot.area, areaJa(spot.zone)) : ''}</span>`;
  setPicture(`/atlas/game/maps/${spot.zone}-${spot.map}.webp`, `Map of ${spot.area || 'the area'}`, false);
  const pin = $('.mp-pin');
  pin.className = `mp-pin${spot.y < 70 ? ' below' : ''}${spot.x < 100 ? ' left' : spot.x > 412 ? ' right' : ''}`;
  pin.style.left = `${(spot.x / 512) * 100}%`;
  pin.style.top = `${(spot.y / 512) * 100}%`;
  $('.mp-pin b').textContent = `${spot.name}${spot.grid ? ` (${spot.grid})` : ''}`;
  set(WHOLE);
  if (!box.open) box.showModal();
}

// pic: { src, small (shown when src cannot be read), name }
export function showPicture(pic) {
  if (!box) make();
  shown = { ...pic, x: 256, y: 256 };   // the buttons zoom about its middle
  $('.mp-title').textContent = pic.name;
  setPicture(pic.src, pic.name, true);
  set(WHOLE);
  if (!box.open) box.showModal();
}

export const mapPopOpen = () => Boolean(box?.open);
export const closeMapPop = () => { if (box?.open) box.close(); };
