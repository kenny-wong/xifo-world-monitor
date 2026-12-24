// (monitor 2.99.1) The outline and shadow of the big NMs' cut-out pictures, drawn into the picture once. As a CSS
// drop-shadow the graphics card worked them out again for every picture in every frame, which made dragging slow.
const PLAIN = [[0, 0, 0.8, "#1b140b"], [0, 0, 0.8, "#1b140b"], [0, 0, 1.5, "rgba(255, 236, 190, .95)"], [0, 2, 2, "rgba(0, 0, 0, .5)"]];
const TOP = [[0, 0, 0.8, "#1b140b"], [0, 0, 0.8, "#1b140b"], [0, 0, 3, "#ffd76a"], [0, 0, 6, "rgba(255, 215, 106, .75)"], [0, 2, 2, "rgba(0, 0, 0, .5)"]];
const PAD = 14, PAD_TOP = 24; // the room around the picture for its shadow (screen px)

// how a card's picture is drawn: its size on screen (the factors of --sz in style.css), room and shadows
export function edgeLook({ top = false, lesser = false, voidwalker = false }, size) {
  const px = Math.round(size * (top ? 1.3 : lesser ? 0.62 : voidwalker ? 0.8 : 1) * 100) / 100;
  const pad = top ? PAD_TOP : PAD;
  return { px, pad, shadows: top ? TOP : PLAIN, ratio: (px + 2 * pad) / px };
}
// where a w x h picture lands in a box px wide and high: whole, in the middle, standing on the bottom edge
export function fitBottom(w, h, px) {
  const k = Math.min(px / w, px / h);
  return { x: (px - w * k) / 2, y: px - h * k, w: w * k, h: h * k };
}
export const shadowFilter = (shadows, scale) => shadows.map(([x, y, r, c]) => `drop-shadow(${x * scale}px ${y * scale}px ${r * scale}px ${c})`).join(" ");

const made = new Map(); // "src|px|top|scale" -> promise of a data: URL (the CSP has no blob:)
async function draw(src, look, scale) {
  const img = new Image();
  img.src = src;
  await img.decode();
  const c = document.createElement("canvas");
  c.width = c.height = Math.ceil((look.px + 2 * look.pad) * scale);
  const g = c.getContext("2d", { willReadFrequently: true });
  if (g.filter === undefined) return null; // no canvas filters here: the style sheet's shadow stays
  const r = fitBottom(img.naturalWidth, img.naturalHeight, look.px);
  g.imageSmoothingQuality = "high";
  g.filter = shadowFilter(look.shadows, scale);
  g.drawImage(img, (r.x + look.pad) * scale, (r.y + look.pad) * scale, r.w * scale, r.h * scale);
  const url = c.toDataURL();
  const ready = new Image(); // decoded before it is shown, so the picture never blinks
  ready.src = url;
  await ready.decode();
  return url;
}

// cards: () => [{ el, src, ...edgeLook's flags }], the cut-out pictures shown now; size: () => the slider's size.
// Returns refresh(): gives every card its drawn picture, or the plain one back when it was killed (greyed by CSS).
export function edgePictures({ cards, size }) {
  let run = 0, timer = 0, lastSize = null, lastScale = null;
  async function pass() {
    const me = ++run;
    const px = size(), scale = Math.max(2, window.devicePixelRatio || 1); // twice the size: sharp when pointed at
    if (px !== lastSize || scale !== lastScale) made.clear();
    lastSize = px;
    lastScale = scale;
    for (const card of cards()) {
      const img = card.el.querySelector(":scope > .kp-pic");
      if (!img) continue;
      const look = edgeLook(card, px);
      const key = card.killed ? "" : `${card.src}|${look.px}|${card.top ? 1 : 0}|${scale}`;
      if ((img.dataset.edge || "") === key) continue;
      let url = null;
      if (key) {
        if (!made.has(key)) made.set(key, draw(card.src, look, scale).catch(() => null));
        url = await made.get(key);
        if (me !== run) return;
      }
      img.src = url || card.src;
      img.dataset.edge = key;
      card.el.classList.toggle("edged", !!url);
      card.el.style.setProperty("--edge", String(look.ratio));
    }
  }
  return (wait = 0) => {
    clearTimeout(timer);
    timer = setTimeout(pass, wait);
  };
}
