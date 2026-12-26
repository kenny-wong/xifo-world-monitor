// The World map's travel history, when the World monitor serves the atlas: your travel lines (this session, today,
// 7 days or everything kept), where you were knocked out, the heatmap of where you go and stay (by time or visits; a
// switch: while it is on the map shows nothing else, a red glow on the darkened map at every spot you went), and the replay of a session
// or of everything kept, the breaks between sessions cut short (your dot moving with the NM pops, kills and knockouts of
// that time). Data from the
// monitor's /api/atlas/sessions, /trail and /heat; the maths is in live.js.
import { WORDS } from "./i18n.js";
import {
  API, beatGroups, dropZoningPoints, eventLine, levelText, nmJourneys, flatPoints, heatDot, heatOnMap, heatOnWorld, heatPalette, HEAT_RAMP, hoursText, polyPath, rangeOf,
  playAxis, replayAt, shortTime, toTime, trailOnMap, trailOnWorld, worldSpot,
  dayStarts, replayDays, skipStep, splitLastDay, stepSpeed, stillSpans, RP_SPEEDS,
} from "./live.js";

const SVGNS = "http://www.w3.org/2000/svg";
const $ = (id) => document.getElementById(id);
// a page opened from another PC only looks: the program takes no changes from there
const viewOnly = !["127.0.0.1", "localhost"].includes(location.hostname);
const getJson = (url) => fetch(url, { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).catch(() => null);

export function setupHistory(ctx, live, opts, save) {
  const { viewer, mapEl, byId, tr, esc, nameOf } = ctx;
  const L = () => WORDS; // (monitor 2.43.0) times and dates are the page's words: English whatever the language choice
  const hist = { sessions: [], kept: null, trail: null, heat: null, name: null, loadedAt: 0, heatAt: 0, areas: new Map(),
    journeys: [], groups: [], pick: null, beatAll: false, nmRows: new Map() };
  const api = {};
  const forgetArmed = { key: "", at: 0 }; // (2.68.0) the session whose Forget was clicked once

  // ---- layers on the world map: the heatmap under the lines between areas, the trail above the areas ----
  const heatG = document.createElementNS(SVGNS, "g");
  heatG.setAttribute("class", "live-heat");
  viewer.svg.insertBefore(heatG, viewer.svg.querySelector(":scope > g.links"));
  const trailG = document.createElementNS(SVGNS, "g");
  trailG.setAttribute("class", "live-trail");
  viewer.svg.append(trailG);
  const marks = document.createElement("div"); // knockouts, the replay's flashes
  marks.className = "live-layer live-hist";
  viewer.markers.append(marks);
  const heatMarks = document.createElement("div"); // the heat of areas shown as a marker (dungeons and the like)
  heatMarks.className = "live-heat-marks";
  viewer.markers.append(heatMarks);
  heatMarks.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-zone]");
    if (b) ctx.select(Number(b.dataset.zone));
  });
  marks.addEventListener("click", (ev) => {
    const one = ev.target.closest("[data-beat-row-key]");
    const b = ev.target.closest("[data-beat-key], [data-beat-zone]");
    const gs = one ? hist.groups.filter((g) => g.key === one.dataset.beatRowKey) : b ? groupsAt(b) : [];
    if (gs.length) pickJourney(gs.reduce((a, g) => (g.last.t > a.last.t ? g : a)).last.t);
  });
  const place = (root) => {
    for (const el of root.querySelectorAll("[data-left]")) {
      el.style.left = `${el.dataset.left}px`;
      el.style.top = `${el.dataset.top}px`;
    }
  };
  const clock = (t, withDay = true) => {
    const d = new Date(t * 1000);
    const hm = d.toLocaleTimeString(L(), { hour: "2-digit", minute: "2-digit" });
    return withDay && d.toDateString() !== new Date().toDateString() ? `${d.toLocaleDateString(L(), { month: "short", day: "numeric" })} ${hm}` : hm;
  };
  const dayText = (t) => new Date(t * 1000).toLocaleDateString(L(), { month: "short", day: "numeric" });

  // ---- the heatmap: each area's spots drawn as soft discs on a canvas, the grey turned into the glow, kept as a
  // picture in the world map's own pixels (drawn again only when the heatmap or its mode changes) ----
  const PALETTE = heatPalette();
  const discs = new Map();
  function disc(rad) {
    const key = Math.max(1, Math.round(rad * 2) / 2);
    let c = discs.get(key);
    if (c) return c;
    c = document.createElement("canvas");
    const d = Math.ceil(key * 2) + 2;
    c.width = c.height = d;
    const g = c.getContext("2d");
    const grad = g.createRadialGradient(d / 2, d / 2, 0, d / 2, d / 2, key);
    grad.addColorStop(0, "rgba(0,0,0,1)");
    grad.addColorStop(0.35, "rgba(0,0,0,.75)");
    grad.addColorStop(1, "rgba(0,0,0,0)");
    g.fillStyle = grad;
    g.fillRect(0, 0, d, d);
    discs.set(key, c);
    return c;
  }
  // A heat picture (data: URL) w x h canvas pixels of points [x, y, strength] given in units that scale times turns
  // into pixels from (ox, oy); rad is a point's radius in those units.
  function paintHeat(w, h, pts, rad, scale, ox, oy) {
    const c = document.createElement("canvas");
    c.width = Math.max(1, Math.round(w));
    c.height = Math.max(1, Math.round(h));
    const g = c.getContext("2d");
    // (the places you stay most glow wider, as well as brighter)
    for (const p of pts) {
      const d = disc(Math.max(2, rad * scale * (1 + 2 * Math.max(0, p[2] - 0.45))));
      const half = d.width / 2;
      g.globalAlpha = Math.min(1, p[2]);
      g.drawImage(d, (p[0] - ox) * scale - half, (p[1] - oy) * scale - half);
    }
    const img = g.getImageData(0, 0, c.width, c.height);
    const px = img.data;
    for (let i = 3; i < px.length; i += 4) {
      const a = px[i];
      if (!a) continue;
      const j = a * 4;
      px[i - 3] = PALETTE[j];
      px[i - 2] = PALETTE[j + 1];
      px[i - 1] = PALETTE[j + 2];
      px[i] = PALETTE[j + 3];
    }
    g.putImageData(img, 0, 0);
    return c.toDataURL("image/png");
  }
  const heatPics = { key: "", job: 0 };
  function drawHeat() {
    const on = opts.show.heat && hist.heat && !live.replay;
    if (!on) {
      if (heatPics.key) {
        heatG.innerHTML = heatMarks.innerHTML = "";
        heatPics.key = "";
        heatPics.job++;
      }
      return;
    }
    const key = `${hist.heat.name}|${hist.heat.rev}|${opts.heatMode}`;
    if (key !== heatPics.key) {
      heatPics.key = key;
      const job = ++heatPics.job;
      const w = heatOnWorld(hist.heat, byId, opts.heatMode, ctx.extOf);
      heatG.innerHTML = "";
      // (the longest stay first, so a small mark is never hidden under a big one beside it)
      heatMarks.innerHTML = w.dots.sort((a, b) => b.v - a.v).map((d) => {
        const tip = `${nameOf(byId.get(d.zone))}: ${shortTime(d.v, L())}`;
        return `<button type="button" class="heat-dot" data-zone="${d.zone}" data-left="${d.at[0]}" data-top="${d.at[1]}" data-v="${d.v}" title="${esc(tip)}" aria-label="${esc(tip)}"></button>`;
      }).join("");
      for (const b of heatMarks.querySelectorAll(".heat-dot")) {
        const m = heatDot(Number(b.dataset.v), w.max);
        b.style.setProperty("--c", m.edge);
        b.style.setProperty("--hot", m.hot);
        b.style.setProperty("--s", `${m.size}px`);
      }
      place(heatMarks);
      // the areas a few at a time, so the page stays smooth while a long history is drawn
      const todo = [...w.groups];
      const step = () => {
        if (job !== heatPics.job) return;
        const t0 = performance.now();
        while (todo.length && performance.now() - t0 < 24) {
          const gr = todo.shift();
          const k = Math.max(0.5, Math.min(3, 1400 / Math.max(gr.box.w, gr.box.h)));
          const im = document.createElementNS(SVGNS, "image");
          im.setAttribute("href", paintHeat(gr.box.w * k, gr.box.h * k, gr.pts, gr.r, k, gr.box.x, gr.box.y));
          for (const [a, v] of [["x", gr.box.x], ["y", gr.box.y], ["width", gr.box.w], ["height", gr.box.h]]) im.setAttribute(a, String(v));
          im.setAttribute("preserveAspectRatio", "none");
          im.dataset.zone = String(gr.zone);
          heatG.append(im);
        }
        showByExpansion();
        if (todo.length) setTimeout(step, 0);
      };
      step();
    }
    showByExpansion();
  }
  // areas of an expansion turned off stay dark
  function showByExpansion() {
    for (const el of [...heatG.children, ...heatMarks.children]) {
      const z = byId.get(Number(el.dataset.zone));
      el.style.display = z && !ctx.state.exps.has(z.exp) ? "none" : "";
    }
  }

  function drawWorld() {
    const rp = live.replay;
    drawHeat();
    let dots = "";
    // the trail (or, in a replay, the session's whole line faint and the part played so far)
    // (2.63.2) every line drawn twice: a dark casing under all of them, then the colours, so they stand out on any
    // area's colour (casings first, so crossing lines are not cut by each other's casing)
    let under = "", lines = "";
    const draw = (cls, d) => {
      under += `<path class="case ${cls}" d="${d}"/>`;
      lines += `<path class="${cls}" d="${d}"/>`;
    };
    const heatOn = opts.show.heat && !rp; // (the heatmap shows nothing else)
    const segs = rp ? rp.segs : opts.show.trail && !heatOn ? hist.trail?.segs : null;
    const beatOn = !rp && !heatOn && opts.show.beat;
    const pick = beatOn ? picked() : null;
    if (segs) {
      // the days before the last one a shade thinner and paler, so that where you went last stands out
      const { old, last } = rp ? { old: [], last: segs } : splitLastDay(segs);
      for (const [part, age] of [[old, " old"], [last, ""]]) {
        const t = trailOnWorld(part, byId, ctx.extOf);
        const cls = rp || pick ? " faint" : age;
        for (const l of t.lines) draw(`tl${cls}`, polyPath(l));
        for (const [a, b] of t.jumps) draw(`tj${cls}`, polyPath([a, b]));
      }
    }
    // (2.61.0) the journey picked in "NMs you beat", in gold over the rest
    if (pick) {
      const t = trailOnWorld([pick.pts], byId, ctx.extOf);
      for (const l of t.lines) draw("jy", polyPath(l));
      for (const [a, b] of t.jumps) draw("jy jump", polyPath([a, b]));
    }
    if (rp) {
      const done = rp.pts.filter((p) => p[0] <= rp.t);
      const t = trailOnWorld([done], byId, ctx.extOf);
      for (const l of t.lines) draw("tl now", polyPath(l));
      for (const [a, b] of t.jumps) draw("tj now", polyPath([a, b]));
    }
    trailG.innerHTML = under + lines;
    // (2.68.0) a date badge where each day starts on the line
    if (segs) {
      for (const { pt } of dayStarts(rp ? rp.pts : flatPoints(segs))) {
        const s = worldSpot(byId.get(pt[1]), pt[2], pt[3], ctx.extOf(pt[1]));
        if (s) dots += `<span class="live-day${s.marker ? " at-dot" : ""}" data-left="${s.at[0]}" data-top="${s.at[1]}" title="${esc(clock(pt[0]))}"><b>${esc(dayText(pt[0]))}</b></span>`;
      }
    }
    // knockouts
    const kos = rp ? rp.ko.filter((k) => k.t <= rp.t) : opts.show.deaths && !heatOn ? hist.trail?.ko || [] : [];
    for (const k of kos) {
      const s = worldSpot(byId.get(k.zone), k.x, k.z, ctx.extOf(k.zone));
      if (!s) continue;
      dots += `<span class="live-ko${s.marker ? " at-dot" : ""}" data-left="${s.at[0]}" data-top="${s.at[1]}" title="${esc(tr("koTip", { when: clock(k.t), by: k.by || "?", lv: k.lvl ?? "?", a: byId.get(k.zone) ? nameOf(byId.get(k.zone)) : "" }))}"><i></i></span>`;
    }
    // a trophy where you beat each NM (a click picks its journey)
    // an area shown only as a marker (Gusgen Mines) puts all its NMs on one spot: one trophy for them all with their
    // number on it; the list of every NM (the newest kill first) opens when the trophy is pointed at
    if (beatOn) {
      const spots = new Map();
      for (const g of hist.groups) {
        const s = worldSpot(byId.get(g.zone), g.last.x, g.last.z, ctx.extOf(g.zone));
        if (!s) continue;
        const key = s.marker ? `zone:${g.zone}` : g.key;
        if (!spots.has(key)) spots.set(key, { at: s.at, marker: s.marker, zone: g.zone, groups: [] });
        spots.get(key).groups.push(g);
      }
      const row = (g) => {
        const f = nmFacts(g.zone, g.name);
        return `<span class="beat-row-tag" data-beat-row-key="${esc(g.key)}"><b class="beat-kind${f.hnm ? " hnm" : ""}">${esc(tr(f.hnm ? "kpTag_hnm" : "beatNm"))}</b><span class="beat-name">${esc(g.name)}</span>`
          + `${f.lv ? `<em>${esc(f.lv)}</em>` : ""}${g.kills.length > 1 ? `<span class="beat-n">×${g.kills.length}</span>` : ""}</span>`;
      };
      for (const sp of spots.values()) {
        const gs = [...sp.groups].sort((a, b) => b.last.t - a.last.t);
        const on = pick && gs.some((g) => g.kills.includes(pick));
        const hnm = gs.some((g) => nmFacts(g.zone, g.name).hnm);
        const many = gs.length > 1;
        const attr = many ? `data-beat-zone="${sp.zone}"` : `data-beat-key="${esc(gs[0].key)}"`;
        dots += `<button type="button" class="live-beat${on ? " on" : ""}${hnm ? " hnm" : ""}${many ? " stack" : ""}${sp.marker ? " at-dot" : ""}" ${attr} data-left="${sp.at[0]}" data-top="${sp.at[1]}" aria-label="${esc(gs.map((g) => g.name).join(", "))}"><i></i>`
          + (many ? `<span class="beat-count">${gs.length}</span><span class="beat-tag list"><span class="beat-head">${esc(tr("beatStack", { n: gs.length, k: gs.reduce((n, g) => n + g.kills.length, 0) }))}</span>` : `<span class="beat-tag">`)
          + `${gs.map(row).join("")}</span></button>`;
      }
    }
    // the replay's flashes (NM events of the last few seconds of play time)
    if (rp) {
      for (const f of rp.flashes) dots += `<span class="rp-flash" data-ev="${esc(f.e)}" data-left="${f.at[0]}" data-top="${f.at[1]}"><i></i></span>`;
    }
    marks.innerHTML = dots;
    place(marks);
    declutterSoon(0);
  }
  // the open list of a trophy that stands for several NMs: on the trophy's right, on its left when the map ends there
  // or the info card stands there,
  // moved up when it would run off the bottom; it always touches the trophy, so the pointer can go from one to the other
  function placeList(b) {
    const list = b.querySelector(".beat-tag.list");
    if (!list) return;
    b.classList.remove("flip");
    list.style.removeProperty("--by");
    const m = mapEl.getBoundingClientRect(), card = $("info")?.getBoundingClientRect(), i = b.querySelector("i").getBoundingClientRect();
    let r = list.getBoundingClientRect();
    if (!r.width) return; // (closed)
    const end = card?.width && card.left > i.right && card.top < r.bottom && card.bottom > r.top ? card.left : m.right;
    if (r.right > end - 4 && i.left - r.width > m.left) {
      b.classList.add("flip");
      r = list.getBoundingClientRect();
    }
    const up = Math.min(r.bottom - (m.bottom - 4), r.height - i.height);
    if (up > 0) list.style.setProperty("--by", `${-Math.round(up)}px`);
  }
  for (const type of ["pointerover", "focusin"]) {
    marks.addEventListener(type, (ev) => {
      const b = ev.target.closest(".live-beat.stack");
      if (b && !b.contains(ev.relatedTarget)) placeList(b);
    });
  }

  // (2.63.3) every badge is shown and none overlaps: each goes beside its trophy on the right if that is free, else on
  // the left, else a row or a few up or down (on either side); never over another trophy. The picked NM's first, then
  // HNMs, then the newest kills (a list of several NMs opens over them and takes no place). One with no free place stays on the right. A badge never covers
  // an area's dot either (it opens the area).
  let declutterTimer = 0;
  function declutterSoon(wait = 120) {
    clearTimeout(declutterTimer);
    declutterTimer = setTimeout(() => requestAnimationFrame(declutterBeats), wait);
  }
  function declutterBeats() {
    const tags = [...marks.querySelectorAll(".live-beat .beat-tag:not(.list)")];
    if (!tags.length) return;
    for (const tag of tags) {
      tag.style.removeProperty("--bx");
      tag.style.removeProperty("--by");
    }
    const rank = new Map(hist.groups.map((g, i) => [g.key, i]));
    const gap = 2;
    const placed = [...marks.querySelectorAll(".live-beat > :is(i, .beat-count)")].map((i) => i.getBoundingClientRect())
      .concat([...marks.parentElement.querySelectorAll(":scope > .marker")].map((m) => m.getBoundingClientRect()).filter((r) => r.width))
      .map((r) => ({ x: r.left, y: r.top, w: r.width, h: r.height }));
    const items = tags.map((tag) => {
      const b = tag.parentElement, r = tag.getBoundingClientRect(), ir = b.querySelector("i").getBoundingClientRect();
      const prio = (b.classList.contains("on") ? 1e6 : 0) + (b.classList.contains("hnm") ? 1e5 : 0)
        + (rank.get(b.dataset.beatKey) || 0);
      // the left place mirrors the right one round the trophy
      const left = ir.left - (r.left - ir.right) - r.width - r.left;
      return { tag, prio, x: r.left, y: r.top, w: r.width, h: r.height, left };
    }).sort((a, b) => b.prio - a.prio);
    const hits = (x, y, w, h) => placed.some((p) => x < p.x + p.w + gap && p.x < x + w + gap && y < p.y + p.h + gap && p.y < y + h + gap);
    for (const it of items) {
      const cands = [];
      for (let k = 0; k <= 4; k++) {
        for (const dy of k ? [-k, k] : [0]) for (const dx of [0, it.left]) cands.push([dx, dy * (it.h + gap)]);
      }
      const [dx, dy] = cands.find(([cx, cy]) => !hits(it.x + cx, it.y + cy, it.w, it.h)) || [0, 0];
      placed.push({ x: it.x + dx, y: it.y + dy, w: it.w, h: it.h });
      if (dx || dy) {
        it.tag.style.setProperty("--bx", `${Math.round(dx)}px`);
        it.tag.style.setProperty("--by", `${Math.round(dy)}px`);
      }
    }
  }
  api.declutterSoon = () => declutterSoon();

  // ---- on an area's map (drawn under the players and NMs, live-ui.js drawArea) ----
  // the area's spots come with the area (asked for when its map is first shown, again when the heatmap changed)
  const areaPics = new Map();
  async function loadArea(zone) {
    const a = hist.areas.get(zone);
    if (!hist.heat || (a && (a.rev === hist.heat.rev || a.busy))) return;
    hist.areas.set(zone, { ...(a || {}), busy: true });
    const got = await getJson(`${API}/heat?name=${encodeURIComponent(hist.heat.name)}&zone=${zone}`);
    hist.areas.set(zone, got && !got.same ? { rev: hist.heat.rev, heat: got } : { ...(a || {}), busy: false });
    if (got && !got.same) ctx.refreshAreas();
  }
  function areaPic(zone, map) {
    const a = hist.areas.get(zone);
    if (!a?.heat) return null;
    const key = `${zone}|${map}|${opts.heatMode}|${a.rev}|${hist.heat?.name}`;
    if (!areaPics.has(key)) {
      const h = heatOnMap(a.heat, zone, map, opts.heatMode);
      if (areaPics.size > 40) areaPics.clear();
      areaPics.set(key, h.pts.length ? paintHeat(1024, 1024, h.pts, h.r, 2, 0, 0) : "");
    }
    return areaPics.get(key);
  }
  api.areaHtml = (zone, map) => {
    const rp = live.replay;
    let html = "";
    if (opts.show.heat && hist.heat && !rp) {
      loadArea(zone);
      const pic = areaPic(zone, map);
      if (pic) html += `<image class="hm-img" href="${pic}" x="0" y="0" width="512" height="512" preserveAspectRatio="none"/>`;
      return html; // (the heatmap shows nothing else)
    }
    const segs = rp ? [rp.pts.filter((p) => p[0] <= rp.t)] : opts.show.trail ? hist.trail?.segs : null;
    const pick = !rp && opts.show.beat ? picked() : null;
    let under = "", over = ""; // (2.63.2) a dark casing under the lines, as on the world map
    const draw = (cls, d) => {
      under += `<path class="case ${cls}" d="${d}"/>`;
      over += `<path class="${cls}" d="${d}"/>`;
    };
    if (segs) for (const l of trailOnMap(segs, zone, map)) if (l.length > 1) draw(`tm${pick ? " faint" : ""}`, polyPath(l));
    if (pick) for (const l of trailOnMap([pick.pts], zone, map)) if (l.length > 1) draw("tmj", polyPath(l));
    html += under + over;
    // (2.68.0) the date badges where days start in this area and floor
    const daySegs = rp ? rp.segs : segs;
    if (daySegs) {
      for (const { pt } of dayStarts(rp ? rp.pts : flatPoints(daySegs))) {
        if (pt[1] !== zone || pt[4] !== map || pt[5] == null) continue;
        const txt = esc(dayText(pt[0]));
        html += `<g class="dm" transform="translate(${pt[5]} ${pt[6]})"><circle r="1.3"/><text x="2.4" y="-2.4">${txt}</text><title>${esc(clock(pt[0]))}</title></g>`;
      }
    }
    if (!rp && opts.show.beat) {
      for (const g of hist.groups) {
        const sp = g.last.spot;
        if (g.zone !== zone || !sp || sp[0] !== map) continue;
        const on = pick && g.kills.includes(pick);
        html += `<g class="bm${on ? " on" : ""}" data-beat-key="${esc(g.key)}" transform="translate(${sp[1]} ${sp[2]})"><circle r="1.6"/><path d="M-.75 -.7h1.5v.5a.75 .75 0 0 1 -1.5 0Z M-.2 .5h.4v.45h-.4Z"/></g>`;
      }
    }
    const kos = rp ? rp.ko.filter((k) => k.t <= rp.t) : opts.show.deaths ? hist.trail?.ko || [] : [];
    for (const k of kos) {
      if (k.zone !== zone || k.map !== map || !k.c) continue;
      html += `<g class="km" transform="translate(${k.c[0]} ${k.c[1]})"><path d="M-1 -1L1 1M1 -1L-1 1"/><title>${esc(tr("koTip", { when: clock(k.t), by: k.by || "?", lv: k.lvl ?? "?", a: "" }))}</title></g>`;
    }
    if (rp?.at && rp.at.zone === zone && rp.at.floor === map && rp.at.px != null) {
      html += `<g class="lp me replay" transform="translate(${rp.at.px} ${rp.at.py})"><circle class="lp-ring" r="1.9"/><circle class="lp-dot" r="1"/></g>`;
    }
    return html;
  };

  // ---- the panel: switches, range, heat mode, what is kept, the sessions, clearing ----
  function legend() {
    const box = $("liveHeatLegend");
    if (!opts.show.heat || !hist.heat) {
      box.textContent = "";
      return;
    }
    const w = heatOnWorld(hist.heat, byId, opts.heatMode, ctx.extOf);
    if (!w.max) {
      box.textContent = tr("heatEmpty");
      return;
    }
    const most = hoursText(w.max, L());
    box.innerHTML = `<span>${esc(tr("heatLess"))}</span><b class="heat-ramp"></b><span>${esc(tr("heatMore", { m: most }))}</span>`;
    box.querySelector(".heat-ramp").style.background = `linear-gradient(90deg, ${HEAT_RAMP.join(", ")})`;
  }
  // ---- the switch: on the map (and in the Travels page); while on, the map shows the heatmap and nothing else ----
  $("heatBar").hidden = false;
  function applyHeatMode() {
    const on = !!opts.show.heat;
    document.body.classList.toggle("heat-mode", on);
    $("heatSwitch").setAttribute("aria-pressed", String(on));
    $("liveShow_heat").checked = on;
  }
  function setHeat(on) {
    opts.show.heat = on;
    save();
    if (on && live.replay) stopReplay(true);
    applyHeatMode();
    load(true);
  }
  $("heatSwitch").addEventListener("click", () => setHeat(!opts.show.heat));
  applyHeatMode();
  function renderSessions() {
    const k = hist.kept;
    $("liveKept").textContent = k
      ? tr(k.play ? "keptText" : "keptNone", { h: hoursText(k.play, L()), since: k.first ? new Date(`${k.first}T00:00`).toLocaleDateString(L(), { year: "numeric", month: "short", day: "numeric" }) : "", max: hoursText(k.limit, L()) })
      : "";
    const rows = opts.moreSessions ? hist.sessions : hist.sessions.slice(0, 8); // (2.68.1) every session kept: the list scrolls
    $("liveSessions").innerHTML = rows.map((s, i) => {
      const areas = s.zones.length;
      const meta = [shortTime(s.play, L()), tr("sessAreas", { n: areas }), s.ko ? tr("sessKo", { n: s.ko }) : "", s.open ? tr("sessNow") : ""].filter(Boolean).join(" · ");
      const where = s.zones.slice(0, 3).map((z) => (byId.get(z) ? nameOf(byId.get(z)) : z)).join(", ");
      return `<li><div><b>${esc(clock(s.start))}</b><small>${esc(meta)}</small><small class="sess-where">${esc(where)}</small></div>
        <span class="sess-btns"><button type="button" class="pt-f" data-replay="${i}"${s.play < 10 ? " disabled" : ""}>${esc(tr("replay"))}</button>${s.open || viewOnly ? ""
          : `<button type="button" class="link-btn danger sess-forget" data-forget="${i}" title="${esc(tr("sessForgetTip"))}">${esc(tr(forgetArmed.key === `${s.start}` ? "sessForgetAgain" : "sessForget"))}</button>`}</span></li>`;
    }).join("") || `<li class="empty">${esc(tr("sessNone"))}</li>`;
    const all = hist.sessions.reduce((n, s) => n + (s.play || 0), 0);
    const first = hist.sessions.length ? hist.sessions[hist.sessions.length - 1].start : null;
    $("liveReplayAll").disabled = all < 10 || replayAllBusy;
    $("liveReplayAllNote").textContent = all >= 10 && first != null
      ? tr("replayAllNote", { d: shortTime(all, L()), since: new Date(first * 1000).toLocaleDateString(L(), { month: "short", day: "numeric" }) })
      : "";
    $("liveMoreSessions").hidden = hist.sessions.length <= 8;
    $("liveMoreSessions").textContent = tr(opts.moreSessions ? "sessFewer" : "sessMore");
  }
  // ---- (2.61.0) the NMs you beat in the period chosen, newest first: a click lights the way you went to it ----
  const picked = () => (hist.pick == null ? null : hist.journeys.find((j) => j.t === hist.pick) || null);
  const areaOf = (z) => (byId.get(z) ? nameOf(byId.get(z)) : String(z));
  const yalms = (d) => tr("beatYalms", { n: d.toLocaleString(L()) });
  // an NM's level and whether it is an HNM: a big NM on the map that is not a "lesser" one (as the map's own tags say),
  // its level from there, else from the area's NM list (game/points/<zone>.json, asked for once)
  function nmFacts(zone, name) {
    const kp = (ctx.lib()?.kpList?.() || []).map((o) => o.p).find((p) => p.zone === zone && p.name === name && p.lv);
    const hnm = !!kp && kp.kind === "hnm" && !kp.lesser;
    if (kp) return { hnm, lv: levelText(kp.lv) };
    if (!hist.nmRows.has(zone)) {
      hist.nmRows.set(zone, null);
      getJson(`game/points/${zone}.json`).then((d) => {
        hist.nmRows.set(zone, d?.nm || []);
        drawWorld();
        renderBeat();
        ctx.refreshAreas();
      });
    }
    const row = (hist.nmRows.get(zone) || []).find((r) => r.n === name);
    return { hnm: false, lv: levelText(row?.lv) };
  }
  // what one kill dropped, the same item counted once ("Quadav Charm ×4")
  function dropsHtml(j) {
    if (!j.drops.length) return `<span class="beat-drop none">${esc(tr("beatNoDrop"))}</span>`;
    const by = new Map();
    for (const d of j.drops) by.set(d.item, { ...d, n: (by.get(d.item)?.n || 0) + 1 });
    return [...by.values()].map((d) => `<span class="beat-drop"><img class="ic" src="game/items/${d.item}.png" alt="" loading="lazy">`
      + `${esc(d.itemName || `#${d.item}`)}${d.n > 1 ? ` <b class="beat-dn">×${d.n}</b>` : ""}</span>`).join("");
  }
  // the hover box of a trophy: every kill of that NM in the period chosen, newest first, with what it dropped
  function groupTip(g, most = 12) {
    const f = nmFacts(g.zone, g.name);
    const rows = [...g.kills].reverse();
    const shown = rows.slice(0, most);
    return `<b>${esc(g.name)}</b><span class="tip-kind">${esc([tr(f.hnm ? "kpTag_hnm" : "beatNm"), f.lv, areaOf(g.zone)].filter(Boolean).join(" · "))}</span>`
      + `<span class="tip-h">${esc(tr("beatKills", { n: g.kills.length }))}</span>`
      + shown.map((j) => `<span class="tip-line beat-kill"><span class="beat-when">${esc(clock(j.t))}</span>`
        + `<small>${esc([shortTime(j.dur, L()), yalms(j.dist), j.kos ? tr("sessKo", { n: j.kos }) : ""].filter(Boolean).join(" · "))}</small>`
        + `<span class="beat-drops">${dropsHtml(j)}</span></span>`).join("")
      + (rows.length > shown.length ? `<span class="tip-line">${esc(tr("beatMoreKills", { n: rows.length - shown.length }))}</span>` : "")
      + `<span class="tip-kind">${esc(tr("beatClick"))}</span>`;
  }
  // the NMs a trophy stands for: one, or (a marker area's trophy) every NM beaten there, the newest kill first
  function groupsAt(el) {
    if (el.dataset.beatZone != null) {
      return hist.groups.filter((g) => g.zone === Number(el.dataset.beatZone)).sort((a, b) => b.last.t - a.last.t);
    }
    const g = hist.groups.find((o) => o.key === el.dataset.beatKey);
    return g ? [g] : [];
  }
  const groupAt = (target) => {
    const el = target?.closest?.(".live-beat[data-beat-key], .live-beat[data-beat-zone], .bm[data-beat-key]");
    return el ? groupsAt(el)[0] || null : null;
  };
  // (world map; the trophy of several NMs opens its list instead, where each name has this box) app.js shows this in its own hover box at once, as it does for the NMs' cards
  api.tipAt = (target) => {
    const one = target?.closest?.(".live-beat [data-beat-row-key]");
    const g1 = one && hist.groups.find((g) => g.key === one.dataset.beatRowKey);
    if (g1) return groupTip(g1);
    const el = target?.closest?.(".live-beat[data-beat-key], .live-beat[data-beat-zone]");
    const gs = el ? groupsAt(el) : [];
    return gs.length === 1 ? groupTip(gs[0]) : null;
  };
  // (area maps) the same box beside the pointer
  const tipEl = $("tip");
  document.addEventListener("pointermove", (ev) => {
    if (!tipEl || !ev.target.closest?.(".pts")) return;
    const g = groupAt(ev.target);
    if (!g) {
      if (tipEl.dataset.beat) {
        tipEl.hidden = true;
        delete tipEl.dataset.beat;
      }
      return;
    }
    tipEl.innerHTML = groupTip(g);
    tipEl.dataset.beat = "1";
    tipEl.hidden = false;
    const r = tipEl.getBoundingClientRect();
    const y = ev.clientY + 18 + r.height > window.innerHeight ? Math.max(8, ev.clientY - r.height - 10) : ev.clientY + 18;
    const x = ev.clientX + 14 + r.width > window.innerWidth ? ev.clientX - r.width - 14 : ev.clientX + 14;
    tipEl.style.transform = `translate(${Math.max(8, x)}px, ${y}px)`;
  });
  document.addEventListener("click", (ev) => {
    const el = ev.target.closest?.(".pts .bm[data-beat-key]");
    const g = el && hist.groups.find((o) => o.key === el.dataset.beatKey);
    if (!g) return;
    ev.stopPropagation();
    pickJourney(g.last.t, false);
  }, true);
  const kindBadge = (j) => {
    const f = nmFacts(j.zone, j.name);
    return `<span class="beat-kind${f.hnm ? " hnm" : ""}">${esc(tr(f.hnm ? "kpTag_hnm" : "beatNm"))}</span>${f.lv ? `<span class="beat-lv">${esc(f.lv)}</span>` : ""}`;
  };
  function renderBeat() {
    const all = [...hist.journeys].reverse();
    const rows = hist.beatAll ? all : all.slice(0, 8);
    $("liveBeat").innerHTML = rows.map((j) => {
      const meta = [shortTime(j.dur, L()), yalms(j.dist), j.kos ? tr("sessKo", { n: j.kos }) : ""].filter(Boolean).join(" · ");
      const drops = j.drops.map((d) => `<img class="ic" src="game/items/${d.item}.png" alt="${esc(d.itemName || "")}" title="${esc(d.itemName || `#${d.item}`)}" loading="lazy">`).join("");
      return `<li class="beat-row${hist.pick === j.t ? " on" : ""}" data-beat-row="${j.t}" tabindex="0" title="${esc(tr("beatPick"))}">
        <div><b><i class="beat-ic" aria-hidden="true"></i>${kindBadge(j)}${esc(j.name)}</b><small>${esc(areaOf(j.zone))} · ${esc(clock(j.t))}</small>
        <small>${esc(meta)}${drops ? ` <span class="beat-drops">${drops}</span>` : ""}</small></div>
        <button type="button" class="pt-f" data-beat-replay="${j.t}"${j.dur < 10 ? " disabled" : ""}>${esc(tr("replay"))}</button></li>`;
    }).join("") || `<li class="empty">${esc(tr("beatNone"))}</li>`;
    $("liveMoreBeat").hidden = all.length <= 8;
    $("liveMoreBeat").textContent = tr(hist.beatAll ? "sessFewer" : "beatMore", { n: all.length });
  }
  function pickJourney(t, fly = true) {
    hist.pick = hist.pick === t ? null : t;
    const j = picked();
    if (j && !hist.beatAll && [...hist.journeys].reverse().indexOf(j) >= 8) hist.beatAll = true; // (its row shown)
    renderBeat();
    redraw();
    if (!j || !fly) return;
    document.querySelector(`#liveBeat [data-beat-row="${j.t}"]`)?.scrollIntoView({ block: "nearest" });
    if (opts.follow) { // (looking back at a journey: the map stops following you)
      opts.follow = false;
      if ($("liveFollow")) $("liveFollow").checked = false;
      save();
    }
    if (ctx.state.selected !== j.zone) ctx.select(j.zone, { fly: false });
    const card = ctx.card();
    if (card?.z.id === j.zone && j.spot) {
      const idx = card.floors.findIndex((f) => f.map === j.spot[0]);
      if (idx >= 0 && idx !== card.shown) card.setFloor(idx);
    }
    const t0 = trailOnWorld([j.pts], byId, ctx.extOf);
    const pts = t0.lines.flat().concat(t0.jumps.flat());
    const end = worldSpot(byId.get(j.zone), j.x, j.z, ctx.extOf(j.zone));
    if (end) pts.push(end.at);
    if (!pts.length) return;
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
    const x = Math.min(...xs), y = Math.min(...ys);
    ctx.flyToBox({ x, y, w: Math.max(...xs) - x, h: Math.max(...ys) - y }, 0.7, 2.5);
  }
  $("liveBeat").addEventListener("click", (ev) => {
    const r = ev.target.closest("[data-beat-replay]");
    if (r) {
      const j = hist.journeys.find((o) => o.t === Number(r.dataset.beatReplay));
      if (j) startReplay({ start: j.start, end: j.t, play: j.dur, name: hist.name, beat: j.name });
      return;
    }
    const row = ev.target.closest("[data-beat-row]");
    if (row) pickJourney(Number(row.dataset.beatRow));
  });
  $("liveBeat").addEventListener("keydown", (ev) => {
    const row = ev.target.closest("[data-beat-row]");
    if (row && (ev.key === "Enter" || ev.key === " ") && ev.target === row) {
      ev.preventDefault();
      pickJourney(Number(row.dataset.beatRow));
    }
  });
  $("liveMoreBeat").addEventListener("click", () => {
    hist.beatAll = !hist.beatAll;
    renderBeat();
  });
  // (2.68.0) Forget: a session taken out of the history, the replays and the heatmap (a second click within 4 s)
  $("liveSessions").addEventListener("click", async (ev) => {
    const b = ev.target.closest("[data-replay]");
    if (b) startReplay(hist.sessions[Number(b.dataset.replay)]);
    const f = ev.target.closest("[data-forget]");
    const s = f && hist.sessions[Number(f.dataset.forget)];
    if (!s) return;
    if (forgetArmed.key !== `${s.start}` || Date.now() - forgetArmed.at > 4000) {
      Object.assign(forgetArmed, { key: `${s.start}`, at: Date.now() });
      renderSessions();
      setTimeout(() => {
        if (Date.now() - forgetArmed.at >= 4000) {
          forgetArmed.key = "";
          renderSessions();
        }
      }, 4100);
      return;
    }
    forgetArmed.key = "";
    const res = await fetch(`${API}/forget`, { method: "POST", headers: { "X-World-Monitor": "atlas", "Content-Type": "application/json" },
      body: JSON.stringify({ name: s.name, from: s.start, to: s.end }) }).catch(() => null);
    const got = res ? await res.json().catch(() => null) : null;
    $("liveClearMsg").textContent = res?.ok ? "" : tr("sessForgetFailed", { e: got?.error || "no answer" });
    if (live.replay) stopReplay();
    hist.trail = hist.heat = null;
    hist.areas.clear();
    load(true);
  });
  let replayAllBusy = false;
  $("liveReplayAll").addEventListener("click", async () => {
    if (replayAllBusy || !hist.sessions.length) return;
    replayAllBusy = true;
    $("liveReplayAll").disabled = true;
    $("liveReplayAll").textContent = tr("replayAllLoading");
    const first = hist.sessions[hist.sessions.length - 1];
    try {
      await startReplay({ all: true, name: hist.name, start: first.start, end: Math.floor(Date.now() / 1000) });
    } finally {
      replayAllBusy = false;
      $("liveReplayAll").textContent = tr("replayAll");
      renderSessions();
    }
  });
  $("liveMoreSessions").addEventListener("click", () => {
    opts.moreSessions = !opts.moreSessions;
    renderSessions();
  });
  for (const key of ["trail", "deaths", "beat"]) {
    const box = $(`liveShow_${key}`);
    box.checked = !!opts.show[key];
    box.addEventListener("change", () => {
      opts.show[key] = box.checked;
      save();
      load(true);
    });
  }
  $("liveShow_heat").addEventListener("change", (ev) => setHeat(ev.target.checked));
  $("liveRange").value = opts.range;
  $("liveRange").addEventListener("change", (ev) => {
    opts.range = ev.target.value;
    save();
    hist.trail = null;
    load(true);
  });
  let clearArmed = 0;
  if (viewOnly) $("liveClear").style.display = "none";
  $("liveClear").addEventListener("click", async () => {
    if (Date.now() - clearArmed > 4000) {
      clearArmed = Date.now();
      $("liveClear").textContent = tr("clearAgain");
      setTimeout(() => {
        if (Date.now() - clearArmed >= 4000) $("liveClear").textContent = tr("clearHist");
      }, 4100);
      return;
    }
    clearArmed = 0;
    $("liveClear").textContent = tr("clearHist");
    const res = await fetch(`${API}/clear`, { method: "POST", headers: { "X-World-Monitor": "atlas", "Content-Type": "application/json" }, body: "{}" }).catch(() => null);
    $("liveClearMsg").textContent = res?.ok ? tr("cleared") : tr("clearFailed");
    hist.trail = hist.heat = null;
    hist.areas.clear();
    load(true);
  });

  // ---- loading: the sessions every minute, the trail and heatmap while shown ----
  let busy = false;
  async function load(force = false) {
    // you, or (when you are not in the game) the one you chose before, else the one seen last
    const recent = live.data?.recent || [];
    const name = live.me?.name || (opts.me && recent.includes(opts.me) ? opts.me : recent[0]) || hist.name;
    if (!name || busy) return redraw();
    const now = Date.now() / 1000;
    if (!force && name === hist.name && now - hist.loadedAt < 30) return;
    busy = true;
    try {
      if (name !== hist.name) {
        hist.trail = hist.heat = null;
        hist.areas.clear();
      }
      hist.name = name;
      const s = await getJson(`${API}/sessions?name=${encodeURIComponent(name)}`);
      if (s) {
        hist.sessions = s.sessions || [];
        hist.kept = s.kept;
      }
      if ((opts.show.trail || opts.show.deaths || opts.show.beat) && !opts.show.heat) {
        const [a, b] = rangeOf(opts.range, hist.sessions, Math.floor(now));
        hist.trail = dropZoningPoints(await getJson(`${API}/trail?name=${encodeURIComponent(name)}&from=${a}&to=${b}&events=1`));
        hist.journeys = nmJourneys(hist.trail);
        hist.groups = beatGroups(hist.journeys);
        if (hist.pick != null && !picked()) hist.pick = null;
      }
      if (opts.show.heat && (force || !hist.heat || now - hist.heatAt > 60)) {
        const got = await getJson(`${API}/heat?name=${encodeURIComponent(name)}&rev=${hist.heat?.rev || 0}`);
        if (got && !got.same) hist.heat = got; // (unchanged since the last time: kept as it is)
        hist.heatAt = now;
      }
      hist.loadedAt = now;
    } finally {
      busy = false;
    }
    renderSessions();
    renderBeat();
    redraw();
  }
  function redraw() {
    drawWorld();
    legend();
    ctx.refreshAreas();
  }
  api.tick = () => load(false); // with each live answer
  api.applyLanguage = () => {
    renderSessions();
    renderBeat();
    redraw();
    if (live.replay) {
      drawTrack();
      showSpeed();
      renderReplay();
    }
  };

  // ======== replay ========
  const bar = $("replayBar");
  async function startReplay(s) {
    if (!s || !hist.name) return;
    const tr0 = dropZoningPoints(await getJson(`${API}/trail?name=${encodeURIComponent(hist.name)}&from=${s.start}&to=${s.end + 60}&events=1`));
    if (!tr0?.segs?.length) return;
    const pts = flatPoints(tr0.segs);
    // (the replay's clock: the breaks between sessions cut to a few seconds, so everything kept plays without the
    // hours away from the game)
    const axis = playAxis(tr0.segs);
    stopReplay(true);
    live.replay = {
      s: { ...s, name: s.name || hist.name }, segs: tr0.segs, pts, ko: tr0.ko || [], nm: (tr0.nm || []).filter((e) => e.e !== "despawn"),
      axis, p: 0, t: pts[0][0], speed: opts.rpSpeed || 60, playing: true,
      at: null, flashes: [], shown: 0, zone: null, follow: true, last: performance.now(),
      still: stillSpans(tr0.segs, axis), days: replayDays(pts, axis),
    };
    mapEl.classList.add("replaying");
    if (opts.show.heat) {
      opts.show.heat = false; // (a replay shows the way you went, not the heatmap)
      save();
      applyHeatMode();
    }
    bar.hidden = false;
    const slider = $("rpSlider");
    slider.min = "0";
    slider.max = String(Math.max(1, Math.ceil(axis.total)));
    $("rpTitle").textContent = s.beat
      ? tr("rpTitleBeat", { n: s.beat, when: clock(s.start), d: shortTime(s.play, L()) })
      : s.all
      ? tr("rpTitleAll", { since: new Date(pts[0][0] * 1000).toLocaleString(L(), { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }), d: shortTime(axis.total, L()) })
      : tr("rpTitle", { when: clock(s.start), d: shortTime(s.play, L()) });
    drawTrack();
    showSpeed();
    $("rpEvents").innerHTML = "";
    $("rpFollow").checked = true;
    frame(true);
    requestAnimationFrame(loop);
  }
  function stopReplay(quiet = false) {
    if (!live.replay) return;
    live.replay = null;
    mapEl.classList.remove("replaying");
    bar.hidden = true;
    if (!quiet) {
      redraw();
      ctx.backToLive();
    }
  }
  api.stopReplay = () => stopReplay();
  function loop(now) {
    const rp = live.replay;
    if (!rp) return;
    const dt = (now - rp.last) / 1000;
    rp.last = now;
    if (rp.playing) {
      rp.p = Math.min(rp.axis.total, rp.p + dt * rp.speed);
      rp.t = toTime(rp.axis, rp.p);
      if (rp.p >= rp.axis.total) rp.playing = false;
      frame();
    }
    requestAnimationFrame(loop);
  }
  let lastDraw = 0;
  function frame(force = false) {
    const rp = live.replay;
    if (!rp) return;
    rp.at = replayAt(rp.pts, rp.t);
    // NM events and knockouts reached: a line each, and a flash where it happened
    const reached = [...rp.nm, ...rp.ko.map((k) => ({ ...k, e: "ko" }))].filter((e) => e.t <= rp.t).sort((a, b) => a.t - b.t);
    if (reached.length !== rp.shown) {
      rp.shown = reached.length;
      $("rpEvents").innerHTML = reached.slice(-4).reverse().map((e) => {
        const ln = eventLine(e);
        return ln ? `<li data-ev="${esc(e.e)}"><span class="t">${esc(clock(e.t, false))}</span> ${esc(tr(ln.key, ln.vars))}</li>` : "";
      }).join("");
    }
    rp.flashes = reached.filter((e) => rp.t - e.t < 120 && e.x != null && e.z != null).map((e) => {
      const s = worldSpot(byId.get(e.zone), e.x, e.z, ctx.extOf(e.zone));
      return s ? { e: e.e, at: s.at } : null;
    }).filter(Boolean);
    const now = performance.now();
    if (!force && now - lastDraw < 90) return; // about ten drawings a second
    lastDraw = now;
    renderReplay();
  }
  // (2.68.0) the timeline under the slider: standing still in blue, day starts as ticks; the day list to jump to
  function drawTrack() {
    const rp = live.replay;
    const total = Math.max(1, rp.axis.total);
    const pc = (p) => `${(100 * p / total).toFixed(3)}%`;
    const bands = rp.still.map(([p0, p1, t0, t1]) =>
      `<i class="st" data-l="${pc(p0)}" data-w="${pc(Math.max(0, p1 - p0))}" title="${esc(tr("rpStillTip", { from: clock(t0), to: clock(t1, false), d: shortTime(t1 - t0, L()) }))}"></i>`).join("");
    $("rpBands").innerHTML = `${bands}<div class="rp-done">${bands}</div>`;
    const many = rp.days.length > 1;
    $("rpTicks").innerHTML = many ? rp.days.slice(1).map((d) => `<i data-l="${pc(d.p)}"></i>`).join("") : "";
    // (2.69.0) under each tick (and at the start) the day and the time its play starts: "12 Dec 06:12"
    $("rpDays").innerHTML = many ? rp.days.map((d) => `<b data-l="${pc(d.p)}">${esc(dayStartText(d.t))}</b>`).join("") : "";
    $("rpDays").closest(".rp-controls").classList.toggle("days", many);
    // (the CSP forbids inline styles in markup: positions are set from data attributes)
    for (const el of [...$("rpBands").querySelectorAll(".st"), ...$("rpTicks").children]) {
      el.style.left = el.dataset.l;
      if (el.dataset.w) el.style.width = el.dataset.w;
    }
    placeDayLabels();
    $("rpDayLegend").hidden = !many;
    const sel = $("rpDay");
    sel.hidden = !many;
    sel.title = tr("rpDay");
    sel.innerHTML = rp.days.map((d, i) =>
      `<option value="${i}">${esc(tr("rpDayOpt", { day: new Date(d.t * 1000).toLocaleDateString(L(), { weekday: "short", year: "numeric", month: "short", day: "numeric" }), d: shortTime(d.play, L()) }))}</option>`).join("");
  }
  function dayStartText(t) {
    const d = new Date(t * 1000);
    const two = (n) => String(n).padStart(2, "0");
    return `${d.getDate()} ${d.toLocaleDateString(L(), { month: "short" })} ${two(d.getHours())}:${two(d.getMinutes())}`;
  }
  // (2.69.0) each day label starts at its tick (the last ones end at the track's end); one that would touch the label
  // before it is hidden, so close days do not run into each other (its tick stays)
  function placeDayLabels() {
    const box = $("rpDays");
    const w = box.clientWidth;
    let right = -Infinity;
    for (const el of box.children) {
      el.classList.remove("off");
      const x = Math.max(0, Math.min(w - el.offsetWidth, w * parseFloat(el.dataset.l) / 100));
      el.style.left = `${x}px`;
      if (x < right + 8) el.classList.add("off");
      else right = x + el.offsetWidth;
    }
  }
  new ResizeObserver(() => {
    if (live.replay) placeDayLabels();
  }).observe($("rpDays"));
  function showSpeed() {
    const rp = live.replay;
    if (!rp) return;
    $("rpSpeedVal").textContent = `${rp.speed}×`;
    $("rpSlower").disabled = rp.speed <= RP_SPEEDS[0];
    $("rpFaster").disabled = rp.speed >= RP_SPEEDS[RP_SPEEDS.length - 1];
    $("rpKeys").textContent = tr("rpKeys", { s: shortTime(skipStep(rp.speed), L()) });
  }
  function setSpeed(speed) {
    if (!live.replay) return;
    live.replay.speed = opts.rpSpeed = speed;
    save();
    showSpeed();
  }
  function seek(p) {
    const rp = live.replay;
    if (!rp) return;
    rp.p = Math.max(0, Math.min(rp.axis.total, p));
    rp.t = toTime(rp.axis, rp.p);
    frame(true);
  }
  function renderReplay() {
    const rp = live.replay;
    if (!rp) return;
    $("rpSlider").value = String(Math.round(rp.p));
    $("rpBands").style.setProperty("--done", `${(100 * rp.p / Math.max(1, rp.axis.total)).toFixed(3)}%`);
    const today = rp.days.findLastIndex((d) => d.p <= rp.p);
    if (!$("rpDay").hidden && $("rpDay") !== document.activeElement) $("rpDay").value = today >= 0 ? String(today) : "";
    $("rpTime").textContent = `${clock(rp.t)} · ${shortTime(rp.p, L())} / ${shortTime(rp.axis.total, L())}`;
    $("rpPlay").textContent = rp.playing ? "❚❚" : "▶";
    $("rpPlay").setAttribute("aria-label", tr(rp.playing ? "rpPause" : "rpPlay"));
    const at = rp.at;
    if (at) {
      const s = worldSpot(byId.get(at.zone), at.x, at.z, ctx.extOf(at.zone));
      ctx.drawReplayMark(s, rp.s.name);
      if (at.zone !== rp.zone) {
        rp.zone = at.zone;
        ctx.select(at.zone, { fly: false });
      }
      const card = ctx.card();
      if (card?.z.id === at.zone && at.floor != null) {
        const idx = card.floors.findIndex((f) => f.map === at.floor);
        if (idx >= 0 && idx !== card.shown) card.setFloor(idx);
      }
      if (rp.follow && s) ctx.centreAt(s.at[0], s.at[1]);
    }
    drawWorld();
    ctx.refreshAreas();
  }
  $("rpPlay").addEventListener("click", () => {
    const rp = live.replay;
    if (!rp) return;
    if (!rp.playing && rp.p >= rp.axis.total) {
      rp.p = 0;
      rp.t = toTime(rp.axis, 0);
    }
    rp.playing = !rp.playing;
    rp.last = performance.now();
    renderReplay();
  });
  $("rpSlider").addEventListener("input", (ev) => seek(Number(ev.target.value)));
  $("rpSlower").addEventListener("click", () => live.replay && setSpeed(stepSpeed(live.replay.speed, -1)));
  $("rpFaster").addEventListener("click", () => live.replay && setSpeed(stepSpeed(live.replay.speed, 1)));
  $("rpDay").addEventListener("change", (ev) => {
    const d = live.replay?.days[Number(ev.target.value)];
    if (ev.target.value !== "" && d) {
      live.replay.zone = null; // (select the day's area again even when it is the same)
      seek(d.p);
    }
    ev.target.blur();
  });
  // (2.68.0) keys while a replay runs: left / right skip by 10 s of watching at the speed (Shift: a minute), [ and ]
  // step the speed, Space plays or pauses. Taken before the map's own arrow keys (which pan it).
  window.addEventListener("keydown", (ev) => {
    const rp = live.replay;
    if (!rp || ev.ctrlKey || ev.metaKey || ev.altKey) return;
    const el = ev.target;
    if (/^(TEXTAREA|SELECT)$/.test(el.tagName) || el.isContentEditable) return;
    if (el.tagName === "INPUT" && !["range", "checkbox"].includes(el.type)) return;
    if (el.tagName === "INPUT" && el.type === "range" && el.id !== "rpSlider") return;
    let act = null;
    if (ev.key === "ArrowLeft" || ev.key === "ArrowRight") {
      const step = skipStep(rp.speed, ev.shiftKey) * (ev.key === "ArrowLeft" ? -1 : 1);
      act = () => seek(rp.p + step);
    } else if (ev.key === "[" || ev.key === "]") {
      act = () => setSpeed(stepSpeed(rp.speed, ev.key === "[" ? -1 : 1));
    } else if (ev.key === " " && el.tagName !== "BUTTON" && el.tagName !== "INPUT") {
      act = () => $("rpPlay").click();
    }
    if (!act) return;
    ev.preventDefault();
    ev.stopPropagation();
    act();
  }, true);
  $("rpFollow").addEventListener("change", (ev) => {
    if (live.replay) live.replay.follow = ev.target.checked;
  });
  mapEl.addEventListener("pointerdown", () => {
    if (live.replay?.follow) {
      live.replay.follow = false;
      $("rpFollow").checked = false;
    }
  });
  $("rpClose").addEventListener("click", () => stopReplay());
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && live.replay && !/^(INPUT|TEXTAREA|SELECT)$/.test(ev.target.tagName)) stopReplay();
  });

  renderSessions();
  return api;
}
