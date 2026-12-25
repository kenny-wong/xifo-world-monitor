// A pan-and-zoom viewer for the tiled map, with an SVG layer and a marker layer in map coordinates.
import { clampView, fitView, levelFor, visibleTiles, zoomWithin, centreOn, screenToWorld, zoomBand } from "./view.js";

const SVGNS = "http://www.w3.org/2000/svg";
const BACKDROP_LEVEL = 2;

export class MapViewer {
  constructor(el, info, { onView } = {}) {
    this.el = el;
    this.info = info;
    this.world = { w: info.width, h: info.height };
    this.onView = onView || (() => {});
    this.onHome = () => this.fit();
    this.tiles = new Map();
    this.anim = null;
    this.pointers = new Map();

    this.layer = document.createElement("div");
    this.layer.className = "world";
    this.layer.style.width = `${info.width}px`;
    this.layer.style.height = `${info.height}px`;
    this.backdrop = document.createElement("div");
    this.backdrop.className = "tiles backdrop";
    this.tileLayer = document.createElement("div");
    this.tileLayer.className = "tiles";
    this.svg = document.createElementNS(SVGNS, "svg");
    this.svg.setAttribute("class", "shapes");
    this.svg.setAttribute("viewBox", `0 0 ${info.width} ${info.height}`);
    this.svg.setAttribute("width", info.width);
    this.svg.setAttribute("height", info.height);
    this.markers = document.createElement("div");
    this.markers.className = "markers";
    this.labels = document.createElement("div");
    this.labels.className = "labels";
    this.layer.append(this.backdrop, this.tileLayer, this.svg, this.markers, this.labels);
    el.append(this.layer);

    this.measure();
    this.view = fitView(this.world, this.screen);
    for (const t of visibleTiles({ s: 1, x: 0, y: 0 }, { w: info.width, h: info.height }, info, BACKDROP_LEVEL, 0)) {
      this.backdrop.append(this.tileImg(t));
    }
    this.bind();
    this.render();
    new ResizeObserver(() => {
      const c = screenToWorld(this.view, this.screen.w / 2, this.screen.h / 2);
      this.measure();
      this.setView(centreOn(c.x, c.y, this.view.s, this.screen));
    }).observe(el);
  }

  measure() {
    const r = this.el.getBoundingClientRect();
    this.rect = r;
    this.screen = { w: r.width || 1, h: r.height || 1 };
  }

  tileImg(t) {
    const img = new Image();
    img.decoding = "async";
    img.alt = "";
    img.draggable = false;
    img.src = `tiles/${t.level}/${t.col}_${t.row}.${this.info.format}`;
    // one level-pixel of overlap hides seams between tiles
    Object.assign(img.style, {
      left: `${t.x}px`, top: `${t.y}px`,
      width: `${t.w + t.f}px`, height: `${t.h + t.f}px`,
    });
    return img;
  }

  setView(v, { silent = false } = {}) {
    this.view = clampView(v, this.world, this.screen);
    this.schedule();
    if (!silent) this.onView(this.view);
  }

  schedule() {
    if (this.raf) return;
    this.raf = requestAnimationFrame(() => {
      this.raf = 0;
      this.render();
    });
  }

  render() {
    const { x, y, s } = this.view;
    // The browser keeps the map as one drawn layer (translate3d) and slides it. Always, not only while dragging: making
    // and dropping the layer blanked the map and the panels for some frames. No will-change: it draws the layer at full
    // size however far you are zoomed out, more than the graphics memory a page gets in a big window. In whole screen
    // pixels: on a part of one the layer is drawn again to keep its texts sharp.
    const dpr = window.devicePixelRatio || 1, whole = (v) => Math.round(v * dpr) / dpr;
    this.layer.style.transform = `translate3d(${whole(x)}px, ${whole(y)}px, 0) scale(${s})`;
    // only when the zoom changed: every mark's size hangs on --inv, so writing it made each drag step restyle them all
    if (s !== this.drawnScale) {
      this.drawnScale = s;
      this.panning(false);
      this.layer.style.setProperty("--inv", String(1 / s));
      this.el.dataset.zoom = zoomBand(s);
    }
    this.updateTiles();
  }

