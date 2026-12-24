// The World map's live layers, drawn when the World monitor serves the atlas (/atlas/): you and the other real
// players on the world map and on the area maps, Find me and Follow, and the info card opening on your area and
// floor; the NMs that are up (moving where they stand, with their HP; the others can be hidden), their timers, the ones killed and by whom, and
// each NM card's history. The words and maths are in live.js; the data comes from the monitor's /api/atlas/ routes every few seconds.
import { setupHistory } from "./live-history.js";
import { WORDS } from "./i18n.js";
import { popLineHtml, popTipHtml } from "./items.js";
import { marksFor } from "./unlocks.js";
import { API, campsFrom, eventLine, heading, lastEvents, lastSeen, nmChip, nmKey, pickMe, RP_SPEEDS, servedByMonitor, shortTime, timeLeft, worldSpot } from "./live.js";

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

// (1.29.1) The first answer, asked for as the page starts (beside the map's own data, not after it); null on the
// public site.
export const askLive = () => (servedByMonitor(location.pathname) ? getJson(`${API}/live`) : null);

export async function setupLive(ctx) {
  if (!servedByMonitor(location.pathname)) return null;
  const first = await (ctx.first || askLive());
  if (!first || first.v !== 1) return null;
  const { viewer, mapEl, byId, state, tr, esc, nameOf } = ctx;
  const saved = loadLive();
  const opts = {
    me: typeof saved.me === "string" ? saved.me : null,
    follow: saved.follow === true,
    show: { me: true, players: true, nms: true, kills: true, camps: true, trail: true, deaths: true, beat: true, heat: false, ...(saved.show || {}) },
    range: ["session", "today", "week", "all"].includes(saved.range) ? saved.range : "session",
    heatMode: "time", // (2.68.0, user: "Remove visits on heatmap": by time only)
    rpSpeed: RP_SPEEDS.includes(saved.rpSpeed) ? saved.rpSpeed : 60,
    hist: ["today", "week", "all"].includes(saved.hist) ? saved.hist : "week",
    myLevel: saved.myLevel !== false,
    hideDown: saved.hideDown === true, // (1.27.0) only the NMs that are up keep their cards on the world map
  };
  delete opts.show.timers; // (1.27.0) the timers always show
  const save = () => {
    try {
      localStorage.setItem(SETTINGS_KEY, JSON.stringify(opts));
    } catch {
      // storage blocked: settings just won't persist
    }
  };
  const live = { data: null, at: 0, me: null, prev: new Map(), autoArea: ctx.hashArea == null, autoZone: null, opened: false,
    rows: new Map(), lastEv: {}, events: [], since: 0, kills: {}, history: null, nm: null };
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
      el.className = `live-mark${mine ? " me" : ""}${s.exact ? "" : " rough"}${s.marker ? " at-dot" : ""}${mine && found() ? " found" : ""}`;
      el.style.left = `${s.at[0]}px`;
      el.style.top = `${s.at[1]}px`;
      el.querySelector(".lm-name").textContent = mine ? p.name : `${p.name} · ${p.lvl}`;
      const h = heading(live.prev.get(p.name), p);
      const arrow = el.querySelector(".lm-arrow");
      arrow.hidden = h == null;
      if (h != null) arrow.style.setProperty("--h", `${h}deg`);
      el.title = `${p.name} · Lv${p.lvl} ${p.job || ""} · ${byId.get(p.zone) ? nameOf(byId.get(p.zone)) : p.area || ""}${p.grid ? ` (${p.grid})` : ""}`;
    }
    // (monitor 2.83.0) logged out: where you were last, a hollow mark with "last seen ... ago"
    const away = live.replay ? null : live.away;
    const s = away && opts.show.me ? spotOf(away) : null;
    if (s) {
      const key = `last:${away.name}`; // (no player name has a colon)
      seen.add(key);
      let el = marks.get(key);
      if (!el) {
        el = document.createElement("div");
        el.innerHTML = '<span class="lm-dot"></span><span class="lm-name"></span>';
        layer.append(el);
        marks.set(key, el);
      }
      const ago = shortTime(Date.now() / 1000 - away.seen, WORDS);
      el.className = `live-mark me away${s.exact ? "" : " rough"}${s.marker ? " at-dot" : ""}${found() ? " found" : ""}`;
      el.style.left = `${s.at[0]}px`;
      el.style.top = `${s.at[1]}px`;
      el.querySelector(".lm-name").textContent = tr("liveLastTag", { n: away.name, t: ago });
      el.title = lastText(away);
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
    let html = history ? history.areaHtml(zone, map) : "";
    for (const p of live.replay ? [] : live.data?.players || []) {
      const mine = live.me && p.name === live.me.name;
      if ((mine ? !opts.show.me : !opts.show.players) || p.zone !== zone || p.map !== map || !p.c) continue;
      html += `<g class="lp${mine ? " me" : ""}" transform="translate(${p.c[0]} ${p.c[1]})"><circle class="lp-ring" r="1.9"/><circle class="lp-dot" r="1"/><title>${esc(p.name)}${p.grid ? ` (${p.grid})` : ""}</title></g>`;
    }
    const away = live.replay ? null : live.away; // (monitor 2.83.0) logged out: where you were last
    if (away && opts.show.me && away.zone === zone && away.map === map && away.c) {
      html += `<g class="lp me away" transform="translate(${away.c[0]} ${away.c[1]})"><circle class="lp-ring" r="1.9"/><circle class="lp-dot" r="1"/><title>${esc(lastText(away))}</title></g>`;
    }
    if (!live.replay) {
      for (const r of live.data?.nms || []) {
        if (r.s !== "up" || r.zone !== zone || r.map !== map || !r.c) continue;
        html += `<g class="ln-up" transform="translate(${r.c[0]} ${r.c[1]})"><circle class="ln-ring" r="1.6"/><path class="ln-dot" d="M0 -1.15L1.15 0 0 1.15-1.15 0Z"/><title>${esc(r.name)}${r.hpp != null ? ` · ${r.hpp}%` : ""}</title></g>`;
      }
    }
    g.innerHTML = html;
    // (monitor 2.83.1) Find me's rings, in a group of their own; drawn again after the card's redraws, carried on
    // from where they were (a negative delay) instead of starting over
    const me = meOrLast();
    let ping = svg.querySelector(":scope > .lp-ping");
    if (!found() || !me || me.zone !== zone || me.map !== map || !me.c) {
      ping?.remove();
      return;
    }
    if (!ping) {
      ping = document.createElementNS(SVGNS, "g");
      ping.setAttribute("class", "lp-ping");
      ping.innerHTML = '<g class="lpp"><circle/><circle/><circle/><circle class="lpp-hold"/></g>';
      ping.style.setProperty("--pt", `${-(Date.now() - live.foundAt) / 1000}s`);
      svg.append(ping);
    }
    ping.setAttribute("transform", `translate(${me.c[0]} ${me.c[1]})`);
  };
  function refreshAreas() {
    for (const t of ctx.areaTargets()) api.drawArea(t.svg, t.zone, t.map);
  }

  // ---- you: follow, find, and the card on your area and floor ----
  // (monitor 2.83.0) you in the game, else where you were last seen
  const meOrLast = () => live.me || (live.replay ? null : live.away);
  function lastText(p) {
    const z = byId.get(p.zone);
    return tr("liveLast", { n: p.name, a: z ? nameOf(z) : p.area || "?", g: p.grid ? ` (${p.grid})` : "",
      t: shortTime(Date.now() / 1000 - p.seen, WORDS) });
  }
  function flyToMe(zoom = false) {
    const me = meOrLast();
    const s = me && spotOf(me);
    if (!s) return;
    const scale = zoom ? Math.max(viewer.view.s, 0.45) : viewer.view.s;
    ctx.flyToBox({ x: s.at[0], y: s.at[1], w: 0, h: 0 }, 0.6, scale);
  }
  // (monitor 2.83.1) Find me: rings close in on your spot (world map and area map) and your dot bounces a while,
  // so the mark stands out even when it is the faint "last seen" one
  const FOUND_MS = 4800;
  const found = () => Date.now() - (live.foundAt || 0) < FOUND_MS;
  let pingEl = null;
  let pingTimer = 0;
  function stopPing() {
    clearTimeout(pingTimer);
    pingEl?.remove();
    pingEl = null;
    live.foundAt = 0;
    for (const g of document.querySelectorAll(".lp-ping")) g.remove();
    drawPlayers();
  }
  function pingMe() {
    stopPing();
    const s = meOrLast() && spotOf(meOrLast());
    if (!s) return;
    live.foundAt = Date.now();
    pingEl = document.createElement("div");
    pingEl.className = `live-ping${s.marker ? " at-dot" : ""}`;
    pingEl.innerHTML = "<i></i><i></i><i></i><b></b>";
    pingEl.style.left = `${s.at[0]}px`;
    pingEl.style.top = `${s.at[1]}px`;
    layer.append(pingEl);
    pingTimer = setTimeout(stopPing, FOUND_MS);
    drawPlayers();
    refreshAreas();
  }
  function openMyArea() {
    const me = meOrLast();
    if (!me || !byId.has(me.zone)) return;
    if (state.selected !== me.zone) ctx.select(me.zone, { fly: false });
    live.autoZone = me.zone;
    const card = ctx.card();
    if (card?.z.id === me.zone && me.map != null) {
      const idx = card.floors.findIndex((f) => f.map === me.map);
      if (idx >= 0 && idx !== card.shown) card.setFloor(idx);
    }
  }
  // a spot opened from the World monitor: the card and the view stay on it, not on you
  api.leaveMe = () => {
    live.autoArea = false;
    live.opened = true;
    if (!opts.follow) return;
    opts.follow = false;
    $("liveFollow").checked = false;
    save();
  };
  mapEl.addEventListener("pointerdown", () => {
    if (!opts.follow) return;
    opts.follow = false;
    $("liveFollow").checked = false;
    save();
  });


  // ======== NMs: up, timers, killed (the big NMs' cards on the map), other NMs up, the NM log ========
  const lib = () => ctx.lib();
  const clock = (t) => {
    const d = new Date(t * 1000), today = new Date();
    const hm = d.toLocaleTimeString(WORDS, { hour: "2-digit", minute: "2-digit" });
    return d.toDateString() === today.toDateString() ? hm : `${d.toLocaleDateString(WORDS, { month: "short", day: "numeric" })} ${hm}`;
  };
  const whoText = (by, mine) => (mine ? tr("byYou") : by || "?");
  // (2.84.0, user 2026-12-22) your jobs at a kill or death, "WAR75/NIN37" (the monitor's jobsHtml in nms.js)
  const jobsHtml = (you) => {
    if (!you?.job) return "";
    const main = `${you.job}${you.lvl ?? ""}`;
    const text = you.sub ? `${main}/${you.sub}${you.slvl || ""}` : main;
    return ` <small class="nm-jobs${you.from === "trail" ? " guess" : ""}"${you.from === "trail" ? ` title="${esc(tr("jobsTrail"))}"` : ""}>${esc(text)}</small>`;
  };
  // an NM's state in words (its card's tooltip and the pinned card)
  function stateWords(row, now) {
    const chip = nmChip(row, live.at, now);
    if (!chip) return "";
    if (chip.key === "nmUp") return row.hpp != null ? tr("nmUpHp", { hp: row.hpp }) : tr("nmUp");
    return tr(chip.key, { t: chip.left != null ? shortTime(chip.left, WORDS) : "" });
  }
  function killOf(key, row, now) {
    const k = live.kills[key];
    const spawned = live.lastEv[key]?.spawn?.t || 0;
    const fresh = live.lastEv[key]?.death;
    const last = fresh && (!k || fresh.t >= k.t) ? { t: fresh.t, by: fresh.by, mine: !!fresh.mine } : k;
    return last && last.t > spawned && row?.s !== "up" && now - last.t < 86400 ? last : null;
  }
  const chipText = (chip, row) => {
    if (!chip) return "";
    // (1.31.0, the user chose option G) an NM that is up gets no chip: sonar rings at its spot and a live dot in its name
    if (chip.cls === "up") return "";
    if (chip.left != null && chip.left > 0) return shortTime(chip.left, WORDS);
    return tr(chip.key === "nmDue" ? "chipDue" : chip.key === "nmReady" ? "chipReady" : chip.key === "nmWaiting" || chip.key === "nmHours" ? "chipWait" : "chipDown");
  };
  function applyNms() {
    const L = lib();
    if (!L?.ok || !L.kpList) return;
    const now = Date.now() / 1000;
    for (const { p, el } of L.kpList()) {
      if (!L.isBig(p)) continue;
      const key = nmKey(p.zone, p.name), row = live.rows.get(key);
      const chip = nmChip(row, live.at, now);
      const killed = opts.show.kills ? killOf(key, row, now) : null;
      const up = !!chip && chip.cls === "up";
      el.classList.toggle("live-hide", opts.hideDown && !up);
      el.classList.toggle("live-up", up);
      el.classList.toggle("live-soon", chip?.cls === "soon");
      el.classList.toggle("live-killed", !!killed && !up);
      el.classList.toggle("live-quiet", !!chip && !["up", "soon", "ready"].includes(chip.cls)); // nothing to do there now
      let tag = el.querySelector(":scope > .kp-live");
      const text = chip && chip.cls !== "down" ? chipText(chip, row) : killed ? tr("chipKilled") : "";
      if (!text) tag?.remove();
      else {
        if (!tag) {
          tag = document.createElement("span");
          tag.className = "kp-live";
          el.append(tag);
        }
        tag.dataset.cls = killed && !up ? "killed" : chip.cls;
        tag.textContent = text;
      }
      const sonar = el.querySelector(":scope > .kp-sonar");
      if (up && !sonar) {
        const s = document.createElement("span");
        s.className = "kp-sonar";
        el.prepend(s);
      } else if (!up) sonar?.remove();
      // an NM up in an area fitted to the game stands where it is now
      const s = up && p.exact && row.x != null ? worldSpot(byId.get(p.zone), row.x, row.z, null) : null;
      if (s?.exact) {
        if (el.dataset.l0 == null) {
          el.dataset.l0 = el.style.left;
          el.dataset.t0 = el.style.top;
        }
        el.style.left = `${s.at[0]}px`;
        el.style.top = `${s.at[1]}px`;
      } else if (el.dataset.l0 != null) {
        el.style.left = el.dataset.l0;
        el.style.top = el.dataset.t0;
        delete el.dataset.l0;
        delete el.dataset.t0;
      }
    }
    L.edgeSoon?.();
  }
  // the other NMs that are up (not one of the big ones on the map): a red mark where each stands
  const nmLayer = document.createElement("div");
  nmLayer.className = "live-layer live-nms";
  viewer.markers.append(nmLayer);
  function drawOtherNms() {
    const L = lib();
    const big = new Set(L?.ok && L.kpList ? L.kpList().filter((k) => L.isBig(k.p)).map((k) => nmKey(k.p.zone, k.p.name)) : []);
    let html = "";
    if (opts.show.nms) {
      for (const r of live.data?.nms || []) {
        if (r.s !== "up" || r.x == null || big.has(nmKey(r.zone, r.name))) continue;
        const z = byId.get(r.zone);
        if (!z || !state.exps.has(z.exp)) continue;
        const s = worldSpot(z, r.x, r.z, ctx.extOf(r.zone));
        if (!s) continue;
        html += `<span class="live-nm${s.exact ? "" : " rough"}${s.marker ? " at-dot" : ""}" data-left="${s.at[0]}" data-top="${s.at[1]}" title="${esc(`${r.name} · ${nameOf(z)}${r.hpp != null ? ` · ${r.hpp}%` : ""}`)}"><i></i><b>${esc(r.name)}</b></span>`;
      }
    }
    nmLayer.innerHTML = html;
    for (const el of nmLayer.children) {
      el.style.left = `${el.dataset.left}px`;
      el.style.top = `${el.dataset.top}px`;
    }
  }
  // a big NM's tooltip on the map: what it is doing now
  api.kpTip = (p) => {
    const key = nmKey(p.zone, p.name), row = live.rows.get(key), now = Date.now() / 1000;
    const st = stateWords(row, now);
    const k = killOf(key, row, now) || live.kills[key];
    const kill = k ? tr("killedBy", { when: clock(k.t), by: whoText(k.by, k.mine) }) : "";
    return [st, kill].filter(Boolean).map((x) => `<span class="tip-line live-tip">${esc(x)}</span>`).join("");
  };
  // the pinned NM card: its state now, its last kill and its history (kills, drops, your deaths)
  async function fillNmCard() {
    const box = $("nmLive"), p = live.nm?.p;
    if (!box || !p) return;
    const key = nmKey(p.zone, p.name), row = live.rows.get(key), now = Date.now() / 1000;
    const st = stateWords(row, now) || tr("nmUnknown");
    const k = killOf(key, row, now) || live.kills[key];
    const h = live.nm.hist;
    const chip = nmChip(row, live.at, now);
    // (1.28.0) how it comes up with this server's rules, beside its state while it is not up
    const how = h?.how && chip?.cls !== "up" ? `<small class="nm-live-how">${esc(tr("nmHow", { x: h.how }))}</small>` : "";
    // (1.30.0) the items its ??? or NPC takes: pointing at one shows what it is and where to get it, a click opens its
    // BG-Wiki page (the hover box is library.js's #itemTip, through api.popTip)
    const popLine = popLineHtml(h?.pops, esc, ctx.L());
    const pop = popLine ? `<small class="nm-live-pop">${esc(tr("nmPop"))} ${popLine}</small>` : "";
    const since = opts.hist === "today" ? new Date().setHours(0, 0, 0, 0) / 1000 : opts.hist === "week" ? now - 7 * 86400 : 0;
    const list = (rows, line) => rows.filter((r) => r.t >= since).map(line).join("") || `<li class="empty">${esc(tr("hNone"))}</li>`;
    const icon = (id) => (id ? `<img class="ic" src="game/items/${id}.png" alt="" loading="lazy">` : "");
    box.innerHTML = `<p class="nm-live-state" data-cls="${esc(chip?.cls || "none")}"><span class="nm-live-row"><span class="nm-live-st">${esc(st)}</span>${how}</span>${pop}${k ? `<small>${esc(tr("killedBy", { when: clock(k.t), by: whoText(k.by, k.mine) }))}</small>` : ""}</p>
      ${h ? `<div class="nm-hist">
        <div class="seg seg-sm" role="group">${["today", "week", "all"].map((x) => `<button type="button" data-hist="${x}" aria-pressed="${opts.hist === x}">${esc(tr(`h_${x}`))}</button>`).join("")}</div>
        <p class="nm-hist-sum">${esc(tr("hSum", { k: h.kill_count, m: h.mine_count, d: h.drop_count, x: h.death_count }))}</p>
        <h4>${esc(tr("hKills"))}</h4><ul>${list(h.kills, (r) => `<li><span class="t">${esc(clock(r.t))}</span> ${esc(whoText(r.by, r.mine))}${jobsHtml(r.you)}</li>`)}</ul>
        <h4>${esc(tr("hDrops"))}</h4><ul>${list(h.drops, (r) => `<li><span class="t">${esc(clock(r.t))}</span> ${icon(r.item)}${esc(r.name)} <small>${esc(whoText(r.to, r.mine))}</small></li>`)}</ul>
        ${h.deaths.length ? `<h4>${esc(tr("hDeaths"))}</h4><ul>${list(h.deaths, (r) => `<li><span class="t">${esc(clock(r.t))}</span> ${esc(r.player)}${jobsHtml(r.you)}</li>`)}</ul>` : ""}
      </div>` : ""}`;
    box.hidden = false;
    nmTimer(row, now);
    for (const b of box.querySelectorAll("[data-hist]")) {
      b.addEventListener("click", () => {
        opts.hist = b.dataset.hist;
        save();
        fillNmCard();
      });
    }
    live.nm.place?.();
  }
  // (1.28.0) the countdown beside the NM's picture on its card, while a timer runs
  function nmTimer(row, now) {
    const t = $("nmTimer");
    if (!t) return;
    const chip = nmChip(row, live.at, now);
    const counting = !!chip && chip.left != null && chip.left > 0;
    t.hidden = !counting;
    if (!counting) return;
    t.textContent = shortTime(chip.left, WORDS);
    t.dataset.cls = chip.cls;
    t.title = tr(chip.key, { t: shortTime(chip.left, WORDS) });
  }
  // (1.30.0) the hover box of the open card's pop item number i (data-pi), or "" when it has none
  api.popTip = (i) => {
    const it = (live.nm?.hist?.pops || []).flatMap((p) => p.items || [])[i];
    return it ? popTipHtml(it, ctx.L(), esc) : "";
  };
  api.nmOpened = (p, place) => {
    const same = live.nm?.p === p;
    live.nm = { p, place, hist: same ? live.nm.hist : null };
    fillNmCard();
    if (same && live.nm.hist) return;
    getJson(`${API}/nm?zone=${p.zone}&name=${encodeURIComponent(p.name)}`).then((h) => {
      if (live.nm?.p !== p || !h) return;
      live.nm.hist = h;
      fillNmCard();
    });
  };
  // the NM log: the newest spawns, kills and drops
  function renderFeed() {
    const rows = live.events.filter((e) => e.e === "spawn" || e.e === "death" || e.e === "drop" || e.e === "slain").slice(-8).reverse();
    $("liveFeed").innerHTML = rows.map((e) => {
      const ln = eventLine({ ...e, itemName: e.item });
      return ln ? `<li data-ev="${esc(e.e)}"><span class="t">${esc(clock(e.t))}</span> ${esc(tr(ln.key, ln.vars))}</li>` : "";
    }).join("") || `<li class="empty">${esc(tr("feedNone"))}</li>`;
  }
  async function refreshKills(stamp) {
    if (stamp === live.history && live.history != null) return;
    live.history = stamp;
    const k = await getJson(`${API}/kills`);
    if (k) {
      live.kills = k;
      applyNms();
    }
  }
  setInterval(() => {
    applyNms();
    if (live.nm && !$("nmCard").hidden) {
      const row = live.rows.get(nmKey(live.nm.p.zone, live.nm.p.name)), now = Date.now() / 1000;
      const st = $("nmLive")?.querySelector(".nm-live-st");
      if (st) st.textContent = stateWords(row, now) || tr("nmUnknown");
      nmTimer(row, now);
    }
  }, 1000);


  // ======== where to camp for your level (the hunting ranks at your level, how far each is, the way there) ========
  const campLayer = document.createElement("div");
  campLayer.className = "live-layer live-camps";
  viewer.markers.append(campLayer);
  let camps = [];
  function useMyLevel() {
    const L = lib();
    if (!opts.myLevel || !live.me?.lvl || !L?.ok || !L.setHuntLevel) return;
    L.setHuntLevel(live.me.lvl);
  }
  function renderCamps() {
    const L = lib();
    const box = $("liveCamps");
    if (!L?.ok || !L.huntTop) {
      box.innerHTML = "";
      campLayer.innerHTML = "";
      return;
    }
    const here = live.me?.zone;
    camps = campsFrom(L.huntTop(), here, ctx.route, 5);
    const lvl = state.hunt ? (state.hunt.lo === state.hunt.hi ? `${state.hunt.lo}` : `${state.hunt.lo}-${state.hunt.hi}`) : "";
    $("liveCampLv").textContent = tr("campFor", { lv: lvl });
    box.innerHTML = camps.map((c) => {
      const z = byId.get(c.zone);
      if (!z) return "";
      const away = c.zone === here ? tr("campHere") : c.hops === 1 ? tr("campAway1") : c.hops != null ? tr("campAway", { n: c.hops }) : tr("campNoWay");
      const prey = (c.prey || []).slice(0, 2).map((m) => m.name).join(", ");
      const canRoute = here != null && c.zone !== here && c.hops != null;
      return `<li><span class="camp-n">${c.n}</span><div><button type="button" class="link-btn" data-camp-go="${c.zone}">${esc(nameOf(z))}</button>
        <small>${esc([away, prey].filter(Boolean).join(" · "))}</small></div>
        ${canRoute ? `<button type="button" class="pt-f camp-route" data-camp-route="${c.zone}">${esc(tr("campRoute"))}</button>` : ""}</li>`;
    }).join("") || `<li class="empty">${esc(tr("huntNone"))}</li>`;
    let html = "";
    if (opts.show.camps) {
      for (const c of camps) {
        const z = byId.get(c.zone);
        if (!z?.at) continue;
        html += `<span class="live-camp" data-left="${z.at[0]}" data-top="${z.at[1]}" title="${esc(`${c.n}. ${nameOf(z)}`)}">${c.n}</span>`;
      }
    }
    campLayer.innerHTML = html;
    for (const el of campLayer.children) {
      el.style.left = `${el.dataset.left}px`;
      el.style.top = `${el.dataset.top}px`;
    }
  }
  api.campsChanged = () => renderCamps();
  $("liveCamps").addEventListener("click", (ev) => {
    const go = ev.target.closest("[data-camp-go]");
    if (go) {
      live.autoArea = false;
      ctx.select(Number(go.dataset.campGo));
      return;
    }
    const to = ev.target.closest("[data-camp-route]");
    if (to && live.me) {
      live.autoArea = false;
      ctx.select(live.me.zone, { fly: false });
      ctx.setRoute(live.me.zone, Number(to.dataset.campRoute));
    }
  });
  // (1.27.0) the info card's "Route there": the way from where you are now to the area opened, as the camps give it
  function fillRouteMe() {
    const b = $("routeMe"), z = ctx.card()?.z;
    if (!b || !z) return;
    const me = live.replay ? null : live.me;
    const steps = me && me.zone !== z.id && byId.has(me.zone) ? ctx.route(me.zone, z.id) : null;
    b.hidden = !steps || steps.length < 2;
    if (!b.hidden) b.title = tr("routeMeTip", { a: nameOf(byId.get(me.zone)) });
  }
  api.infoOpened = () => fillRouteMe();
  $("infoBody").addEventListener("click", (ev) => {
    const z = ctx.card()?.z;
    if (!ev.target.closest("#routeMe") || !live.me || !z) return;
    live.autoArea = false;
    ctx.select(live.me.zone, { fly: false });
    ctx.setRoute(live.me.zone, z.id);
  });
  $("liveMyLevel").checked = opts.myLevel;
  $("liveMyLevel").addEventListener("change", (ev) => {
    opts.myLevel = ev.target.checked;
    save();
    useMyLevel();
    renderCamps();
  });

  // ======== the travel history: lines, knockouts, heatmap, replay (live-history.js) ========
  const replayMark = document.createElement("div");
  replayMark.className = "live-mark me replay";
  replayMark.innerHTML = '<span class="lm-dot"></span><span class="lm-name"></span>';
  layer.append(replayMark);
  const history = setupHistory({
    ...ctx, refreshAreas,
    drawReplayMark: (s, name) => {
      replayMark.hidden = !s;
      if (!s) return;
      replayMark.classList.toggle("at-dot", !!s.marker);
      replayMark.style.left = `${s.at[0]}px`;
      replayMark.style.top = `${s.at[1]}px`;
      replayMark.querySelector(".lm-name").textContent = name;
    },
    backToLive: () => {
      replayMark.hidden = true;
      if (live.data) update(live.data);
      if (live.autoArea) openMyArea();
    },
  }, live, opts, save);
  replayMark.hidden = true;

  // ---- the panel's Live section ----
  ctx.liveTabs?.();
  if (window.top !== window) $("liveBack").hidden = true; // (inside the World monitor's tab: its tabs are just above)
  $("liveFind").addEventListener("click", () => {
    live.autoArea = true;
    openMyArea();
    flyToMe(true);
    pingMe();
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
  $("liveHideDown").checked = opts.hideDown;
  $("liveHideDown").addEventListener("change", (ev) => {
    opts.hideDown = ev.target.checked;
    save();
    applyNms();
    lib()?.declutterSoon?.();
  });
  for (const key of ["me", "players", "nms", "kills", "camps"]) {
    const box = $(`liveShow_${key}`);
    box.checked = opts.show[key] !== false;
    box.addEventListener("change", () => {
      opts.show[key] = box.checked;
      save();
      drawPlayers();
      drawOtherNms();
      applyNms();
      renderCamps();
      refreshAreas();
    });
  }

  function statusText(d) {
    const me = live.me;
    const last = live.away ? ` ${lastText(live.away)}` : ""; // (monitor 2.83.0)
    if (d.server_up === false) return tr("liveStopped") + last;
    if (!d.live?.ok) return tr("liveNotIn") + last;
    if (!me) return tr("liveNoOne") + last;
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
    $("liveFind").disabled = !meOrLast();
  }

  // ---- every few seconds ----
  function update(d) {
    if (!d) return;
    const before = live.me;
    for (const p of live.data?.players || []) live.prev.set(p.name, p);
    live.data = d;
    live.at = Date.now() / 1000;
    live.rows = new Map((d.nms || []).map((r) => [nmKey(r.zone, r.name), r]));
    if (d.events?.length) {
      const fresh = d.events.filter((e) => e.t > live.since);
      live.events = [...live.events, ...fresh].slice(-200);
      live.since = Math.max(live.since, ...d.events.map((e) => e.t));
      live.lastEv = lastEvents(live.events);
    }
    refreshKills(d.history);
    live.me = pickMe(d.players, opts.me, d.recent);
    const wasAway = live.away;
    live.away = lastSeen(d.players, d.last, opts.me, d.recent); // (monitor 2.83.0) logged out: where you were last
    if (live.me && !opts.me) {
      opts.me = live.me.name;
      save();
    }
    ctx.meZone?.(d.live?.ok && live.me && byId.has(live.me.zone) ? live.me.zone : null); // (2.55.0) the Areas list marks it
    const mine = live.me || live.away;
    ctx.unlocks?.(marksFor(d.teleports, mine?.name)); // (2.100.0)
    // (2.98.0) where you are and what gets you about, for the suggested routes
    ctx.travel?.({ me: mine, away: !live.me, can: d.travel?.[mine?.name] || null });
    drawPlayers();
    drawOtherNms();
    applyNms();
    renderFeed();
    renderPanel();
    if (live.me?.lvl !== before?.lvl || live.me?.zone !== before?.zone || !camps.length) {
      useMyLevel();
      renderCamps();
    }
    if (live.nm && !$("nmCard").hidden) fillNmCard();
    fillRouteMe();
    history?.tick();
    // (monitor 2.83.0) logged out at the first look: the card opens on where you were last, once
    if (!live.me && live.away && !live.replay && !live.opened && live.autoArea) {
      live.opened = true;
      openMyArea();
      flyToMe(true);
    } else if (!live.me && live.away && wasAway && live.autoArea && state.selected !== live.autoZone) {
      live.autoArea = false;
    }
    const me = live.me;
    if (me && !live.replay) {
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
  // (1.24.0) in the World monitor's World map tab the page is a frame: it asks nothing while another tab is shown
  const frameHidden = () => {
    try {
      return !!window.frameElement && window.frameElement.offsetParent === null;
    } catch {
      return false;
    }
  };
  async function poll() {
    if (!frameHidden()) {
      const d = await getJson(`${API}/live?since=${live.since}`);
      if (d) update(d);
    }
    setTimeout(poll, POLL_MS);
  }

  api.applyLanguage = () => {
    history.applyLanguage();
    renderCamps();
    renderPanel();
    drawPlayers();
    renderFeed();
    applyNms();
  };
  // (2.62.0) the trophies of the NMs you beat: their hover box (app.js shows it) and their badges' declutter
  api.beatTipAt = (target) => history.tipAt(target);
  api.declutterSoon = () => history.declutterSoon();
  update(first);
  setTimeout(poll, POLL_MS);
  return api;
}
