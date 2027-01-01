// The Live Players tab (monitor 2.92.0; a page of the World map in 2.91.0): the other people who play and share, on a
// plain dimmed map and in a list. Nothing is sent or received until sharing is turned on here; the monitor
// (world_monitor_online.py) does the syncs, this page only asks the monitor on this PC. The sums are in online.js.
// players.html?example shows only the map, with made-up players (players-example.js).
import { LANG_KEY, WORDS, areaName, startLang, t as words, wordsFor } from "./i18n.js";
import { shortTime, worldSpot } from "./live.js";
import { COUNT_FROM, DOING, FAR_S, JOBS, POLL_MS, ageOf, askAgainMs, botLook, byDoing, codeOf, countPlayers, doingOf, edgePins, fanOut, isToday, jobText, listAt, listPlayers, offFold, offlineNow, placeNames, present, regionCounts, startOrder } from "./online.js";
import { EXAMPLE_BOX, exampleWorld } from "./players-example.js";
import { bbox } from "./catalog.js";
import { MapViewer } from "./viewer.js";
import { drawRecords, drawTrend } from "./players-records.js";
import { RANGES, newSince, tidy } from "./trend.js";
import { edged, symbolUrl } from "./bot-icons.js";
import { FRESH_MS, MANY_BOTS, MANY_PLAYERS, nextAreas, scatter, warpEvents } from "./warp.js";
import { START_BOX, viewForBox, worldToScreen } from "./view.js";

const SETTINGS_KEY = "xifo:wm:players:v1";
const API = "/api/online";
const EXAMPLE = new URLSearchParams(location.search).has("example");
const $ = (id) => document.getElementById(id);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const getJson = (url) => fetch(url).then((r) => (r.ok ? r.json() : null)).catch(() => null);
const now = () => Date.now() / 1000;
const time = (s) => shortTime(s, WORDS);

function load() {
  try {
    return JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}") || {};
  } catch {
    return {}; // storage blocked: the defaults
  }
}
const saved = load();
const opts = {
  // on unless you turn it off (since 2.95.0; before, "bots" was saved as off by any other choice made here)
  showBots: saved.showBots !== false && !EXAMPLE,
  // off until ticked (2.104.0): leaves out who is offline, on the map and in the lists
  onlineOnly: saved.onlineOnly === true && !EXAMPLE,
  // the level in front of each name: on until turned off (2.132.2)
  showLevels: saved.showLevels !== false || EXAMPLE,
  hide: new Set((Array.isArray(saved.hide) && !EXAMPLE ? saved.hide : []).filter((d) => DOING.includes(d) || d === "offline")),
  icons: typeof saved.icons === "string" ? saved.icons : null,
  order: startOrder(saved),
  span: RANGES.includes(saved.span) ? saved.span : "30d", // the graph's (2.120.0)
};
function save() {
  if (EXAMPLE) return;
  try {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify({ ...opts, hide: [...opts.hide] }));
  } catch {
    // storage blocked: settings just won't persist
  }
}
let shared = null;
try {
  shared = localStorage.getItem(LANG_KEY);
} catch {
  // storage blocked: the monitor's message tells
}
let lang = startLang(shared, null, [], true);
const tr = (key, vars) => words(key, wordsFor(key, lang), vars);