  // While the map is dragged or glides on, a clear cover lies over the marks (style.css, .panning).
  panning(on) {
    this.el.classList.toggle("panning", on);
  }

  updateTiles() {
    const level = levelFor(this.view.s, window.devicePixelRatio || 1, this.info.maxLevel);
    if (level <= BACKDROP_LEVEL) {
      for (const img of this.tiles.values()) img.remove();
      this.tiles.clear();
      return;
    }
    const want = visibleTiles(this.view, this.screen, this.info, level, 1);
    const keep = new Set(want.map((t) => t.key));
    for (const [k, img] of this.tiles) {
      if (!keep.has(k)) {
        img.remove();
        this.tiles.delete(k);
      }
    }
    for (const t of want) {
      if (this.tiles.has(t.key)) continue;
      const img = this.tileImg(t);
      this.tiles.set(t.key, img);
      this.tileLayer.append(img);
    }
  }

  // Animate to a view.
  flyTo(target, ms = 450) {
    const from = { ...this.view };
    const to = clampView(target, this.world, this.screen);
    const t0 = performance.now();
    cancelAnimationFrame(this.anim);
    this.panning(false);
    const ease = (t) => 1 - Math.pow(1 - t, 3);
    const step = (now) => {
      const t = Math.min(1, (now - t0) / ms);
      const e = ease(t);
      // interpolate the scale geometrically so zooming feels even
      const s = from.s * Math.pow(to.s / from.s, e);
      const cxF = (this.screen.w / 2 - from.x) / from.s, cyF = (this.screen.h / 2 - from.y) / from.s;
      const cxT = (this.screen.w / 2 - to.x) / to.s, cyT = (this.screen.h / 2 - to.y) / to.s;
      const cx = cxF + (cxT - cxF) * e, cy = cyF + (cyT - cyF) * e;
      this.setView(centreOn(cx, cy, s, this.screen), { silent: t < 1 });
      if (t < 1) this.anim = requestAnimationFrame(step);
    };
    this.anim = requestAnimationFrame(step);
  }

  zoomBy(k, px = this.screen.w / 2, py = this.screen.h / 2, animate = true) {
    const target = zoomWithin(this.view, k, px, py, this.world, this.screen);
    if (animate) this.flyTo(target, 250);
    else this.setView(target);
  }

  fit() {
    this.flyTo(fitView(this.world, this.screen));
  }

  local(e) {
    return { x: e.clientX - this.rect.left, y: e.clientY - this.rect.top };
  }

