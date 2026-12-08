// The World map's live layers, drawn when the World monitor serves the atlas (/atlas/): you and the other real
// players on the world map and on the area maps, Find me and Follow, and the info card opening on your area and
// floor. The words and maths are in live.js; the data comes from the monitor's /api/atlas/ routes every few seconds.
import { API, heading, pickMe, servedByMonitor, worldSpot } from "./live.js";

const SETTINGS_KEY = "vanadiel-map:live:v1";
const POLL_MS = 5000;
const $ = (id) => document.getElementById(id);

function loadLive() {
  try {
    return JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}") || {};
  } catch {
    return {};
  }
}

const getJson = (url) => fetch(url, { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).catch(() => null);

export async function setupLive(ctx) {
  if (!servedByMonitor(location.pathname)) return null;
  const first = await getJson(`${API}/live`);
  if (!first || first.v !== 1) return null;
  const { viewer, mapEl, byId, state, tr, esc, nameOf } = ctx;
  const saved = loadLive();
  const opts = {
    me: typeof saved.me === "string" ? saved.me : null,
    follow: saved.follow === true,
    show: { me: true, players: true, ...(saved.show || {}) },
  };
  const save = () => {
    try {
      localStorage.setItem(SETTINGS_KEY, JSON.stringify(opts));
    } catch {
      // storage blocked: settings just won't persist
    }
  };
  const live = { data: null, at: 0, me: null, prev: new Map(), autoArea: ctx.hashArea == null, autoZone: null, opened: false };
  const api = { ok: true, live };

  // ---- the layer on the world map: one mark per real player (yours with a heading arrow and your name) ----
  const layer = document.createElement("div");
  layer.className = "live-layer";
  viewer.markers.append(layer);
  const marks = new Map(); // name -> element

  function spotOf(p) {
    return worldSpot(byId.get(p.zone), p.x, p.z, ctx.extOf(p.zone));
  }
  function drawPlayers() {
    const players = live.data?.players || [];
    const seen = new Set();
    for (const p of players) {
      const mine = live.me && p.name === live.me.name;
      if (mine ? !opts.show.me : !opts.show.players) continue;
      const s = spotOf(p);
      if (!s) continue;
      seen.add(p.name);
      let el = marks.get(p.name);
      if (!el) {
        el = document.createElement("div");
        el.innerHTML = '<span class="lm-arrow"></span><span class="lm-dot"></span><span class="lm-name"></span>';
        layer.append(el);
        marks.set(p.name, el);
      }
      el.className = `live-mark${mine ? " me" : ""}${s.exact ? "" : " rough"}`;
      el.style.left = `${s.at[0]}px`;
      el.style.top = `${s.at[1]}px`;
      el.querySelector(".lm-name").textContent = mine ? p.name : `${p.name} · ${p.lvl}`;
      const h = heading(live.prev.get(p.name), p);
      const arrow = el.querySelector(".lm-arrow");
      arrow.hidden = h == null;
      if (h != null) arrow.style.setProperty("--h", `${h}deg`);
      el.title = `${p.name} · Lv${p.lvl} ${p.job || ""} · ${byId.get(p.zone) ? nameOf(byId.get(p.zone)) : p.area || ""}${p.grid ? ` (${p.grid})` : ""}`;
    }
    for (const [name, el] of marks) {
      if (!seen.has(name)) {
        el.remove();
        marks.delete(name);
      }
    }
  }

  // ---- the area maps (the info card's and the large one): the players standing on the floor shown ----
  const SVGNS = "http://www.w3.org/2000/svg";
  api.drawArea = (svg, zone, map) => {
    if (!svg) return;
    let g = svg.querySelector(":scope > .live-pts");
    if (!g) {
      g = document.createElementNS(SVGNS, "g");
      g.setAttribute("class", "live-pts");
      svg.append(g);
    }
    if (!svg.style.getPropertyValue("--u")) {
      const w = svg.getBoundingClientRect().width;
      if (w) svg.style.setProperty("--u", String(512 / w));
    }
    let html = "";
    for (const p of live.data?.players || []) {
      const mine = live.me && p.name === live.me.name;
      if ((mine ? !opts.show.me : !opts.show.players) || p.zone !== zone || p.map !== map || !p.c) continue;
      html += `<g class="lp${mine ? " me" : ""}" transform="translate(${p.c[0]} ${p.c[1]})"><circle class="lp-ring" r="1.9"/><circle class="lp-dot" r="1"/><title>${esc(p.name)}${p.grid ? ` (${p.grid})` : ""}</title></g>`;
    }
    g.innerHTML = html;
  };
  function refreshAreas() {
    for (const t of ctx.areaTargets()) api.drawArea(t.svg, t.zone, t.map);
  }

  // ---- you: follow, find, and the card on your area and floor ----
  function flyToMe(zoom = false) {
    const s = live.me && spotOf(live.me);
    if (!s) return;
    const scale = zoom ? Math.max(viewer.view.s, 0.45) : viewer.view.s;
    ctx.flyToBox({ x: s.at[0], y: s.at[1], w: 0, h: 0 }, 0.6, scale);
  }
  function openMyArea() {
    const me = live.me;
    if (!me || !byId.has(me.zone)) return;
    if (state.selected !== me.zone) ctx.select(me.zone, { fly: false });
    live.autoZone = me.zone;
    const card = ctx.card();
    if (card?.z.id === me.zone && me.map != null) {
      const idx = card.floors.findIndex((f) => f.map === me.map);
      if (idx >= 0 && idx !== card.shown) card.setFloor(idx);
    }
  }
  mapEl.addEventListener("pointerdown", () => {
    if (!opts.follow) return;
    opts.follow = false;
    $("liveFollow").checked = false;
    save();
  });

  // ---- the panel's Live section ----
  $("liveBox").hidden = false;
  $("liveFind").addEventListener("click", () => {
    live.autoArea = true;
    openMyArea();
    flyToMe(true);
  });
  $("liveFollow").checked = opts.follow;
  $("liveFollow").addEventListener("change", (ev) => {
    opts.follow = ev.target.checked;
    save();
    if (opts.follow) flyToMe(true);
  });
  $("liveWho").addEventListener("change", (ev) => {
    opts.me = ev.target.value;
    save();
    update(live.data);
  });
  for (const key of ["me", "players"]) {
    const box = $(`liveShow_${key}`);
    box.checked = opts.show[key] !== false;
    box.addEventListener("change", () => {
      opts.show[key] = box.checked;
      save();
      drawPlayers();
      refreshAreas();
    });
  }

  function statusText(d) {
    const me = live.me;
    if (d.server_up === false) return tr("liveStopped");
    if (!d.live?.ok) return tr("liveNotIn");
    if (!me) return tr("liveNoOne");
    const z = byId.get(me.zone);
    return tr("liveYou", { n: me.name, lv: me.lvl, job: me.job || "", a: z ? nameOf(z) : me.area || "?", g: me.grid ? ` (${me.grid})` : "" });
  }
  function recordText(d) {
    const f = d.features?.player_trail;
    if (f && !f.on) return tr("liveNoTrail");
    if (d.addon?.pending) return tr("livePending");
    return tr("liveRecording");
  }
  function renderPanel() {
    const d = live.data;
    if (!d) return;
    $("liveStatus").textContent = statusText(d);
    $("liveRecord").textContent = recordText(d);
    $("liveDot").className = `live-dot${d.live?.ok ? " on" : ""}`;
    const players = d.players || [];
    const who = $("liveWho");
    who.hidden = players.length < 2;
    if (players.length > 1) {
      who.innerHTML = players.map((p) => `<option value="${esc(p.name)}"${live.me?.name === p.name ? " selected" : ""}>${esc(p.name)}</option>`).join("");
    }
    $("liveFind").disabled = !live.me;
  }

  // ---- every few seconds ----
  function update(d) {
    if (!d) return;
    const before = live.me;
    for (const p of live.data?.players || []) live.prev.set(p.name, p);
    live.data = d;
    live.at = Date.now() / 1000;
    live.me = pickMe(d.players, opts.me, d.recent);
    if (live.me && !opts.me) {
      opts.me = live.me.name;
      save();
    }
    drawPlayers();
    renderPanel();
    const me = live.me;
    if (me) {
      // the card opens on your area once, then follows you from area to area while it still shows where you were
      if (!live.opened && live.autoArea) {
        live.opened = true;
        openMyArea();
        flyToMe(true);
      } else if (live.autoArea && state.selected !== live.autoZone) {
        live.autoArea = false; // another area picked by hand, or the card closed
      } else if (live.autoArea && (me.zone !== before?.zone || me.map !== before?.map)) {
        openMyArea();
      }
      if (opts.follow && (me.x !== before?.x || me.z !== before?.z || me.zone !== before?.zone)) flyToMe(false);
    }
    refreshAreas();
  }
  async function poll() {
    const d = await getJson(`${API}/live`);
    if (d) update(d);
    setTimeout(poll, POLL_MS);
  }

  api.applyLanguage = () => {
    renderPanel();
    drawPlayers();
  };
  update(first);
  setTimeout(poll, POLL_MS);
  return api;
}