async function main() {
  document.body.classList.toggle("example", EXAMPLE);
  $("made").hidden = !EXAMPLE;
  const [info, zonesData, names, mobs] = await Promise.all([getJson("tiles/info.json"), getJson("data/zones.json"), getJson("game/names.json"), getJson("game/mobs.json")]);
  const byId = new Map(zonesData.zones.map((z) => [z.id, z]));
  const boxOf = (id) => mobs?.zones?.[id]?.ext || null; // an area's size in game coordinates
  const spotOf = (r) => worldSpot(byId.get(r.zone), r.x, r.z, boxOf(r.zone));

  let data = null, bots = [], sel = null, fail = "", nextAt = 0, noAnswer = false;

  // ---- names, icons ----
  const areaOf = (r) => (byId.get(r.zone) ? areaName(byId.get(r.zone), names, lang) : "?");
  const regionOf = (r) => byId.get(r.zone)?.region || areaOf(r);
  const nameOf = (r) => r.name || tr("onAnonName", { c: codeOf(r) });
  const iconSet = () => (data?.icons?.includes(opts.icons) || opts.icons === "simple" ? opts.icons : data?.icons?.[0] || "simple");
  function iconHtml(job, doing = "", cls = "") {
    const set = iconSet();
    const img = !JOBS.includes(job) ? "" : set === "simple" ? `<svg viewBox="-12 -12 24 24" aria-hidden="true"><use href="img/jobs.svg#j-${job}" x="-12" y="-12" width="24" height="24"/></svg>`
      : `<img src="${API}/job?set=${set}&job=${job}" alt="" draggable="false">`;
    return `<span class="ico${set === "Classic" ? " px" : ""}${cls}"${doing ? ` data-do="${doing}"` : ""}>${img}</span>`;
  }
  const levelHtml = (r) => (r.lvl ? `<i class="lvb">${esc(r.lvl)}</i>` : "");
  // your bots' own icons, with an edge drawn into them (bot-icons.js): drawn once, before the bots that need them
  const botHtml = new Map(); // "set|job" -> the icon
  const botIcon = (job) => botHtml.get(`${iconSet()}|${job}`) || iconHtml(job);
  async function drawBotIcons() {
    const set = iconSet();
    await Promise.all([...new Set(bots.map((b) => b.job))].filter((job) => JOBS.includes(job) && !botHtml.has(`${set}|${job}`)).map(async (job) => {
      try {
        const url = set === "simple" ? await symbolUrl(job) : `${API}/job?set=${set}&job=${job}`;
        botHtml.set(`${set}|${job}`, `<span class="ico"><img class="edged" src="${await edged(url, set === "Classic")}" alt="" draggable="false"></span>`);
      } catch {
        // no picture to draw on: the plain icon
      }
    }));
  }
  const tagHtml = (r) => `<span class="tag" data-do="${doingOf(r)}">${esc(tr(`act_${doingOf(r)}`))}</span>`;
  const shown = () => (data?.share ? present(data.players, listAt(data, now())) : []);
  const offline = () => (data?.share ? offlineNow(data.players, data.offline, now(), EXAMPLE || data.state === "ok", listAt(data, now())) : []);
  // the offline players to draw: none with "Online only" ticked (offline() still tells who logged out)
  const awayRows = () => (opts.onlineOnly ? [] : offline());
  const isOff = (r) => !shown().includes(r);
  const rowOf = (id) => shown().find((r) => r.id === id) || awayRows().find((r) => r.id === id);
  // "today 14:05": when someone offline was last active, on this PC's clock
  const clock = (t) => tr(isToday(t, now()) ? "offToday" : "offYesterday", { c: new Date(t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) });
  const activeText = (r) => tr("offActive", { c: clock(r.t), t: time(ageOf(r, now())) });
  const offTag = () => `<span class="tag" data-do="offline">${esc(tr("act_offline"))}</span>`;
  const onMap = () => shown().filter((r) => !opts.hide.has(doingOf(r)));
  // you, under the name the others see (2.96.1): at the top of the list, and not one of the others' rows
  const myRow = () => (data?.share && data.me ? { ...data.me, id: data.you || "", name: data.sends ? data.sends.name : data.me.name } : null);

  // ---- the map ----
  const marks = new Map(); // key -> element
  const drawn = new WeakMap(); // element -> its contents
  const pins = new Map(); // key -> {el, at, more: [{key, r, at}]}: the tags at the edge (drawEdges)
  const edges = document.createElement("div");
  edges.className = "edges";
  let raf = 0; // (nameSoon)
  const viewer = new MapViewer($("map"), info, { onView: () => {
    sizeBots();
    drawMarks();
  } });
  function sizeBots() {
    $("map").style.setProperty("--bot", `${botLook(viewer.view.s)}px`);
  }
  const showLevels = () => $("map").classList.toggle("levels", opts.showLevels);
  showLevels();
  const shade = document.createElement("div");
  shade.className = "shade";
  viewer.tileLayer.after(shade);
  $("map").append(edges);
  const home = () => viewForBox(EXAMPLE ? EXAMPLE_BOX : START_BOX, viewer.screen, 0.98);
  viewer.onHome = () => viewer.flyTo(home());
  viewer.setView(home());
  $("zin").addEventListener("click", () => viewer.zoomBy(1.6));
  $("zout").addEventListener("click", () => viewer.zoomBy(1 / 1.6));
  $("zfit").addEventListener("click", () => viewer.onHome());

  function put(key, cls, at, html, seen) {
    seen.add(key);
    let el = marks.get(key);
    if (!el) {
      el = document.createElement("div");
      el.dataset.key = key;
      marks.set(key, el);
      viewer.markers.append(el);
    }
    if (el.className.replace(" named", "") !== cls) el.className = cls;
    if (drawn.get(el) !== html) { // (an icon drawn anew every few seconds would flicker)
      drawn.set(el, html);
      el.innerHTML = html;
    }
    el.style.left = `${at[0]}px`;
    el.style.top = `${at[1]}px`;
    return el;
  }
  function drawMarks() {
    const seen = new Set();
    const spots = onMap().map((r) => ({ r, s: spotOf(r) })).filter((x) => x.s).map(({ r, s }) => ({ r, at: s.at, region: regionOf(r) }));
    // far out and crowded: a count for each region in place of its players
    const counts = !EXAMPLE && viewer.view.s < FAR_S && spots.length >= COUNT_FROM;
    // offline: far out on a crowded map only the picked one
    const away = (opts.hide.has("offline") ? awayRows().filter((r) => r.id === sel) : awayRows()).map((r) => ({ r, s: spotOf(r) })).filter((x) => x.s).map(({ r, s }) => ({ r, at: s.at }));
    const crowded = !EXAMPLE && viewer.view.s < FAR_S && spots.length + away.length >= COUNT_FROM;
    const offs = fanOut([...spots, ...away], 18);
    for (const { r, at } of away) {
      if (crowded && r.id !== sel) continue;
      const el = put(`o:${r.id}`, `mark off${r.id === sel ? " sel" : ""}`, at, `${iconHtml(r.job)}<span class="name">${levelHtml(r)}${esc(nameOf(r))}</span>`, seen);
      const [dx, dy] = offs.get(r.id) || [0, 0];
      el.style.setProperty("--dx", `${dx}px`);
      el.style.setProperty("--dy", `${dy}px`);
    }
    for (const { r, at } of spots) {
      if (counts && r.id !== sel) continue;
      const el = put(`p:${r.id}`, `mark${r.id === sel ? " sel" : ""}`, at, `${iconHtml(r.job, doingOf(r))}<span class="name">${levelHtml(r)}${esc(nameOf(r))}</span>`, seen);
      const [dx, dy] = offs.get(r.id) || [0, 0];
      el.style.setProperty("--dx", `${dx}px`);
      el.style.setProperty("--dy", `${dy}px`);
    }
    for (const g of counts ? regionCounts(spots) : []) put(`r:${g.region}`, "region", g.at, `<button type="button">${g.n}</button>`, seen);
    const me = data?.me, mine = me && me.zone != null ? spotOf(me) : null;
    if (mine) put("me", "mark me", mine.at, `${iconHtml(me.job, doingOf(me))}<span class="you">${levelHtml(me)}${esc(tr("plYou"))}</span>`, seen);
    drop(seen, false);
    nameSoon();
    drawEdges(spots, counts, mine);
  }
  // ---- who is out of view (2.105.0): a tag at the map's edge, with their icon and name, pointing their way ----
  function drawEdges(spots, counts, mine) {
    const who = new Map(), items = [];
    const add = (key, r, at, name, prio) => {
      const p = worldToScreen(viewer.view, at[0], at[1]);
      who.set(key, { key, r, at, name });
      items.push({ key, px: p.x, py: p.y, w: name.length * 7.6 + 84, prio }); // (with room for a "+2")
    };
    if (mine) add("me", data.me, mine.at, tr("plYou"), 2);
    for (const { r, at } of spots) if (!counts || r.id === sel) add(`p:${r.id}`, r, at, nameOf(r), r.id === sel ? 3 : 1);
    const { w, h } = viewer.screen;
    const blocked = [{ x: w - 56, y: h - 140, w: 56, h: 140 }, ...(EXAMPLE ? [{ x: w / 2 - 130, y: 0, w: 260, h: 40 }] : [])]; // (the zoom buttons)
    for (const { at } of counts ? [] : [...spots, ...(mine ? [mine] : [])]) { // (nor over an icon that is in view)
      const p = worldToScreen(viewer.view, at[0], at[1]);
      if (p.x >= 0 && p.y >= 0 && p.x <= w && p.y <= h) blocked.push({ x: p.x - 15, y: p.y - 15, w: 30, h: 30 });
    }
    const seen = new Set();
    for (const pin of edgePins(items, viewer.screen, blocked)) {
      const { r, name, at } = who.get(pin.key);
      seen.add(pin.key);
      let p = pins.get(pin.key);
      if (!p) {
        p = { el: document.createElement("button") };
        p.el.type = "button";
        p.el.dataset.key = pin.key;
        pins.set(pin.key, p);
        edges.append(p.el);
      }
      p.at = at;
      p.box = { x: pin.x - (name.length * 7.6 + 70) / 2, y: pin.y - 13, w: name.length * 7.6 + 70, h: 26 };
      p.more = pin.more.map((k) => who.get(k));
      p.el.className = `edge${pin.key === "me" ? " me" : ""}${r.id && r.id === sel ? " sel" : ""}`;
      const html = `<i class="arrow"></i>${iconHtml(r.job, doingOf(r))}<span>${esc(name)}</span>${pin.more.length ? `<b>+${pin.more.length}</b>` : ""}`;
      if (drawn.get(p.el) !== html) {
        drawn.set(p.el, html);
        p.el.innerHTML = html;
      }
      p.el.style.left = `${pin.x}px`;
      p.el.style.top = `${pin.y}px`;
      p.el.style.setProperty("--a", `${pin.angle}deg`);
    }
    for (const [key, p] of pins) {
      if (seen.has(key)) continue;
      p.el.remove();
      pins.delete(key);
    }
  }
  const flyToSpot = (at) => viewer.flyTo(viewForBox({ x: at[0], y: at[1], w: 0, h: 0 }, viewer.screen, 0.6, Math.max(viewer.view.s, 0.32)));
  // a click on an edge tag goes there; on one that counts others too, out to where all of them are in view
  function goTo(key) {
    const p = pins.get(key);
    if (!p) return;
    if (p.more.length) {
      const b = bbox([[p.at, ...p.more.map((m) => m.at)]]);
      viewer.flyTo(viewForBox({ x: b.x - 150, y: b.y - 150, w: b.w + 300, h: b.h + 300 }, viewer.screen, 0.75, Math.max(viewer.view.s, 0.32)));
    } else if (key === "me" || EXAMPLE) flyToSpot(p.at);
    else pick(key.slice(2), true);
  }
  // hundreds of them: drawn when they are read, not at every step of a drag
  function drawBots() {
    const seen = new Set();
    for (const b of opts.showBots ? bots : []) {
      const s = spotOf(b);
      if (s) put(`b:${b.id}`, "mark bot", s.at, botIcon(b.job), seen);
    }
    drop(seen, true);
  }
  function drop(seen, ofBots) {
    for (const [key, el] of marks) {
      if (seen.has(key) || (key[0] === "b") !== ofBots) continue;
      el.remove();
      marks.delete(key);
    }
  }
  // every online name shows; an offline one where there is room, else when pointed at (placeNames in online.js)
  function nameSoon() {
    if (raf) return;
    raf = requestAnimationFrame(() => {
      raf = 0;
      const icons = [], tags = [];
      for (const [key, el] of marks) {
        if (key[0] === "r" || key[0] === "b") continue; // (a bot never costs a player the name)
        const p = worldToScreen(viewer.view, parseFloat(el.style.left), parseFloat(el.style.top));
        const x = p.x + (parseFloat(el.style.getPropertyValue("--dx")) || 0), y = p.y + (parseFloat(el.style.getPropertyValue("--dy")) || 0);
        if (x < 0 || y < 0 || x > viewer.screen.w || y > viewer.screen.h) {
          el.classList.remove("named"); // (out of view: the tag at the edge names who is online)
          continue;
        }
        const half = opts.showLevels ? 34 : 22; // (yours with the YOU tag over it)
        icons.push(key === "me" ? { key, x: x - half, y: y - 40, w: 2 * half, h: 55 } : { key, x: x - 15, y: y - 15, w: 30, h: 30 });
        if (key[0] !== "p" && key[0] !== "o") continue;
        const name = el.querySelector(".name"), w = name.lastChild.textContent.length * 7.6 + (opts.showLevels && name.firstElementChild ? 40 : 16);
        tags.push({ el, key, x: x - w / 2, y: y + 18, w, h: 21, prio: key.slice(2) === sel ? 999 : key[0] === "p" ? 1 : 0 });
      }
      for (const p of pins.values()) icons.push({ key: "edge", ...p.box });
      const names = placeNames(tags, icons);
      for (const tag of tags) {
        tag.el.classList.toggle("named", names.has(tag.key));
        tag.el.style.setProperty("--ny", `${names.get(tag.key) || 0}px`);
      }
    });
  }
  function pick(id, fly) {
    sel = id;
    const r = rowOf(id), s = r && spotOf(r);
    if (fly && s) viewer.flyTo(viewForBox({ x: s.at[0], y: s.at[1], w: 0, h: 0 }, viewer.screen, 0.6, Math.max(viewer.view.s, 0.32)));
    drawMarks();
    drawCard();
    drawList();
  }
  const markAt = (target) => {
    const key = target.closest?.(".mark, .region, .edge")?.dataset.key;
    return key ? { kind: key === "me" ? "me" : key[0], id: key.slice(2) } : null;
  };
  $("map").addEventListener("click", (ev) => {
    if (viewer.wasDrag()) return;
    const pin = ev.target.closest(".edge");
    if (pin) {
      tip.hidden = true;
      return goTo(pin.dataset.key);
    }
    const m = markAt(ev.target);
    if (EXAMPLE && m?.kind !== "r") return;
    if (m?.kind === "p" || m?.kind === "o") pick(m.id === sel ? null : m.id, false);
    else if (m?.kind === "r") {
      const pts = onMap().filter((r) => regionOf(r) === m.id).map(spotOf).filter(Boolean).map((s) => s.at);
      const b = pts.length ? bbox([pts]) : null;
      if (b) viewer.flyTo(viewForBox({ x: b.x - 150, y: b.y - 150, w: b.w + 300, h: b.h + 300 }, viewer.screen, 0.75, 0.6));
    } else if (sel) pick(null, false);
  });

  // ---- the hover box ----
  const tip = $("tip");
  function tipHtml(m) {
    const line = (r) => `<div>${esc(jobText(r))} ${tagHtml(r)}</div><div>${esc(areaOf(r))}${r.grid ? ` (${esc(r.grid)})` : ""}</div>`;
    if (m.kind === "me") return data?.me ? `<b>${esc(data.me.name || tr("plYou"))}</b>${line(data.me)}` : "";
    if (m.kind === "b") {
      const b = bots.find((x) => String(x.id) === m.id);
      return b ? `<b>${esc(b.name)}</b><div>${esc(jobText(b))} · ${esc(tr("onBot"))}</div><div>${esc(areaOf(b))}</div>` : "";
    }
    if (m.kind === "r") {
      const rows = onMap().filter((r) => regionOf(r) === m.id), areas = countPlayers(rows).areas;
      return `<b>${esc(rows.length === 1 ? tr("onRegion1") : tr("onRegion", { n: rows.length }))}</b><div>${areas.slice(0, 6).map(([z, n]) => `${esc(areaOf({ zone: z }))} ${n}`).join("<br>")}</div><div>${esc(tr("onZoom"))}</div>`;
    }
    const r = rowOf(m.id);
    if (r && isOff(r)) return `<b>${esc(nameOf(r))}</b><div>${esc(jobText(r))} ${offTag()}</div><div>${esc(tr("offLast", { a: areaOf(r) }))}${r.grid ? ` (${esc(r.grid)})` : ""}</div><div>${esc(activeText(r))}</div>`;
    return r ? `<b>${esc(nameOf(r))}</b>${line(r)}<div>${esc(tr("onAgo", { t: time(ageOf(r, now())) }))}</div>` : "";
  }
  $("map").addEventListener("pointermove", (ev) => {
    const m = ev.buttons ? null : markAt(ev.target);
    const more = m ? pins.get(ev.target.closest(".edge")?.dataset.key)?.more : null; // (those a tag at the edge counts)
    const html = (m ? tipHtml(m) : "") + (more?.length ? `<div>${esc(tr("edgeMore", { n: `${more.slice(0, 12).map((x) => x.name).join(", ")}${more.length > 12 ? " ..." : ""}` }))}</div>` : "");
    tip.hidden = !html;
    if (!html) return;
    tip.innerHTML = html;
    const box = $("map").getBoundingClientRect(), x = ev.clientX - box.left, y = ev.clientY - box.top;
    tip.style.left = `${Math.max(4, Math.min(x + 16, box.width - tip.offsetWidth - 6))}px`;
    tip.style.top = `${y + 18 + tip.offsetHeight > box.height ? Math.max(4, y - tip.offsetHeight - 14) : y + 18}px`;
  });
  $("map").addEventListener("pointerleave", () => {
    tip.hidden = true;
  });

  // ---- arriving and leaving (2.97.0): who arrived, left or jumped since the last read ----
  const areasNext = nextAreas(zonesData);
  const still = () => EXAMPLE || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const lastRead = { players: { at: 0, rows: null }, bots: { at: 0, rows: null } };
  // the changes of one kind since its last read; none after a long gap
  function changes(kind, rows) {
    const s = lastRead[kind], fresh = s.rows && Date.now() - s.at < FRESH_MS;
    const events = fresh ? warpEvents(s.rows, rows, areasNext) : [];
    s.at = Date.now();
    s.rows = rows;
    return events;
  }
  function playerChanges() {
    // (without a list of ours nobody has arrived or left: the next good one is where the comparing starts again)
    if (!data.share || data.state !== "ok" || data.last == null) {
      lastRead.players.rows = null;
      return [];
    }
    return changes("players", new Map([...offline().map((r) => [r.id, { ...r, off: true }]), ...shown().map((r) => [r.id, r])]));
  }
  // a short-lived light at a spot, which goes with the map as the icons do
  function light(cls, at, off, html, ms) {
    const el = document.createElement("div");
    el.className = `fx ${cls}`;
    el.innerHTML = html;
    el.style.left = `${at[0]}px`;
    el.style.top = `${at[1]}px`;
    el.style.setProperty("--dx", `${off[0]}px`);
    el.style.setProperty("--dy", `${off[1]}px`);
    viewer.markers.append(el);
    setTimeout(() => el.remove(), ms);
    return el;
  }
  // the magic circle of a player: rings, a ring of runes and a star, turning on the ground, with a glow rising in it
  const CIRCLE = `<i class="floor"><svg viewBox="0 0 68 68" aria-hidden="true"><circle cx="34" cy="34" r="32" stroke-width="3"/><circle cx="34" cy="34" r="28" stroke-width="3.5" stroke-dasharray="2 4 7 4"/><circle cx="34" cy="34" r="24" stroke-width="1.6"/><path d="M34 10L54.8 46H13.2Z M34 58L13.2 22H54.8Z" stroke-width="1.6"/><circle cx="34" cy="34" r="12" stroke-width="1.6"/></svg></i><i class="pillar"></i>`;
  const offsetOf = (el) => (el ? [parseFloat(el.style.getPropertyValue("--dx")) || 0, parseFloat(el.style.getPropertyValue("--dy")) || 0] : [0, 0]);
  const unseen = (el, ms) => el?.animate([{ opacity: 0 }, { opacity: 0 }], { duration: ms });
  const TAGS = { "in online": "warpOnline", "in moved": "warpHere", "out moved": "warpAway", "out loggedOut": "warpLoggedOut", "out left": "warpLeft" };
  // was: each icon's offset before the map was drawn anew
  function warpPlayers(events, was) {
    const far = viewer.view.s < FAR_S && shown().length >= COUNT_FROM; // (counts by region: no icons to light up)
    if (still() || far || events.length > MANY_PLAYERS) return;
    for (const { id, dir, why, row } of events) {
      const s = spotOf(row);
      if (!s || opts.hide.has(doingOf(row))) continue;
      const after = why === "moved" && dir === "in" ? 1300 : 0; // (the old spot empties first)
      const icon = () => marks.get(`p:${id}`);
      const play = () => light(`big ${dir}`, s.at, dir === "in" ? offsetOf(icon()) : was.get(`p:${id}`) || [0, 0],
        `${CIRCLE}${iconHtml(row.job)}<i class="tag">${esc(tr(TAGS[`${dir} ${why}`], { n: nameOf(row) }))}</i>`, 3300);
      if (dir === "in") unseen(icon(), after + 1600);
      else if (why === "loggedOut") marks.get(`o:${id}`)?.animate([{ opacity: 0 }, { opacity: 0, offset: 0.65 }, { opacity: 0.9 }], { duration: 1900 });
      if (after) setTimeout(play, after);
      else play();
    }
  }
  // bots: a small light. All of them come in a wave when the page is opened, and when the game starts.
  function warpBots() {
    const rows = new Map(bots.map((b) => [b.id, b]));
    const first = lastRead.bots.rows === null, since = changes("bots", rows);
    const events = first ? warpEvents(new Map(), rows, areasNext) : since;
    if (still()) return;
    const wave = events.filter((e) => e.dir === "in").length > MANY_BOTS, gone = events.filter((e) => e.dir === "out").length > MANY_BOTS;
    events.forEach(({ id, dir, why, row }, i) => {
      const s = spotOf(row);
      if (!s || (dir === "out" && gone)) return;
      const d = dir === "out" ? 0 : first || wave ? scatter(i) : why === "moved" ? 0.6 : 0;
      light(`bot ${dir}`, s.at, [0, 0], `<i class="beam"></i>${botIcon(row.job)}`, (d + 0.8) * 1000).style.setProperty("--d", `${d}s`);
      if (dir === "in") unseen(marks.get(`b:${id}`), (d + 0.8) * 1000);
    });
  }

  // ---- the sides ----
  const bar = (n, max) => `<span class="bar"><i data-w="${Math.round((n / Math.max(1, max)) * 100)}"></i></span>`;
  function drawState() {
    const d = data, el = $("onState");
    const line = noAnswer ? tr("plNoMonitor") : fail ? tr("onSaveFail", { x: fail }) : !d ? "" : {
      none: tr("onNone"), out: tr("onOutState"), wait: tr("onWait"), limit: tr("onLimit", { t: time(d.next) }),
      error: tr("onError", { t: time(d.next) }), refused: tr("onRefused"), off: "",
      ok: tr("onOk", { t: time(now() - d.last), n: time(Math.max(0, nextAt - now())) }) + (d.pace > d.every ? ` ${tr("onSlow", { n: time(d.pace) })}` : ""),
    }[d.state] || "";
    el.hidden = !line;
    if (el.textContent !== line) el.textContent = line;
    el.dataset.s = noAnswer || fail ? "error" : d?.state || "";
  }
  function drawSettings() {
    const d = data;
    for (const b of $("onShare").children) b.setAttribute("aria-pressed", String((b.dataset.share === "on") === d.share));
    for (const b of document.querySelectorAll('[data-share="on"]')) b.disabled = d.state === "none";
    $("onHint").textContent = tr(d.share ? "onHintOn" : "onHintOff");
    $("offCard").hidden = d.share || EXAMPLE;
    const input = $("onName");
    if (document.activeElement !== input) input.value = d.name || d.char || "";
    input.disabled = d.anon;
    $("onNameNote").textContent = d.anon ? tr("tip_onAnon") : d.name ? tr("onNameOwn", { n: d.char || "-" }) : tr("onNameChar");
    $("onAnon").checked = d.anon;
    $("onBoard").checked = d.board !== false;
    // more than one of your characters in the game: which one the others see
    const here = d.here || [];
    $("onWhoRow").hidden = here.length < 2;
    if (document.activeElement !== $("onWho")) $("onWho").innerHTML = here.map((n) => `<option${n === d.char ? " selected" : ""}>${esc(n)}</option>`).join("");
    for (const b of $("onEvery").children) b.setAttribute("aria-pressed", String(Number(b.dataset.every) === d.every));
    $("onSends").textContent = d.sends ? `${d.share ? "" : `${tr("onSendsOff")}\n`}${JSON.stringify(d.sends, null, 1).replace(/\[\s+([^\]]+?)\s+\]/g, (m, x) => `[${x.replace(/\s+/g, " ")}]`)}` : tr("onSendsNone");
    const sets = [...(d.icons || []), "simple"];
    $("onIconRow").hidden = sets.length < 2;
    if (document.activeElement !== $("onIcons")) $("onIcons").innerHTML = sets.map((x) => `<option value="${x}"${x === iconSet() ? " selected" : ""}>${x === "simple" ? esc(tr("onIconSimple")) : `XIUI ${x}`}</option>`).join("");
  }
  // (2.101.0) the most who played at the same time, in the last 24 hours and ever: what the shared service has seen
  function peakHtml() {
    const p = data.peak;
    if (!p) return "";
    const date = (t) => (isToday(t, now()) ? clock(t) : new Date(t * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short" })); // (page words are English in JP too)
    const line = (label, one, when) => `<li><span>${esc(tr(label))} <small>${esc(when(one.t))}</small></span><b>${one.n}</b></li>`;
    return `<h3 title="${esc(tr("tip_onPeak"))}">${esc(tr("onPeak"))}</h3><ul class="areas peaks">${line("onPeakDay", p.day, clock)}${line("onPeakEver", p.ever, date)}</ul>`;
  }
  function drawStats(live) {
    const rows = shown(), all = [...rows, ...(data.me ? [data.me] : [])], c = countPlayers(all);
    $("onNow").hidden = !live;
    if (live) {
      const most = Math.max(1, ...c.jobs.map((x) => x[1])), mostLv = Math.max(1, ...c.bands.map((x) => x[1]));
      const fresh = newSince(tidy(data.trend), data.ever, new Date().setHours(0, 0, 0, 0) / 1000); // (since your midnight)
      const newLine = fresh ? `<p class="fresh" title="${esc(tr("tip_newToday"))}">${esc(tr(fresh === 1 ? "newToday1" : "newToday", { n: fresh }))}</p>` : "";
      $("onTotal").innerHTML = `<p class="total"><b>${all.length}</b> <span>${esc(tr("onTotal"))}</span></p>${newLine}${peakHtml()}`;
      $("onStats").innerHTML = `${rows.length ? `
        <h3>${esc(tr("onAreas"))}</h3><ul class="areas">${c.areas.slice(0, 6).map(([z, n]) => `<li><span>${esc(areaOf({ zone: z }))}</span><b>${n}</b></li>`).join("")}</ul>
        <h3>${esc(tr("onJobs"))}</h3><div class="bars two">${c.jobs.map(([j, n]) => `<div>${iconHtml(j)}<span>${esc(j)}</span>${bar(n, most)}<b>${n}</b></div>`).join("")}</div>
        <h3>${esc(tr("onLevels"))}</h3><div class="bars">${c.bands.map(([[lo, hi], n]) => `<div><span>${lo >= 75 ? "75+" : `${lo}-${hi}`}</span>${bar(n, mostLv)}<b>${n}</b></div>`).join("")}</div>` : `<p class="note">${esc(tr("onAlone"))}</p>`}`;
      for (const i of $("onStats").querySelectorAll("[data-w]")) i.style.width = `${i.dataset.w}%`;
    }
    const doing = countPlayers(rows).doing, held = $("onActs").contains(document.activeElement) ? document.activeElement.dataset.act : null;
    $("onActs").innerHTML = DOING.map((k) => `<button type="button" data-act="${k}" aria-pressed="${!opts.hide.has(k)}"><i class="dot" data-do="${k}"></i>${esc(tr(`act_${k}`))}<b>${doing[k]}</b></button>`).join("")
      + `<button type="button" data-act="offline" class="${opts.onlineOnly ? "gone" : ""}" aria-pressed="${!opts.hide.has("offline")}"><i class="dot" data-do="offline"></i>${esc(tr("act_offline"))}<b>${offline().length}</b></button>`;
    $("greyNote").classList.toggle("gone", opts.onlineOnly);
    if (held) $("onActs").querySelector(`[data-act="${held}"]`)?.focus({ preventScroll: true });
  }
  // (2.120.0) players over time and the records; drawn again only when they change, so that reading the graph is not
  // broken off at every look at the monitor
  let drawnTrend = "", drawnRecords = "";
  function drawHistory(live) {
    const ctx = { tr, esc, iconHtml, nameOf, areaOf, you: data.you, range: opts.span,
      online: new Set([...shown().map((r) => r.id), ...(myRow() ? [data.you] : [])]),
      date: (t) => new Date(t * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short" }),
      clock: (t) => new Date(t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      hourName: (h) => new Date(2000, 0, 1, h).toLocaleTimeString([], { hour: "numeric" }),
      setRange: (range) => {
        opts.span = range;
        save();
        drawHistory(live);
      } };
    const trend = live ? tidy(data.trend) : null, t = JSON.stringify([lang, trend, data.ever, opts.span]);
    if (t !== drawnTrend) {
      drawnTrend = t;
      drawTrend($("onTrend"), trend, data.ever, ctx);
    }
    const r = live ? data.records : null, k = JSON.stringify([lang, r && { ...r, since: ctx.date(r.since) }, data.you, iconSet(), [...ctx.online].sort()]);
    if (k === drawnRecords) return;
    drawnRecords = k;
    drawRecords($("onRecords"), $("recBody"), r, ctx);
  }
  function drawCard() {
    const r = rowOf(sel), el = $("onCard"), off = r && isOff(r);
    el.hidden = !r;
    el.classList.toggle("off", !!off);
    if (off) {
      el.innerHTML = `${iconHtml(r.job, "", " big")}<div><b>${esc(nameOf(r))}</b> <span>${esc(jobText(r))}</span>
        <p>${offTag()} ${esc(tr("offLast", { a: areaOf(r) }))}${r.grid ? ` (${esc(r.grid)})` : ""}</p><p class="note">${esc(activeText(r))}</p></div>`;
    } else if (r) {
      el.innerHTML = `${iconHtml(r.job, doingOf(r), " big")}<div><b>${esc(nameOf(r))}</b> <span>${esc(jobText(r))}</span>
        <p>${tagHtml(r)} ${esc(areaOf(r))}${r.grid ? ` (${esc(r.grid)})` : ""}</p><p class="note">${esc(tr("onNews", { t: time(ageOf(r, now())), n: time(r.every) }))}</p></div>`;
    }
  }
  function drawList() {
    const held = document.activeElement.closest?.(".lists") ? document.activeElement.dataset.player : null, away = awayRows();
    const t = now(), jobs = $("onJob"), had = jobs.value, me = myRow();
    if (document.activeElement !== jobs) {
      const there = JOBS.filter((j) => [...shown(), ...away, ...(me ? [me] : [])].some((r) => r.job === j) || j === had);
      jobs.innerHTML = `<option value="">${esc(tr("onAllJobs"))}</option>${there.map((j) => `<option${j === had ? " selected" : ""}>${j}</option>`).join("")}`;
    }
    const rows = listPlayers(onMap(), { q: $("onQuery").value, job: had, sort: opts.order }, nameOf, areaOf);
    // you come first whatever the order; the name and job boxes apply to you too
    const mine = me ? listPlayers([me], { q: $("onQuery").value, job: had }, nameOf, areaOf)[0] : null;
    const mineHtml = mine ? `<li class="me"><button type="button" data-player="me">${iconHtml(mine.job, doingOf(mine))}
      <span class="who"><b>${esc(nameOf(mine))} <span class="you">${esc(tr("plYou"))}</span></b><small>${tagHtml(mine)} ${esc(areaOf(mine))}</small></span><span class="lv">${esc(jobText(mine))}</span></button></li>` : "";
    $("onShown").textContent = data?.share ? rows.length + (mine ? 1 : 0) : "";
    // grouped by what they are doing, the heading says it and the rows leave their tag out
    const grouped = opts.order === "doing";
    const rowHtml = (r) => `<li><button type="button" data-player="${esc(r.id)}" aria-pressed="${r.id === sel}">${iconHtml(r.job, doingOf(r))}
      <span class="who"><b>${esc(nameOf(r))}</b><small>${grouped ? "" : `${tagHtml(r)} `}${esc(areaOf(r))}</small></span><span class="lv">${esc(jobText(r))}<small>${esc(tr("onAgo", { t: time(ageOf(r, t)) }))}</small></span></button></li>`;
    const others = !grouped ? rows.map(rowHtml).join("") : byDoing(rows).map(([d, of]) =>
      `<li class="group" role="heading" aria-level="3"><i class="dot" data-do="${d}"></i>${esc(tr(`act_${d}`))} <span class="count">${of.length}</span></li>${of.map(rowHtml).join("")}`).join("");
    $("onList").innerHTML = mineHtml + (others
      || (mine && shown().length ? "" : `<li class="empty">${esc(tr(!data?.share ? "onHintOff" : shown().length ? "onNoMatch" : "onAlone"))}</li>`));
    // who logged out within the last day: a list of their own, the latest first
    $("offBox").hidden = opts.onlineOnly || !data?.share || !data.me || data.last == null; // (shown when empty too, once there is a list)
    const gone = listPlayers(away, { q: $("onQuery").value, job: had, sort: "age" }, nameOf, areaOf);
    $("offShown").textContent = gone.length;
    $("offList").innerHTML = gone.map((r) => `<li><button type="button" data-player="${esc(r.id)}" title="${esc(activeText(r))}" aria-pressed="${r.id === sel}">${iconHtml(r.job)}
      <span class="who"><b>${esc(nameOf(r))}</b><small>${esc(jobText(r))} · ${esc(areaOf(r))}</small></span><span class="lv">${esc(clock(r.t))}<small>${esc(tr("onAgo", { t: time(ageOf(r, t)) }))}</small></span></button></li>`).join("")
      || `<li class="empty">${esc(tr(away.length ? "onNoMatch" : "offNone"))}</li>`;
    foldOff();
    if (held) document.querySelector(".lists").querySelector(`[data-player="${CSS.escape(held)}"]`)?.focus({ preventScroll: true }); // (the keyboard stays where it was)
  }
  // (2.120.1) "Online now" is shown whole: "Offline now" gets what is left under it, or folds to its heading
  let offChosen = null; // a click on that heading (null: by the room there is)
  function foldOff() {
    const lists = document.querySelector(".lists"), box = $("offBox"), list = $("offList");
    if (box.hidden || !lists.clientHeight) return; // (not shown, or the tab is not)
    box.classList.remove("shut"); // (measured open)
    const rows = [...list.children].slice(0, 2).reduce((sum, li) => sum + li.offsetHeight, 0);
    const need = list.offsetTop - box.offsetTop + rows;
    // (on a narrow window the page scrolls as a whole: everything is open)
    const room = getComputedStyle(lists).display === "flex" ? lists.clientHeight - $("onList").scrollHeight - parseFloat(getComputedStyle(box).marginTop) : Infinity;
    const f = offFold(room, need, offChosen);
    box.classList.toggle("shut", !f.open);
    if (f.max != null && Number.isFinite(f.max)) box.style.setProperty("--room", `${f.max}px`);
    else box.style.removeProperty("--room");
    $("offFold").setAttribute("aria-expanded", String(f.open));
    box.dataset.fits = String(f.fits);
  }
  function draw() {
    drawState();
    if (!data) return;
    drawSettings();
    const live = data.share && ["ok", "limit", "error", "refused"].includes(data.state) && data.last != null;
    drawStats(live);
    drawHistory(live);
    drawCard();
    drawList();
    drawMarks();
  }

  // ---- language: the monitor's EN | JP changes the areas' names ----
  function applyLanguage() {
    for (const el of document.querySelectorAll("[data-i18n]")) el.textContent = tr(el.dataset.i18n);
    for (const el of document.querySelectorAll("[data-i18n-ph]")) el.placeholder = tr(el.dataset.i18nPh);
    for (const el of document.querySelectorAll("[data-i18n-title]")) el.title = tr(el.dataset.i18nTitle);
    for (const el of document.querySelectorAll("[data-i18n-aria]")) el.setAttribute("aria-label", tr(el.dataset.i18nAria));
    draw();
  }
  function setLanguage(value) {
    if ((value !== "en" && value !== "ja") || value === lang) return;
    lang = value;
    applyLanguage();
  }
  window.addEventListener("message", (ev) => {
    if (ev.origin === location.origin && ev.source === window.parent && ev.data?.wmLang) setLanguage(ev.data.wmLang);
  });
  window.addEventListener("storage", (ev) => {
    if (ev.key === LANG_KEY) setLanguage(ev.newValue);
  });
  applyLanguage();

  // ---- the example: made-up players, nothing asked of the shared service ----
  if (EXAMPLE) {
    const world = exampleWorld(boxOf, now());
    data = { share: true, state: "off", players: world.rows, offline: world.offline, me: world.me, icons: (await getJson(API))?.icons || [] };
    const show = () => {
      drawStats(false);
      drawMarks();
    };
    show();
    setInterval(() => {
      world.step(now());
      show();
    }, 2000);
    return;
  }

  // ---- asking the monitor, and changing what is shared ----
  let told = "";
  function take(d) {
    if (!d || d.v !== 1) return;
    data = d;
    noAnswer = false;
    const brief = JSON.stringify({ share: d.share, chosen: d.chosen, state: d.state });
    if (brief !== told && window.parent !== window) window.parent.postMessage({ wmShare: JSON.parse(brief) }, location.origin); // (the top bar's switch)
    told = brief;
    nextAt = now() + d.next;
    const events = playerChanges();
    const was = new Map(events.map((e) => [`p:${e.id}`, offsetOf(marks.get(`p:${e.id}`))]));
    draw();
    warpPlayers(events, was);
  }
  async function ask() {
    const d = await fetch(API, { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
    if (d) take(d);
    else {
      noAnswer = true;
      drawState();
    }
    if (!opts.showBots || Date.now() < botsAt) return;
    botsAt = Date.now() + POLL_MS - 100; // (a big answer: not at every quick look for the first list)
    const w = await fetch("/api/world", { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
    if (!w) return; // (one missed read is not every bot leaving)
    bots = (w.bots || []).filter((b) => b.online && b.x != null && b.z != null);
    await drawBotIcons();
    drawBots();
    if (opts.showBots) warpBots();
  }
  async function change(body) {
    fail = "";
    const r = await fetch(API, { method: "POST", headers: { "Content-Type": "application/json", "X-World-Monitor": "online" }, body: JSON.stringify(body) }).catch(() => null);
    const d = await r?.json().catch(() => null);
    if (r?.ok) return take(d);
    fail = d?.error || "?";
    draw();
    return null;
  }
  // asks while the tab is open, and at once when it is opened again
  const hidden = () => {
    try {
      return !!window.frameElement && window.frameElement.offsetParent === null;
    } catch {
      return false;
    }
  };
  let askAt = 0, botsAt = 0, busy = false;
  async function tick() {
    if (hidden()) askAt = 0;
    else if (!busy && Date.now() >= askAt) {
      busy = true;
      await ask();
      busy = false;
      askAt = Date.now() + askAgainMs(data);
    }
  }
  window.addEventListener("message", (ev) => { // (turned on or off in the top bar)
    if (ev.origin === location.origin && ev.source === window.parent && ev.data?.wmOnline) askAt = 0;
  });
  setInterval(tick, 250);
  tick();

  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-share]");
    if (b && data) change({ share: b.dataset.share === "on" });
  });
  // the popup with the example is the monitor's page's; on its own this page opens the example itself
  $("example").addEventListener("click", () => {
    if (window.top !== window) window.parent.postMessage({ wmNews: "live-players" }, location.origin);
    else location.search = "example";
  });
  $("onEvery").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-every]");
    if (b) change({ every: Number(b.dataset.every) });
  });
  $("onAnon").addEventListener("change", (ev) => change({ anon: ev.target.checked }));
  $("onBoard").addEventListener("change", (ev) => change({ board: ev.target.checked }));
  $("onWho").addEventListener("change", (ev) => {
    ev.target.blur();
    change({ me: ev.target.value });
  });
  $("onName").addEventListener("change", (ev) => {
    const v = ev.target.value.trim();
    if (v && !/^[A-Za-z]{3,15}$/.test(v)) {
      $("onNameNote").textContent = tr("onNameBad");
      return;
    }
    change({ name: v.toLowerCase() === (data?.char || "").toLowerCase() ? "" : v });
  });
  // a name in the records that is playing now: to them on the map
  $("recBody").addEventListener("click", (ev) => {
    const id = ev.target.closest("[data-find]")?.dataset.find;
    if (!id) return;
    if (window.matchMedia("(max-width: 1050px)").matches) $("map").scrollIntoView({ block: "nearest" }); // (the map is above)
    if (id === data?.you) {
      const s = data.me ? spotOf(data.me) : null;
      if (s) flyToSpot(s.at);
    } else pick(id, true);
  });
  $("onBots").checked = opts.showBots;
  $("onBots").addEventListener("change", (ev) => {
    opts.showBots = ev.target.checked;
    save();
    askAt = botsAt = 0;
    drawBots();
  });
  $("onLevel").checked = opts.showLevels;
  $("onLevel").addEventListener("change", (ev) => {
    opts.showLevels = ev.target.checked;
    save();
    showLevels();
    drawMarks();
  });
  $("onOnly").checked = opts.onlineOnly;
  $("onOnly").addEventListener("change", (ev) => {
    opts.onlineOnly = ev.target.checked;
    save();
    draw();
  });
  $("onIcons").addEventListener("change", (ev) => {
    opts.icons = ev.target.value;
    save();
    draw();
    drawBotIcons().then(drawBots);
  });
  $("onActs").addEventListener("click", (ev) => {
    const k = ev.target.closest("[data-act]")?.dataset.act;
    if (!k) return;
    if (!opts.hide.delete(k)) opts.hide.add(k);
    save();
    draw();
  });
  $("offFold").addEventListener("click", () => {
    const want = $("offBox").classList.contains("shut");
    offChosen = want === ($("offBox").dataset.fits === "true") ? null : want; // (as it would be anyway: by the room again)
    foldOff();
  });
  new ResizeObserver(foldOff).observe(document.querySelector(".lists"));
  $("onQuery").addEventListener("input", drawList);
  $("onJob").addEventListener("change", drawList);
  $("onSort").value = opts.order;
  $("onSort").addEventListener("change", (ev) => {
    opts.order = ev.target.value;
    save();
    drawList();
  });
  document.querySelector(".lists").addEventListener("click", (ev) => {
    const id = ev.target.closest("[data-player]")?.dataset.player;
    if (id === "me") {
      const s = data?.me ? spotOf(data.me) : null;
      if (s) viewer.flyTo(viewForBox({ x: s.at[0], y: s.at[1], w: 0, h: 0 }, viewer.screen, 0.6, Math.max(viewer.view.s, 0.32)));
    } else if (id) pick(id === sel ? null : id, true);
  });
}

main().catch((err) => console.error(err));