  bind() {
    const el = this.el;
    el.addEventListener("wheel", (e) => {
      e.preventDefault();
      cancelAnimationFrame(this.anim);
      this.measure();
      const p = this.local(e);
      const unit = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? 400 : 1;
      const k = Math.exp(-e.deltaY * unit * (e.ctrlKey ? 0.01 : 0.0018));
      this.zoomBy(k, p.x, p.y, false);
    }, { passive: false });

    el.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 && e.pointerType === "mouse") return;
      cancelAnimationFrame(this.anim);
      this.measure();
      this.pointers.set(e.pointerId, this.local(e));
      this.moved = 0;
      this.coverPress = el.classList.contains("panning"); // (pressed during a glide: the click below)
      this.panning(false);
      this.velocity = { x: 0, y: 0, t: performance.now() };
      el.classList.add("dragging");
    });
    el.addEventListener("pointermove", (e) => {
      if (!this.pointers.has(e.pointerId)) return;
      const p = this.local(e);
      const prev = this.pointers.get(e.pointerId);
      if (this.pointers.size === 1) {
        const dx = p.x - prev.x, dy = p.y - prev.y;
        this.moved += Math.abs(dx) + Math.abs(dy);
        // capture only once it is a drag, so a plain click still reaches the area under it
        if (this.moved > 3 && !el.hasPointerCapture?.(e.pointerId)) el.setPointerCapture?.(e.pointerId);
        if (this.moved > 3) this.panning(true);
        const now = performance.now();
        const dt = Math.max(1, now - this.velocity.t);
        this.velocity = { x: dx / dt, y: dy / dt, t: now };
        this.setView({ ...this.view, x: this.view.x + dx, y: this.view.y + dy });
      } else if (this.pointers.size === 2) {
        if (!el.hasPointerCapture?.(e.pointerId)) el.setPointerCapture?.(e.pointerId);
        const [a, b] = [...this.pointers.entries()].map(([id, q]) => (id === e.pointerId ? p : q));
        const [a0, b0] = [...this.pointers.values()];
        const d0 = Math.hypot(a0.x - b0.x, a0.y - b0.y), d1 = Math.hypot(a.x - b.x, a.y - b.y);
        const m0 = { x: (a0.x + b0.x) / 2, y: (a0.y + b0.y) / 2 }, m1 = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
        let v = zoomWithin(this.view, d0 > 0 ? d1 / d0 : 1, m0.x, m0.y, this.world, this.screen);
        v = { ...v, x: v.x + m1.x - m0.x, y: v.y + m1.y - m0.y };
        this.moved += 10;
        this.setView(v);
      }
      this.pointers.set(e.pointerId, p);
    });
    const end = (e) => {
      if (!this.pointers.has(e.pointerId)) return;
      this.pointers.delete(e.pointerId);
      if (this.pointers.size === 0) {
        el.classList.remove("dragging");
        // a short glide after a flick
        const v = this.velocity;
        if (v && performance.now() - v.t < 60 && Math.hypot(v.x, v.y) > 0.3) this.glide(v.x * 16, v.y * 16);
        else this.panning(false);
      }
    };
    el.addEventListener("pointerup", end);
    el.addEventListener("pointercancel", end);
    // a press during a glide lands on the cover over the marks (style.css), so its click goes to the mark under it
    el.addEventListener("click", (e) => {
      if (!this.coverPress || e.target !== el) return;
      this.coverPress = false;
      const at = this.wasDrag() ? null : document.elementFromPoint(e.clientX, e.clientY);
      if (!at || at === el || !el.contains(at)) return;
      e.stopImmediatePropagation();
      at.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, clientX: e.clientX, clientY: e.clientY }));
    }, true);
    el.addEventListener("dblclick", (e) => {
      const p = this.local(e);
      this.zoomBy(e.shiftKey ? 0.5 : 2, p.x, p.y);
    });
    document.addEventListener("keydown", (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.isContentEditable) return;
      const step = 120;
      const keys = {
        ArrowLeft: () => this.panBy(step, 0), ArrowRight: () => this.panBy(-step, 0),
        ArrowUp: () => this.panBy(0, step), ArrowDown: () => this.panBy(0, -step),
        "+": () => this.zoomBy(1.6), "=": () => this.zoomBy(1.6), "-": () => this.zoomBy(1 / 1.6),
        "0": () => this.onHome(),
      };
      if (keys[e.key]) {
        e.preventDefault();
        keys[e.key]();
      }
    });
  }

  panBy(dx, dy) {
    this.flyTo({ ...this.view, x: this.view.x + dx, y: this.view.y + dy }, 200);
  }

  glide(vx, vy) {
    let last = performance.now();
    const step = (now) => {
      const dt = Math.min(40, now - last) / 16;
      last = now;
      vx *= Math.pow(0.9, dt);
      vy *= Math.pow(0.9, dt);
      this.setView({ ...this.view, x: this.view.x + vx * dt, y: this.view.y + vy * dt });
      if (Math.hypot(vx, vy) > 0.4) this.anim = requestAnimationFrame(step);
      else this.panning(false);
    };
    this.anim = requestAnimationFrame(step);
  }

  // True when the last press moved the map (so it was a drag, not a click).
  wasDrag() {
    return this.moved > 6;
  }
}
