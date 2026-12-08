// The World map's travel history, when the World monitor serves the atlas: your travel lines (this session, today,
// 7 days or everything kept), where you were knocked out, the heatmap of where you go and stay (by time or visits),
// and the replay of a session (your dot moving with the NM pops, kills and knockouts of that time). Data from the
// monitor's /api/atlas/sessions, /trail and /heat; the maths is in live.js.
import { ringsToPath } from "./catalog.js";
import {
  API, eventLine, flatPoints, heatColor, heatOnMap, heatOnWorld, HEAT_RAMP, hoursText, polyPath, rangeOf, replayAt,
  shortTime, trailOnMap, trailOnWorld, worldSpot,
} from "./live.js";

const SVGNS = "http://www.w3.org/2000/svg";
const $ = (id) => document.getElementById(id);
const getJson = (url) => fetch(url, { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).catch(() => null);

export function setupHistory(ctx, live, opts, save) {
  const { viewer, mapEl, byId, tr, esc, nameOf } = ctx;
  const L = () => ctx.L();
  const hist = { sessions: [], kept: null, trail: null, heat: null, name: null, loadedAt: 0, heatAt: 0 };
  const api = {};

  // ---- layers on the world map: the heatmap under the lines between areas, the trail above the areas ----
  const heatG = document.createElementNS(SVGNS, "g");
  heatG.setAttribute("class", "live-heat");
  viewer.svg.insertBefore(heatG, viewer.svg.querySelector(":scope > g.links"));
  const trailG = document.createElementNS(SVGNS, "g");
  trailG.setAttribute("class", "live-trail");
  viewer.svg.append(trailG);
  const marks = document.createElement("div"); // knockouts, heat dots of marker areas, the replay's flashes
  marks.className = "live-layer live-hist";
  viewer.markers.append(marks);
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

  function drawWorld() {
    const rp = live.replay;
    // the heatmap
    let heat = "";
    let dots = "";
    if (opts.show.heat && hist.heat && !rp) {
      const w = heatOnWorld(hist.heat, byId, opts.heatMode);
      for (const a of w.areas) {
        const z = byId.get(a.zone);
        if (!z || !ctx.state.exps.has(z.exp)) continue;
        const c = heatColor(a.level);
        if (z.shape) heat += `<path class="ha" d="${ringsToPath(z.shape)}" fill="${c}"><title>${esc(nameOf(z))}</title></path>`;
        else if (z.at) dots += `<span class="live-heat-dot" data-left="${z.at[0]}" data-top="${z.at[1]}" data-lvl="${Math.round(a.level * 5)}" title="${esc(nameOf(z))}"><i class="hd-${Math.round(a.level * 5)}"></i></span>`;
      }
      for (const c of w.cells) heat += `<rect class="hc" x="${c.x}" y="${c.y}" width="${Math.max(c.w, 2)}" height="${Math.max(c.h, 2)}" fill="${heatColor(c.level)}"/>`;
    }
    heatG.innerHTML = heat;
    // the trail (or, in a replay, the session's whole line faint and the part played so far)
    let lines = "";
    const segs = rp ? rp.segs : opts.show.trail ? hist.trail?.segs : null;
    if (segs) {
      const t = trailOnWorld(segs, byId, ctx.extOf);
      lines += t.lines.map((l) => `<path class="tl${rp ? " faint" : ""}" d="${polyPath(l)}"/>`).join("");
      lines += t.jumps.map(([a, b]) => `<path class="tj${rp ? " faint" : ""}" d="${polyPath([a, b])}"/>`).join("");
    }
    if (rp) {
      const done = rp.pts.filter((p) => p[0] <= rp.t);
      const t = trailOnWorld([done], byId, ctx.extOf);
      lines += t.lines.map((l) => `<path class="tl now" d="${polyPath(l)}"/>`).join("");
      lines += t.jumps.map(([a, b]) => `<path class="tj now" d="${polyPath([a, b])}"/>`).join("");
    }
    trailG.innerHTML = lines;
    // knockouts
    const kos = rp ? rp.ko.filter((k) => k.t <= rp.t) : opts.show.deaths ? hist.trail?.ko || [] : [];
    for (const k of kos) {
      const s = worldSpot(byId.get(k.zone), k.x, k.z, ctx.extOf(k.zone));
      if (!s) continue;
      dots += `<span class="live-ko" data-left="${s.at[0]}" data-top="${s.at[1]}" title="${esc(tr("koTip", { when: clock(k.t), by: k.by || "?", lv: k.lvl ?? "?", a: byId.get(k.zone) ? nameOf(byId.get(k.zone)) : "" }))}"><i></i></span>`;
    }
    // the replay's flashes (NM events of the last few seconds of play time)
    if (rp) {
      for (const f of rp.flashes) dots += `<span class="rp-flash" data-ev="${esc(f.e)}" data-left="${f.at[0]}" data-top="${f.at[1]}"><i></i></span>`;
    }
    marks.innerHTML = dots;
    place(marks);
  }

  // ---- on an area's map (drawn under the players and NMs, live-ui.js drawArea) ----
  api.areaHtml = (zone, map) => {
    const rp = live.replay;
    let html = "";
    if (opts.show.heat && hist.heat && !rp) {
      for (const c of heatOnMap(hist.heat, zone, map, opts.heatMode)) {
        html += `<rect class="hm" x="${c.x}" y="${c.y}" width="${c.size}" height="${c.size}" fill="${heatColor(c.level)}"/>`;
      }
    }
    const segs = rp ? [rp.pts.filter((p) => p[0] <= rp.t)] : opts.show.trail ? hist.trail?.segs : null;
    if (segs) for (const l of trailOnMap(segs, zone, map)) if (l.length > 1) html += `<path class="tm" d="${polyPath(l)}"/>`;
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
      box.hidden = true;
      return;
    }
    const w = heatOnWorld(hist.heat, byId, opts.heatMode);
    const most = opts.heatMode === "visits" ? tr("heatVisits", { n: w.max }) : hoursText(w.max, L());
    box.innerHTML = `<span>${esc(tr("heatLess"))}</span>${HEAT_RAMP.map((c) => `<i data-c="${c}"></i>`).join("")}<span>${esc(tr("heatMore", { m: most }))}</span>`;
    for (const i of box.querySelectorAll("i[data-c]")) i.style.background = i.dataset.c;
    box.hidden = false;
  }
  function renderSessions() {
    const k = hist.kept;
    $("liveKept").textContent = k
      ? tr(k.play ? "keptText" : "keptNone", { h: hoursText(k.play, L()), since: k.first ? new Date(`${k.first}T00:00`).toLocaleDateString(L(), { year: "numeric", month: "short", day: "numeric" }) : "", max: hoursText(k.limit, L()) })
      : "";
    const rows = hist.sessions.slice(0, opts.moreSessions ? 40 : 8);
    $("liveSessions").innerHTML = rows.map((s, i) => {
      const areas = s.zones.length;
      const meta = [shortTime(s.play, L()), tr("sessAreas", { n: areas }), s.ko ? tr("sessKo", { n: s.ko }) : "", s.open ? tr("sessNow") : ""].filter(Boolean).join(" · ");
      const where = s.zones.slice(0, 3).map((z) => (byId.get(z) ? nameOf(byId.get(z)) : z)).join(", ");
      return `<li><div><b>${esc(clock(s.start))}</b><small>${esc(meta)}</small><small class="sess-where">${esc(where)}</small></div>
        <button type="button" class="pt-f" data-replay="${i}"${s.play < 10 ? " disabled" : ""}>${esc(tr("replay"))}</button></li>`;
    }).join("") || `<li class="empty">${esc(tr("sessNone"))}</li>`;
    $("liveMoreSessions").hidden = hist.sessions.length <= 8;
    $("liveMoreSessions").textContent = tr(opts.moreSessions ? "sessFewer" : "sessMore");
  }
  $("liveSessions").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-replay]");
    if (b) startReplay(hist.sessions[Number(b.dataset.replay)]);
  });
  $("liveMoreSessions").addEventListener("click", () => {
    opts.moreSessions = !opts.moreSessions;
    renderSessions();
  });
  for (const key of ["trail", "deaths", "heat"]) {
    const box = $(`liveShow_${key}`);
    box.checked = !!opts.show[key];
    box.addEventListener("change", () => {
      opts.show[key] = box.checked;
      save();
      load(true);
    });
  }
  $("liveRange").value = opts.range;
  $("liveRange").addEventListener("change", (ev) => {
    opts.range = ev.target.value;
    save();
    hist.trail = null;
    load(true);
  });
  for (const b of document.querySelectorAll("[data-heat]")) {
    b.setAttribute("aria-pressed", String(b.dataset.heat === opts.heatMode));
    b.addEventListener("click", () => {
      opts.heatMode = b.dataset.heat;
      save();
      for (const o of document.querySelectorAll("[data-heat]")) o.setAttribute("aria-pressed", String(o.dataset.heat === opts.heatMode));
      redraw();
    });
  }
  let clearArmed = 0;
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
    load(true);
  });

  // ---- loading: the sessions every minute, the trail and heatmap while shown ----
  let busy = false;
  async function load(force = false) {
    const name = live.me?.name || hist.name;
    if (!name || busy) return redraw();
    const now = Date.now() / 1000;
    if (!force && name === hist.name && now - hist.loadedAt < 30) return;
    busy = true;
    try {
      if (name !== hist.name) hist.trail = hist.heat = null;
      hist.name = name;
      const s = await getJson(`${API}/sessions?name=${encodeURIComponent(name)}`);
      if (s) {
        hist.sessions = s.sessions || [];
        hist.kept = s.kept;
      }
      if (opts.show.trail || opts.show.deaths) {
        const [a, b] = rangeOf(opts.range, hist.sessions, Math.floor(now));
        hist.trail = await getJson(`${API}/trail?name=${encodeURIComponent(name)}&from=${a}&to=${b}`);
      }
      if (opts.show.heat && (force || !hist.heat || now - hist.heatAt > 60)) {
        hist.heat = await getJson(`${API}/heat?name=${encodeURIComponent(name)}`);
        hist.heatAt = now;
      }
      hist.loadedAt = now;
    } finally {
      busy = false;
    }
    renderSessions();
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
    redraw();
    if (live.replay) renderReplay();
  };

  // ======== replay ========
  const bar = $("replayBar");
  async function startReplay(s) {
    if (!s || !hist.name) return;
    const tr0 = await getJson(`${API}/trail?name=${encodeURIComponent(hist.name)}&from=${s.start}&to=${s.end + 60}&events=1`);
    if (!tr0?.segs?.length) return;
    const pts = flatPoints(tr0.segs);
    stopReplay(true);
    live.replay = {
      s, segs: tr0.segs, pts, ko: tr0.ko || [], nm: (tr0.nm || []).filter((e) => e.e !== "despawn"),
      t: pts[0][0], start: pts[0][0], end: pts[pts.length - 1][0], speed: opts.rpSpeed || 60, playing: true,
      at: null, flashes: [], shown: 0, zone: null, follow: true, last: performance.now(),
    };
    mapEl.classList.add("replaying");
    bar.hidden = false;
    const slider = $("rpSlider");
    slider.min = String(live.replay.start);
    slider.max = String(live.replay.end);
    $("rpTitle").textContent = tr("rpTitle", { when: clock(s.start), d: shortTime(s.play, L()) });
    for (const b of bar.querySelectorAll("[data-speed]")) b.setAttribute("aria-pressed", String(Number(b.dataset.speed) === live.replay.speed));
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
      rp.t = Math.min(rp.end, rp.t + dt * rp.speed);
      if (rp.t >= rp.end) rp.playing = false;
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
  function renderReplay() {
    const rp = live.replay;
    if (!rp) return;
    $("rpSlider").value = String(Math.round(rp.t));
    $("rpTime").textContent = `${clock(rp.t)} · ${shortTime(rp.t - rp.start, L())} / ${shortTime(rp.end - rp.start, L())}`;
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
    if (!rp.playing && rp.t >= rp.end) rp.t = rp.start;
    rp.playing = !rp.playing;
    rp.last = performance.now();
    renderReplay();
  });
  $("rpSlider").addEventListener("input", (ev) => {
    const rp = live.replay;
    if (!rp) return;
    rp.t = Number(ev.target.value);
    frame(true);
  });
  for (const b of bar.querySelectorAll("[data-speed]")) {
    b.addEventListener("click", () => {
      if (!live.replay) return;
      live.replay.speed = opts.rpSpeed = Number(b.dataset.speed);
      save();
      for (const o of bar.querySelectorAll("[data-speed]")) o.setAttribute("aria-pressed", String(o === b));
    });
  }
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
