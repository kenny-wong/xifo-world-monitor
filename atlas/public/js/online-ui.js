// The Players page and the marks of the other people who play and share (monitor 2.91.0). Nothing is sent or received
// until sharing is turned on here; the monitor (world_monitor_online.py) does the syncs, this page only asks the
// monitor on this PC. The sums are in online.js.
import { WORDS } from "./i18n.js";
import { shortTime, worldSpot } from "./live.js";
import { DOING, JOBS, ageOf, codeOf, countPlayers, doingOf, fanOut, isStale, jobText, listPlayers, present, regionCounts } from "./online.js";
import { bbox } from "./catalog.js";
import { declutter } from "./labels.js";
import { worldToScreen, zoomBand } from "./view.js";

const SETTINGS_KEY = "vanadiel-map:online:v1";
const API = "/api/online";
const POLL_MS = 5000;
const $ = (id) => document.getElementById(id);

export function setupOnline(ctx) {
  const { viewer, mapEl, byId, tr, esc, nameOf } = ctx;
  let saved = {};
  try {
    saved = JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}") || {};
  } catch {
    // storage blocked: the defaults
  }
  const opts = {
    show: saved.show !== false,
    bots: saved.bots === true,
    hide: new Set((Array.isArray(saved.hide) ? saved.hide : []).filter((d) => DOING.includes(d))),
    icons: typeof saved.icons === "string" ? saved.icons : null,
    sort: ["lv", "name", "area", "age"].includes(saved.sort) ? saved.sort : "lv",
  };
  const save = () => {
    try {
      localStorage.setItem(SETTINGS_KEY, JSON.stringify({ ...opts, hide: [...opts.hide] }));
    } catch {
      // storage blocked: settings just won't persist
    }
  };
  let data = null, bots = [], sel = null, fail = "", nextAt = 0;
  const now = () => Date.now() / 1000;
  const time = (s) => shortTime(s, WORDS);

  // ---- names, icons ----
  const nameOfPlayer = (r) => r.name || tr("onAnonName", { c: codeOf(r) });
  const areaOf = (r) => (byId.get(r.zone) ? nameOf(byId.get(r.zone)) : "?");
  const iconSet = () => (data?.icons?.includes(opts.icons) || opts.icons === "simple" ? opts.icons : data?.icons?.[0] || "simple");
  function iconHtml(job, doing = "", cls = "") {
    const set = iconSet();
    const img = !JOBS.includes(job) ? "" : set === "simple" ? `<svg viewBox="-12 -12 24 24" aria-hidden="true"><use href="img/jobs.svg#j-${job}" x="-12" y="-12" width="24" height="24"/></svg>`
      : `<img src="${API}/job?set=${set}&job=${job}" alt="" draggable="false">`;
    return `<span class="on-ico${set === "Classic" ? " px" : ""}${cls}"${doing ? ` data-do="${doing}"` : ""}>${img}</span>`;
  }
  const shown = () => (data?.share ? present(data.players, now()) : []);
  const onMap = () => (opts.show ? shown().filter((r) => !opts.hide.has(doingOf(r))) : []);

  // ---- the world map ----
  const layer = document.createElement("div");
  layer.className = "live-layer live-online";
  viewer.markers.append(layer);
  const marks = new Map(); // key -> element
  const drawn = new WeakMap(); // element -> its contents
  const spotOf = (r) => worldSpot(byId.get(r.zone), r.x, r.z, ctx.extOf(r.zone));
  function put(key, cls, at, html, title, seen) {
    seen.add(key);
    let el = marks.get(key);
    if (!el) {
      el = document.createElement("div");
      marks.set(key, el);
      layer.append(el);
    }
    if (el.className.replace(" named", "") !== cls) el.className = cls;
    if (drawn.get(el) !== html) { // (an icon drawn anew every few seconds would flicker)
      drawn.set(el, html);
      el.innerHTML = html;
    }
    el.style.left = `${at[0]}px`;
    el.style.top = `${at[1]}px`;
    el.title = title;
    return el;
  }
  function drawMarks() {
    const seen = new Set(), t = now();
    const spots = onMap().map((r) => ({ r, s: spotOf(r) })).filter((x) => x.s)
      .map(({ r, s }) => ({ r, at: s.at, region: byId.get(r.zone).region || areaOf(r) }));
    const offs = fanOut(spots);
    for (const { r, at } of spots) {
      const el = put(`p:${r.id}`, `on-mark${isStale(r, t) ? " stale" : ""}${r.id === sel ? " sel" : ""}`, at,
        `${iconHtml(r.job, doingOf(r))}<span class="on-name">${esc(nameOfPlayer(r))}</span>`,
        `${nameOfPlayer(r)} · ${jobText(r)} · ${tr(`act_${doingOf(r)}`)} · ${areaOf(r)} · ${tr("onAgo", { t: time(ageOf(r, t)) })}`, seen);
      const [dx, dy] = offs.get(r.id) || [0, 0];
      el.style.setProperty("--dx", `${dx}px`);
      el.style.setProperty("--dy", `${dy}px`);
      el.dataset.player = r.id;
    }
    for (const g of regionCounts(spots)) {
      const areas = countPlayers(g.spots.map((s) => s.r)).areas;
      const el = put(`r:${g.region}`, "on-count", g.at, `<b>${g.n}</b>`,
        `${g.n === 1 ? tr("onRegion1") : tr("onRegion", { n: g.n })}\n${areas.slice(0, 6).map(([z, n]) => `${byId.get(z) ? nameOf(byId.get(z)) : "?"} ${n}`).join("\n")}\n${tr("onZoom")}`, seen);
      el.dataset.region = g.region;
    }
    for (const b of opts.bots ? bots : []) {
      const s = spotOf(b);
      if (s) put(`b:${b.id}`, "on-mark bot", s.at, iconHtml(b.job), `${b.name} · ${jobText(b)} · ${tr("onBot")}`, seen);
    }
    for (const [key, el] of marks) {
      if (seen.has(key)) continue;
      el.remove();
      marks.delete(key);
    }
    declutterSoon();
  }
  // zoomed in, the name tags that have room show (the picked player's first); the others show when pointed at
  let raf = 0;
  function declutterSoon() {
    if (raf || !data?.share) return;
    raf = requestAnimationFrame(() => {
      raf = 0;
      if (zoomBand(viewer.view.s) !== "near") return;
      const items = [], tags = [];
      for (const el of marks.values()) {
        const id = el.dataset.player;
        if (!id) continue;
        const p = worldToScreen(viewer.view, parseFloat(el.style.left), parseFloat(el.style.top));
        const x = p.x + (parseFloat(el.style.getPropertyValue("--dx")) || 0), y = p.y + (parseFloat(el.style.getPropertyValue("--dy")) || 0);
        if (x < -80 || y < -40 || x > viewer.screen.w + 80 || y > viewer.screen.h + 40) continue;
        const w = el.querySelector(".on-name").textContent.length * 7.2 + 14;
        items.push({ key: `i:${id}`, x: x - 13, y: y - 13, w: 26, h: 26, prio: 1000 }); // (a tag never covers an icon)
        tags.push({ el, key: `t:${id}`, x: x - w / 2, y: y + 14, w, h: 17, prio: id === sel ? 999 : 1 });
      }
      const free = declutter(tags.filter((t) => t.prio > 1 || !items.some((i) => t.x < i.x + i.w && i.x < t.x + t.w && t.y < i.y + i.h && i.y < t.y + t.h)));
      for (const t of tags) t.el.classList.toggle("named", free.has(t.key));
    });
  }
  function pick(id, fly) {
    sel = id;
    const r = shown().find((x) => x.id === id), s = r && spotOf(r);
    if (fly && s) ctx.flyToBox({ x: s.at[0], y: s.at[1], w: 0, h: 0 }, 0.6, Math.max(viewer.view.s, 0.45));
    drawMarks();
    ctx.refreshAreas();
    drawCard();
    drawList();
  }

  // ---- the area maps: everyone on the floor shown ----
  function areaHtml(zone, map) {
    const t = now(), set = iconSet();
    return onMap().filter((r) => r.zone === zone && r.map === map && r.c).map((r) => {
      const icon = set === "simple" ? `<use href="img/jobs.svg#j-${r.job}" x="-2" y="-2" width="4" height="4"/>`
        : `<image href="${API}/job?set=${set}&amp;job=${r.job}" x="-2" y="-2" width="4" height="4"/>`;
      return `<g class="lo${isStale(r, t) ? " stale" : ""}${r.id === sel ? " sel" : ""}" transform="translate(${r.c[0]} ${r.c[1]})"><g><circle class="lo-bg" r="2.5"/>${icon}<circle class="lo-do" data-do="${doingOf(r)}" cx="1.7" cy="1.7" r=".9"/></g><title>${esc(`${nameOfPlayer(r)} · ${jobText(r)} · ${tr(`act_${doingOf(r)}`)}`)}</title></g>`;
    }).join("");
  }

  // ---- the page ----
  const bar = (n, max) => `<span class="on-bar"><i data-w="${Math.round((n / Math.max(1, max)) * 100)}"></i></span>`;
  function drawState() {
    const d = data, el = $("onState");
    const line = fail ? tr("onSaveFail", { x: fail }) : {
      none: tr("onNone"), out: tr("onOutState"), wait: tr("onWait"), limit: tr("onLimit", { t: time(d.next) }),
      error: tr("onError", { t: time(d.next) }), refused: tr("onRefused"), off: "",
      ok: tr("onOk", { t: time(now() - d.last), n: time(Math.max(0, nextAt - now())) }) + (d.pace > d.every ? ` ${tr("onSlow", { n: time(d.pace) })}` : ""),
    }[d.state] || "";
    el.hidden = !line;
    el.textContent = line;
    el.dataset.s = fail ? "error" : d.state;
  }
  function drawSettings() {
    const d = data;
    for (const b of $("onShare").children) {
      b.setAttribute("aria-pressed", String((b.dataset.share === "on") === d.share));
      b.disabled = d.state === "none" && b.dataset.share === "on";
    }
    $("onHint").textContent = tr(d.share ? "onHintOn" : "onHintOff");
    const input = $("onName");
    if (document.activeElement !== input) input.value = d.name || d.char || "";
    input.disabled = d.anon;
    $("onNameNote").textContent = d.anon ? tr("tip_onAnon") : d.name ? tr("onNameOwn", { n: d.char || "-" }) : tr("onNameChar");
    $("onAnon").checked = d.anon;
    for (const b of $("onEvery").children) b.setAttribute("aria-pressed", String(Number(b.dataset.every) === d.every));
    $("onSends").textContent = d.sends ? `${d.share ? "" : `${tr("onSendsOff")}\n`}${JSON.stringify(d.sends, null, 1).replace(/\[\s+([^\]]+?)\s+\]/g, (m, x) => `[${x.replace(/\s+/g, " ")}]`)}` : tr("onSendsNone");
    const sets = [...(d.icons || []), "simple"];
    $("onIconRow").hidden = sets.length < 2;
    $("onIcons").innerHTML = sets.map((x) => `<option value="${x}"${x === iconSet() ? " selected" : ""}>${x === "simple" ? esc(tr("onIconSimple")) : `XIUI ${x}`}</option>`).join("");
  }
  function drawStats() {
    const rows = shown(), all = [...rows, ...(data.me ? [data.me] : [])], c = countPlayers(all);
    const most = Math.max(1, ...c.jobs.map((x) => x[1])), mostLv = Math.max(1, ...c.bands.map((x) => x[1]));
    $("onStats").innerHTML = `<p class="on-total"><b>${all.length}</b> <span>${esc(tr("onTotal"))}</span></p>${rows.length ? `
      <h4>${esc(tr("onAreas"))}</h4><ul class="on-areas">${c.areas.slice(0, 6).map(([z, n]) => `<li><button type="button" class="link-btn" data-on-area="${z}">${esc(byId.get(z) ? nameOf(byId.get(z)) : "?")}</button><b>${n}</b></li>`).join("")}</ul>
      <h4>${esc(tr("onJobs"))}</h4><div class="on-bars two">${c.jobs.map(([j, n]) => `<div>${iconHtml(j)}<span>${esc(j)}</span>${bar(n, most)}<b>${n}</b></div>`).join("")}</div>
      <h4>${esc(tr("onLevels"))}</h4><div class="on-bars">${c.bands.map(([[lo, hi], n]) => `<div><span>${lo >= 75 ? "75+" : `${lo}-${hi}`}</span>${bar(n, mostLv)}<b>${n}</b></div>`).join("")}</div>` : `<p class="note">${esc(tr("onAlone"))}</p>`}`;
    for (const i of $("onStats").querySelectorAll("[data-w]")) i.style.width = `${i.dataset.w}%`;
    const doing = countPlayers(rows).doing;
    $("onActs").innerHTML = DOING.map((k) => `<button type="button" class="pt-f" data-act="${k}" aria-pressed="${!opts.hide.has(k)}"><i class="on-dot" data-do="${k}"></i>${esc(tr(`act_${k}`))}<span class="count">${doing[k]}</span></button>`).join("");
  }
  function drawCard() {
    const r = shown().find((x) => x.id === sel), el = $("onCard");
    el.hidden = !r;
    if (!r) return;
    el.innerHTML = `${iconHtml(r.job, doingOf(r), " big")}<div><b>${esc(nameOfPlayer(r))}</b> <span>${esc(jobText(r))}</span>
      <p>${esc(tr(`act_${doingOf(r)}`))} · <button type="button" class="link-btn" data-on-area="${r.zone}">${esc(areaOf(r))}</button>${r.grid ? ` (${esc(r.grid)})` : ""}</p>
      <p class="note">${esc(tr("onNews", { t: time(ageOf(r, now())), n: time(r.every) }))}</p></div>`;
  }
  function drawList() {
    const held = $("onList").contains(document.activeElement) ? document.activeElement.dataset.onPlayer : null;
    const t = now(), jobs = $("onJob"), had = jobs.value;
    const there = JOBS.filter((j) => shown().some((r) => r.job === j) || j === had);
    jobs.innerHTML = `<option value="">${esc(tr("onAllJobs"))}</option>${there.map((j) => `<option${j === had ? " selected" : ""}>${j}</option>`).join("")}`;
    const rows = listPlayers(shown().filter((r) => !opts.hide.has(doingOf(r))), { q: $("onQuery").value, job: had, sort: opts.sort }, nameOfPlayer, areaOf);
    $("onList").innerHTML = rows.map((r) => `<li><button type="button" data-on-player="${esc(r.id)}" class="${isStale(r, t) ? "stale" : ""}" aria-pressed="${r.id === sel}">${iconHtml(r.job, doingOf(r))}
      <span class="on-who"><b>${esc(nameOfPlayer(r))}</b><small>${esc(tr(`act_${doingOf(r)}`))} · ${esc(areaOf(r))}</small></span><span class="on-lv">${esc(jobText(r))}<small>${esc(tr("onAgo", { t: time(ageOf(r, t)) }))}</small></span></button></li>`).join("")
      || (shown().length ? `<li class="empty">${esc(tr("onNoMatch"))}</li>` : "");
    if (held) $("onList").querySelector(`[data-on-player="${CSS.escape(held)}"]`)?.focus({ preventScroll: true }); // (the keyboard stays where it was)
  }
  function draw() {
    if (!data) return;
    const live = data.share && ["ok", "limit", "error", "refused"].includes(data.state) && data.last != null;
    drawState();
    drawSettings();
    $("onLive").hidden = !live;
    if (live) {
      drawStats();
      drawCard();
      drawList();
    }
    drawMarks();
    ctx.refreshAreas();
  }

  // ---- asking the monitor, and changing what is shared ----
  function take(d) {
    if (!d || d.v !== 1) return;
    data = d;
    nextAt = now() + d.next;
    draw();
  }
  async function ask() {
    const me = ctx.me();
    if (data?.share && me && data.char && me !== data.char) return change({ me }); // the character picked on the Live page
    const r = await fetch(API, { cache: "no-store" }).catch(() => null);
    if (r?.ok) take(await r.json());
    if (opts.bots) {
      const w = await fetch("/api/world", { cache: "no-store" }).then((x) => (x.ok ? x.json() : null)).catch(() => null);
      bots = (w?.bots || []).filter((b) => b.online && b.x != null && b.z != null);
      drawMarks();
    }
    return null;
  }
  async function change(body) {
    fail = "";
    const r = await fetch(API, { method: "POST", headers: { "Content-Type": "application/json", "X-World-Monitor": "online" }, body: JSON.stringify(body) }).catch(() => null);
    const d = await r?.json().catch(() => null);
    if (r?.ok) return take(d);
    fail = d?.error || "?";
    if (data) draw();
    return null;
  }
  async function poll() {
    // the page asks while it shows the players or shares; the marks then stay right on every page of the panel
    if (!ctx.hidden() && (!data || data.share || opts.bots || ctx.ptabShown() === "online")) await ask();
    setTimeout(poll, POLL_MS);
  }

  $("onShare").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-share]");
    if (b && data) change({ share: b.dataset.share === "on" });
  });
  $("onEvery").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-every]");
    if (b) change({ every: Number(b.dataset.every) });
  });
  $("onAnon").addEventListener("change", (ev) => change({ anon: ev.target.checked }));
  $("onName").addEventListener("change", (ev) => {
    const v = ev.target.value.trim();
    if (v && !/^[A-Za-z]{3,15}$/.test(v)) {
      $("onNameNote").textContent = tr("onNameBad");
      return;
    }
    change({ name: v.toLowerCase() === (data?.char || "").toLowerCase() ? "" : v });
  });
  $("onShow").checked = opts.show;
  $("onBots").checked = opts.bots;
  $("onSort").value = opts.sort;
  $("onShow").addEventListener("change", (ev) => {
    opts.show = ev.target.checked;
    save();
    draw();
  });
  $("onBots").addEventListener("change", (ev) => {
    opts.bots = ev.target.checked;
    save();
    if (opts.bots) ask();
    else drawMarks();
  });
  $("onIcons").addEventListener("change", (ev) => {
    opts.icons = ev.target.value;
    save();
    draw();
  });
  $("onActs").addEventListener("click", (ev) => {
    const k = ev.target.closest("[data-act]")?.dataset.act;
    if (!k) return;
    if (!opts.hide.delete(k)) opts.hide.add(k);
    save();
    draw();
    $("onActs").querySelector(`[data-act="${k}"]`)?.focus();
  });
  $("onQuery").addEventListener("input", drawList);
  $("onJob").addEventListener("change", drawList);
  $("onSort").addEventListener("change", (ev) => {
    opts.sort = ev.target.value;
    save();
    drawList();
  });
  $("onlineBox").addEventListener("click", (ev) => {
    const area = ev.target.closest("[data-on-area]")?.dataset.onArea;
    if (area && byId.has(Number(area))) ctx.select(Number(area));
    const id = ev.target.closest("[data-on-player]")?.dataset.onPlayer;
    if (id) pick(id === sel ? null : id, true);
  });
  setTimeout(poll, 0);

  return {
    areaHtml, declutterSoon,
    applyLanguage: draw,
    // a click on the map: a player's mark picks it, a region's count zooms in on its players. True when it was one.
    click(target) {
      const el = target.closest?.(".live-online > *");
      if (!el) return false;
      if (el.dataset.player) pick(el.dataset.player, false);
      else if (el.dataset.region) {
        const pts = onMap().filter((r) => (byId.get(r.zone)?.region || areaOf(r)) === el.dataset.region).map(spotOf).filter(Boolean).map((s) => s.at);
        const b = pts.length ? bbox([pts]) : null;
        if (b) ctx.flyToBox({ x: b.x - 150, y: b.y - 150, w: b.w + 300, h: b.h + 300 }, 0.75, 0.6);
      }
      return true;
    },
  };
}
