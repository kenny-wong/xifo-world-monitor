// (2.16.0) Zooming an area map with the mouse wheel and moving it by dragging. The map box is 512 x 512 "box units"
// whatever its size on screen (the units its SVG marks are drawn in). A view is { z, x, y }: the picture is drawn z
// times bigger, with its top-left corner at (x, y) box units, so map pixel (px, py) lands at (px * z + x, py * z + y).
// The picture is moved and scaled with a CSS transform; the marks are drawn again at their projected places, so the
// dots and names keep their size on screen. The view math is DOM-free (tested); attachZoom() is the page part.

export const MIN_ZOOM = 1;
export const MAX_ZOOM = 8;
// (2.17.3, 2.17.4) a drag moves the map this much of the way the mouse goes: 1, the map stays under the pointer.
// (Up to 2.17.3 the drag added each move on top of the last, so the map ran away faster the longer it was dragged,
// whatever this was: that, not this speed, was what felt too fast.)
export const DRAG_SPEED = 1;
const BOX = 512;

export const homeView = () => ({ z: 1, x: 0, y: 0 });

// keeps the picture covering the whole box (no empty edges) and the zoom within its limits
export function clampView(v) {
  const z = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, v.z));
  const lo = BOX * (1 - z);
  return { z, x: Math.min(0, Math.max(lo, v.x)), y: Math.min(0, Math.max(lo, v.y)) };
}

// zoom by factor, keeping the map point under (bx, by) (box units) where it is
export function zoomAt(v, factor, bx, by) {
  const z = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, v.z * factor));
  const mx = (bx - v.x) / v.z;
  const my = (by - v.y) / v.z;
  return clampView({ z, x: bx - mx * z, y: by - my * z });
}

export const panBy = (v, dx, dy) => clampView({ z: v.z, x: v.x + dx, y: v.y + dy });

// map pixels -> box units, rounded to a tenth
export const project = (v, [px, py]) => [Math.round((px * v.z + v.x) * 10) / 10, Math.round((py * v.z + v.y) * 10) / 10];

// (2.17.1-2.17.6) how much one wheel event zooms: about 23% a mouse notch (100 px), however big the event (a
// mouse that reports 240 a notch was 40% a step; 6%, 9% and 17% were too slow); deltaMode 1 counts lines, 2 pages
export function wheelFactor(deltaY, deltaMode = 0) {
  const px = deltaMode === 1 ? deltaY * 33 : deltaMode === 2 ? deltaY * 100 : deltaY;
  return Math.exp(-Math.max(-100, Math.min(100, px)) * 0.00208);
}

export const zoomText =(v) => `${v.z < 10 ? v.z.toFixed(1) : Math.round(v.z)}x`;

// the picture's CSS transform for a view (transform-origin: 0 0; a translate in % is of the picture's own size)
export const pictureTransform = (v) => `translate(${(v.x / BOX) * 100}%, ${(v.y / BOX) * 100}%) scale(${v.z})`;

// The page part. holder: the element that holds the map box (it stays; the box inside is replaced when the picture
// changes). get() / set(view, moving) read and change the view; set() draws again (moving: a drag is going on, so
// only slide what is drawn; the names are placed again when it ends). Wheel zooms at the pointer, a drag moves a
// zoomed map (the click that ends a drag does not pick an NM), a double click goes back to the whole map.
export function attachZoom(holder, get, set) {
  const boxOf = (e) => e.target.closest?.('.nm-mapbox');
  const unitsOf = (box, e) => {
    const r = box.getBoundingClientRect();
    return [((e.clientX - r.left) / r.width) * BOX, ((e.clientY - r.top) / r.height) * BOX, BOX / r.width];
  };
  holder.addEventListener('wheel', (e) => {
    const box = boxOf(e);
    if (!box || e.target.closest('.nm-zoombar')) return;
    e.preventDefault();
    const [bx, by] = unitsOf(box, e);
    set(zoomAt(get(), wheelFactor(e.deltaY, e.deltaMode), bx, by));
  }, { passive: false });

  let drag = null;
  let swallowClick = false;
  holder.addEventListener('pointerdown', (e) => {
    const box = boxOf(e);
    if (!box || e.button !== 0 || e.target.closest('.nm-zoombar')) return;
    e.preventDefault();   // (2.17.1) a press on the map never starts selecting the NM names (the click still comes)
    if (get().z <= 1) return;
    drag = { id: e.pointerId, box, sx: e.clientX, sy: e.clientY, start: { ...get() }, moved: false }; // (2.17.4) a copy: get() is the live view
  });
  holder.addEventListener('pointermove', (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    if (!(e.buttons & 1)) { end(e); return; }   // (2.17.4) the button was let go where we did not hear it
    const dx = e.clientX - drag.sx;
    const dy = e.clientY - drag.sy;
    if (!drag.moved && Math.hypot(dx, dy) < 4) return;
    if (!drag.moved) {
      drag.moved = true;
      drag.box.setPointerCapture?.(e.pointerId);
      drag.box.classList.add('dragging');
    }
    const [, , per] = unitsOf(drag.box, e);
    set(panBy(drag.start, dx * per * DRAG_SPEED, dy * per * DRAG_SPEED), true);
  });
  function end(e) {
    if (!drag || e.pointerId !== drag.id) return;
    if (drag.moved) {
      swallowClick = true;
      set(get());               // (the names placed again for where the map ended up)
    }
    drag.box.classList.remove('dragging');
    drag = null;
  }
  holder.addEventListener('pointerup', end);
  holder.addEventListener('pointercancel', end);
  holder.addEventListener('click', (e) => {
    if (swallowClick) {
      swallowClick = false;
      e.stopPropagation();
      e.preventDefault();
      return;
    }
    const b = e.target.closest('.nm-zoombar [data-zoom]');
    if (!b) return;
    e.stopPropagation();
    const v = get();
    if (b.dataset.zoom === 'reset') set(homeView());
    else set(zoomAt(v, b.dataset.zoom === 'in' ? 1.25 : 1 / 1.25, BOX / 2, BOX / 2));
  }, true);
  holder.addEventListener('dblclick', (e) => {
    if (!boxOf(e) || e.target.closest('.nm-zoombar')) return;
    e.preventDefault();
    set(homeView());
  });
}
