// "Suggest route": right-click a spot (world map or area map) for the ways there from where you are, with the
// teleports you have unlocked. The planner is travel.js; this is the menu, the card of routes and the line on the map.
import { linkPath, routeLines, smoothPath } from "./curves.js";
import { worldSpot } from "./live.js";
import { wayZones } from "./look.js";
import { exitsTowards } from "./routes.js";
import { readRides } from "./rides.js";
import { travelNotes, travelPoints } from "./site.js";
import { fromPicture, mapTable, planRoutes, toPicture, zonesThrough } from "./travel.js";
import { loadWalk } from "./walk.js";

const SVGNS = "http://www.w3.org/2000/svg";
const MOVED = 30; // yalms: you moved, so the ways are worked out again
const $ = (id) => document.getElementById(id);

// the map's grid square of a picture spot (world_monitor_maps.grid)
function gridOf(px, py) {
  const col = Math.floor((px - 16) / 32), row = Math.floor((py - 16) / 32) + 1;
  return col >= 0 && col < 15 && row >= 1 && row <= 15 ? `${"ABCDEFGHIJKLMNO"[col]}-${row}` : "";
}

// ctx: viewer, mapEl, byId, graph, keys, exits, tr, esc, nameOf, extOf, spotAt(ev), flyToBox, showPin, clearAreaRoute,
// closeInfo, floorName(zone, map) ("Map 2", "" where the area has one map), look (look.js: the areas on the way stand out), nmsHereText(area), openNms(area) (the menu's "NMs here")
export function setupTrip(ctx) {
  const { viewer, mapEl, byId, tr, esc, nameOf } = ctx;
  let table = {}; // the area maps' scale and offsets, from the World monitor
  const tableReady = fetch("../map_table.json").then((r) => (r.ok ? r.json() : null)).catch(() => null)
    .then((raw) => (table = mapTable(raw)));

  let walkData = null; // the areas' walkable ground, loaded when a route is first asked for
  const walkReady = () => (walkData ||= loadWalk("game/walk.bin.gz"));
  let ridesData = null; // the teleporters, portals, ladders and doors on the way, the same
  const ridesReady = () => (ridesData ||= fetch("game/rides.json").then((r) => (r.ok ? r.json() : null)).catch(() => null)
    .then((raw) => readRides(raw, byId, ctx.graph)));

  const st = { info: null, to: null, from: null, routes: [], pick: 0, at: null }; // from: a spot chosen as the start
  const line = document.createElementNS(SVGNS, "g");
  line.setAttribute("class", "route trip");
  viewer.svg.append(line);
  const stops = document.createElement("div");
  stops.className = "route-stops";
  viewer.markers.append(stops);
  const menu = $("ctxMenu"), card = $("tripCard");

  const zoneName = (id) => (byId.get(id) ? nameOf(byId.get(id)) : String(id));
  const mapOf = (zone, map) => (table[zone] || []).find((m) => m.map === map);
  // the square of a game position, where the area has one map (more floors: which one is not known)
  const squareOf = (p) => (p && p.x != null && table[p.zone]?.length === 1 ? gridOf(...toPicture(table[p.zone][0], p.x, p.z)) : "");

  // a spot from app.js spotAt: { zone, x, z } from the world map, { zone, map, px, py } from an area map
  async function placeOf(spot) {
    if (spot.px == null) return { ...spot, grid: spot.grid || squareOf(spot) };
    await tableReady;
    const m = mapOf(spot.zone, spot.map);
    const [x, z] = m ? fromPicture(m, spot.px, spot.py) : [null, null];
    return { ...spot, x, z, grid: gridOf(spot.px, spot.py) };
  }
  const spotName = (s) => `${s.name ? `${s.name} · ` : ""}${zoneName(s.zone)}${s.grid ? ` (${s.grid})` : ""}`;

  // where the ways start: the spot you chose, else you (or where you were last seen)
  function origin() {
    if (st.from) return st.from;
    const me = st.info?.me;
    return me && byId.has(me.zone) ? { zone: me.zone, x: me.x, y: me.y, z: me.z, map: me.map, grid: me.grid } : null;
  }

  // ---- the right-click menu ----
  const closeMenu = () => (menu.hidden = true);
  document.addEventListener("contextmenu", (ev) => {
    const spot = ctx.spotAt(ev);
    if (!spot) {
      closeMenu();
      return;
    }
    ev.preventDefault();
    const mark = ev.target.closest(".kp"); // an NM or key place: it stays bright on the way there
    $("tip").hidden = true; // the hover's words would show round the menu
    const nms = ctx.nmsHereText(spot.zone);
    menu.innerHTML = `<p>${esc(spotName({ ...spot, grid: spot.grid || (spot.px != null ? gridOf(spot.px, spot.py) : "") }))}</p>`
      + `<button type="button" role="menuitem" data-act="to">${esc(tr("tripSuggest"))}</button>`
      + `<button type="button" role="menuitem" data-act="from">${esc(tr("tripStartHere"))}</button>`
      + (nms ? `<button type="button" role="menuitem" data-act="nms" title="${esc(tr("nmsHereHint"))}">${esc(nms)}</button>` : "");
    menu.hidden = false;
    const r = menu.getBoundingClientRect();
    menu.style.left = `${Math.max(6, Math.min(window.innerWidth - r.width - 6, ev.clientX))}px`;
    menu.style.top = `${Math.max(6, Math.min(window.innerHeight - r.height - 6, ev.clientY))}px`;
    menu.onclick = async (e) => {
      const act = e.target.closest("[data-act]")?.dataset.act;
      if (!act) return;
      closeMenu();
      if (act === "nms") {
        ctx.openNms(spot.zone);
        return;
      }
      const at = await placeOf(spot);
      if (act === "from") {
        st.from = at;
        if (st.to) plan({ fly: true });
        else renderStartOnly();
      } else {
        if (at.px == null) ctx.closeInfo(); // picked on the world map: the map is needed for the line
        aimAt(at, mark);
      }
    };
  });
  function aimAt(at, mark = null) { // at: from placeOf
    st.to = at;
    setGoal(mark);
    ctx.clearAreaRoute();
    ctx.showPin(at.px != null ? { zone: at.zone, map: at.map, x: at.px, y: at.py, name: at.name || tr("tripDest"), grid: at.grid } : null);
    plan({ fly: true });
  }
  document.addEventListener("pointerdown", (ev) => {
    if (!menu.hidden && !menu.contains(ev.target)) closeMenu();
  }, true);
  window.addEventListener("keydown", (ev) => {
    if (ev.key !== "Escape" || menu.hidden) return;
    ev.stopPropagation();
    closeMenu();
  }, true);
  mapEl.addEventListener("wheel", closeMenu, { passive: true });

  function setGoal(el) {
    for (const old of mapEl.querySelectorAll(".trip-goal")) old.classList.remove("trip-goal");
    el?.classList.add("trip-goal");
  }

  // ---- working out the ways ----
  async function plan({ fly = false, keep = false } = {}) {
    await tableReady;
    const [walk, rides] = await Promise.all([walkReady(), ridesReady()]);
    if (!st.to) return; // closed while it loaded
    const from = origin();
    const was = keep ? st.routes[st.pick]?.sig : null;
    st.at = from;
    const can = st.info?.can;
    st.routes = from && st.to ? planRoutes({ zones: byId, graph: ctx.graph, points: travelPoints(st.info, ctx.keys), can, from, to: st.to, shown: ctx.shown(), walk, rides }) : [];
    st.adoulin = ctx.shown().has("soa");
    st.pick = Math.max(0, st.routes.findIndex((r) => r.sig === was));
    render();
    draw();
    if (fly) flyTo();
  }

  // ---- the words ----
  const duration = (s) => (s < 90 ? tr("tripSeconds", { n: Math.max(5, Math.round(s / 5) * 5) }) : tr("tripMinutes", { n: Math.round(s / 60) }));
  const wayName = (kind) => tr(`way${kind[0].toUpperCase()}${kind.slice(1)}`);
  const netName = (kind) => tr(`k_${kind}`);
  // one step that is not walking, in a few words (the route's name is made of these)
  function actName(leg) {
    if (leg.type === "tp") return netName(leg.way);
    if (leg.type === "crag" || leg.type === "warp") return leg.name;
    return wayName(leg.way);
  }
  // a teleporter, door or ladder on the way: its word, and where it is or lands you ("Map 4, F-10")
  const rideName = (leg) => tr(`ride_${leg.way}`);
  const squareAt = (zone, at) => [ctx.floorName(zone, at.map), at.grid].filter(Boolean).join(", ");
  const routeName = (r) => [...new Set(r.legs.filter((l) => l.type !== "walk" && l.type !== "ride" && l.way !== "entry").map(actName))].join(" + ") || tr("tripOnFoot");
  const pointName = (p) => `${p.name}${p.grid ? ` (${p.grid})` : ""}`;
  function routeHint(r) {
    const last = [...r.legs].reverse().find((l) => l.point);
    const ride = [...r.legs].reverse().find((l) => l.point || l.type === "warp" || l.type === "link");
    if (ride && !ride.point) return tr("tripArrive", { a: zoneName(ride.to.zone) });
    if (last) return tr("tripVia", { p: pointName(last.point), a: zoneName(last.point.zone) });
    const zones = zonesThrough(r.legs).map(zoneName);
    return zones.length ? tr("tripThrough", { a: zones.length > 3 ? `${zones.slice(0, 3).join(", ")}…` : zones.join(", ") }) : "";
  }
  // the exit to take: the square of the zone line's mark nearest where it is in the game
  function exitSquare(hop) {
    const rows = exitsTowards(ctx.exits, hop.from, hop.to);
    if (hop.x == null) return [...new Set(rows.map((e) => e[4]).filter(Boolean))].join(", ");
    let best = "", near = Infinity;
    for (const e of rows) {
      const m = mapOf(hop.from, e[1]);
      if (!m) continue;
      const [x, z] = fromPicture(m, e[2], e[3]);
      const d = Math.hypot(x - hop.x, z - hop.z);
      if (d < near) [near, best] = [d, e[4]];
    }
    return best || squareOf({ zone: hop.from, x: hop.x, z: hop.z });
  }
  function walkTitle(next) {
    if (!next) return tr("tripWalkDest");
    if (next.at) return tr("tripWalkTo", { p: next.at.name, a: zoneName(next.at.zone) });
    if (next.type === "ride") {
      const at = squareAt(next.from.zone, next.spot);
      return tr("tripWalkTo", { p: `${rideName(next)}${at ? ` (${at})` : ""}`, a: zoneName(next.from.zone) });
    }
    if (next.type === "link") return tr("tripWalkTo", { p: tr(`tripAt_${next.way}`), a: zoneName(next.from.zone) });
    if (next.type === "way" && next.way !== "entry") return tr("tripWalkTo", { p: wayName(next.way), a: zoneName(next.from.zone) });
    return tr("tripWalkDest");
  }
  function stepOf(leg, i, legs) {
    const time = duration(leg.time);
    if (leg.type === "walk") {
      const way = leg.hops.map((h) => {
        const g = exitSquare(h);
        return `${zoneName(h.from)}${g ? ` (${tr("tripExit", { g })})` : ""} → `;
      }).join("") + (leg.hops.length ? zoneName(leg.hops.at(-1).to) : "");
      return [walkTitle(legs[i + 1]), [way, time].filter(Boolean).join(" · ")];
    }
    if (leg.type === "tp") return [tr("tripTp", { k: netName(leg.way), a: zoneName(leg.point.zone) }), `${pointName(leg.point)} · ${time}`];
    if (leg.type === "warp") return [tr(leg.by === "spell" ? "tripCast" : "tripUse", { n: leg.name }), `${tr("tripWarpHome", { a: zoneName(leg.to.zone) })} · ${time}`];
    if (leg.type === "link") {
      const title = { outpost: "tripOutpost", outpost_home: "tripOutpost_home", runic: "tripRunic" }[leg.way];
      return [tr(title, { a: zoneName(leg.to.zone) }), time];
    }
    if (leg.type === "crag") return [tr(leg.by === "spell" ? "tripCast" : "tripUse", { n: leg.name }), `${tr("tripCragTo", { a: zoneName(leg.point.zone) })} · ${time}${leg.by === "spell" && leg.learned === false ? ` · ${tr("tripLearned")}` : ""}`];
    const dest = zoneName(leg.to.zone);
    if (leg.type === "ride") {
      const at = squareAt(leg.to.zone, leg.land);
      const a = leg.to.zone !== leg.from.zone ? `${dest}${at ? ` (${at})` : ""}` : at || dest;
      const more = [leg.need && tr(`tripNeed_${leg.need}`), leg.note && tr(`rideNote_${leg.note}`)];
      return [tr("tripTake", { w: rideName(leg), a }), [time, ...more].filter(Boolean).join(" · ")];
    }
    const note = leg.need ? tr(`tripNeed_${leg.need}`) : leg.way === "maw" ? tr("tripMawNote") : "";
    const title = leg.way === "entry" ? tr("tripEnter", { a: dest }) : tr("tripTake", { w: wayName(leg.way), a: dest });
    return [title, [time, note].filter(Boolean).join(" · ")];
  }

  function renderStartOnly() {
    card.hidden = false;
    card.innerHTML = head(tr("tripTitle")) + startLine() + `<p class="note">${esc(tr("tripPickDest"))}</p>`;
    place();
  }
  const head = (title) => `<div class="trip-head"><h3>${esc(title)}</h3><button type="button" class="nm-close" data-trip="close" aria-label="${esc(tr("close"))}">×</button></div>`;
  function startLine() {
    const from = origin();
    const mine = st.info?.me;
    const text = st.from ? spotName(st.from) : from ? (st.info?.away ? tr("tripLastSeen", { a: spotName(from) }) : tr("tripYou", { a: spotName(from) })) : tr("tripNowhere");
    return `<p class="trip-from"><span>${esc(tr("tripFrom"))}</span> ${esc(text)}${st.from && mine ? ` <button type="button" class="link-btn" data-trip="me">${esc(tr("tripUseMe"))}</button>` : ""}</p>`;
  }

  function render() {
    if (!st.to) return;
    const rows = st.routes.map((r, i) => {
      const on = i === st.pick;
      const needs = [...r.needs.map((n) => tr(`tripNeed_${n}`)), ...(r.legs.some((l) => l.blind) ? [tr("tripBlind")] : [])].join(", ");
      const steps = !on ? "" : `<ol class="route-steps">${r.legs.map((l, j) => {
        const [title, how] = stepOf(l, j, r.legs);
        return `<li data-leg="${j}"><span class="r-n">${j + 1}</span><span class="r-txt"><b>${esc(title)}</b><span class="r-how">${esc(how)}</span></span></li>`;
      }).join("")}<li data-leg="end"><span class="r-n end">★</span><span class="r-txt"><b>${esc(spotName(st.to))}</b></span></li></ol>`;
      return `<li class="trip-way${on ? " on" : ""}"><button type="button" data-trip="pick" data-i="${i}" aria-expanded="${on}">`
        + `<span class="trip-rank">${i + 1}</span><span class="trip-name"><b>${esc(routeName(r))}</b><small>${esc(routeHint(r))}</small>${needs ? `<small class="trip-need">${esc(needs)}</small>` : ""}</span>`
        + `<span class="trip-time">${esc(duration(r.time))}</span></button>${steps}</li>`;
    }).join("");
    const notes = travelNotes(st.info, tr);
    notes.push(tr("tripEstimate"));
    card.hidden = false;
    card.innerHTML = head(tr("tripTo", { a: spotName(st.to) })) + startLine()
      + (rows ? `<ol class="trip-ways">${rows}</ol>` : `<p class="note">${esc(tr(origin() ? "tripNone" : "tripNowhereHint"))}</p>`)
      + (rows ? `<label class="check trip-fade" title="${esc(tr("tip_routeFade"))}"><input type="checkbox" data-trip="fade"${ctx.look.fade ? " checked" : ""}> <span>${esc(tr("routeFade"))}</span></label>` : "")
      + notes.map((n) => `<p class="note">${esc(n)}</p>`).join("");
    place();
  }

  // beside the info card when that is open, else in the corner; over the large area map, under its buttons
  function place() {
    const info = $("info"), big = !$("lightbox").hidden;
    const beside = !info.hidden && window.innerWidth > 720 && !big;
    const inBig = big && window.innerWidth > 720 ? window.innerWidth - $("lbBox").getBoundingClientRect().right : 0;
    card.style.right = beside ? `${Math.round(window.innerWidth - info.getBoundingClientRect().left) + 8}px` : inBig ? `${Math.round(inBig) + 12}px` : "";
    const bar = big && window.innerWidth > 720 ? $("lbClose").parentElement.getBoundingClientRect().bottom : 0;
    card.style.top = bar ? `${Math.round(bar) + 6}px` : "";
  }
  new ResizeObserver(place).observe($("info"));
  new MutationObserver(place).observe($("lightbox"), { attributes: true, attributeFilter: ["hidden"] });

  card.addEventListener("change", (ev) => {
    if (ev.target.dataset.trip === "fade") ctx.look.setFade(ev.target.checked);
  });
  $("routeFade").addEventListener("change", (ev) => { // the same choice on the Map page
    const box = card.querySelector("[data-trip='fade']");
    if (box) box.checked = ev.target.checked;
  });
  card.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-trip]");
    if (b?.dataset.trip === "close") return clear();
    if (b?.dataset.trip === "me") {
      st.from = null;
      if (st.to) plan({ fly: true });
      else clear();
      return;
    }
    if (b?.dataset.trip === "pick") {
      st.pick = Number(b.dataset.i);
      render();
      draw();
      flyTo();
      return;
    }
    const li = ev.target.closest("li[data-leg]");
    if (!li) return;
    const leg = st.routes[st.pick]?.legs[li.dataset.leg];
    const p = li.dataset.leg === "end" ? st.to : leg?.to || leg?.path?.at(-1);
    const at = p && spot(p);
    if (at) ctx.flyToBox({ x: at[0], y: at[1], w: 0, h: 0 }, 0.6, Math.max(viewer.view.s, 0.45));
  });

  // ---- the line on the world map ----
  const spot = (p) => (p && p.zone != null ? worldSpot(byId.get(p.zone), p.x, p.z, ctx.extOf(p.zone))?.at : null);
  const isMark = ([x, y]) => [...byId.values()].some((z) => !z.shape && z.at && z.at[0] === x && z.at[1] === y); // an area shown as a mark: it stays in sight
  let drawn = [];
  function draw() {
    const route = st.routes[st.pick];
    line.innerHTML = "";
    stops.innerHTML = "";
    drawn = [];
    mapEl.classList.toggle("has-trip", !!st.to && !!route);
    const start = st.to ? spot(origin()) : null;
    const end = st.to ? spot(st.to) : null;
    ctx.look.way("trip", st.to && route ? wayZones(route.legs, origin()?.zone, st.to.zone) : null);
    let at = start;
    const paths = [];
    const marks = [];
    for (const [i, leg] of (route?.legs || []).entries()) {
      if (leg.type === "walk") {
        const pts = [at, ...leg.path.map(spot)].filter(Boolean).filter((p, j, a) => !j || p[0] !== a[j - 1][0] || p[1] !== a[j - 1][1]);
        if (pts.length > 1) paths.push(["", smoothPath(pts)]);
        at = pts.at(-1) || at;
        continue;
      }
      const to = spot(leg.to);
      if (!to) continue; // Warp: where your home point is, is not known; the teleport after it draws the whole hop
      const from = spot(leg.from) || at;
      const cls = leg.way === "boat" || leg.way === "airship" ? "k-boat" : "k-portal";
      if (from && Math.hypot(from[0] - to[0], from[1] - to[1]) > 0.5) paths.push([cls, linkPath(from, to, null, 0.18)]);
      // (a teleporter inside an area has no number of its own: they would lie on top of each other)
      if (leg.type !== "ride" || leg.to.zone !== leg.from?.zone) marks.push([to, i + 1]);
      at = to;
    }
    line.innerHTML = routeLines(paths);
    const stop = (p, cls, text) => `<span class="route-stop ${cls}${isMark(p) ? " at-dot" : ""}" data-left="${p[0]}" data-top="${p[1]}">${text}</span>`;
    stops.innerHTML = (start ? stop(start, "start", "") : "") + marks.map(([p, n]) => stop(p, "", n)).join("") + (end ? stop(end, "end", "★") : "");
    for (const el of stops.children) {
      el.style.left = `${el.dataset.left}px`;
      el.style.top = `${el.dataset.top}px`;
    }
    drawn = [start, end, ...marks.map(([p]) => p), ...(route?.legs || []).flatMap((l) => (l.path || []).map(spot))].filter(Boolean);
  }
  function flyTo() {
    if (!drawn.length || !$("lightbox").hidden) return;
    const xs = drawn.map((p) => p[0]), ys = drawn.map((p) => p[1]);
    const x = Math.min(...xs), y = Math.min(...ys);
    ctx.flyToBox({ x, y, w: Math.max(...xs) - x, h: Math.max(...ys) - y }, 0.72, 0.6);
  }

  function clear() {
    st.to = null;
    st.from = null;
    st.routes = [];
    card.hidden = true;
    setGoal(null);
    ctx.showPin(null);
    draw();
  }

  return {
    clear,
    // the ways to a spot picked elsewhere in the monitor; true when you are in that area already
    async goTo(spot) {
      st.from = null; // from you, not from a start chosen before
      const near = origin()?.zone === spot.zone;
      aimAt(await placeOf(spot));
      return near;
    },
    // the card's area names are written when it is drawn: draw it again in the other language
    applyLanguage() {
      if (card.hidden) return;
      if (st.to) render();
      else renderStartOnly();
    },
    // the map's expansion buttons changed: Adoulin's waypoints go with Seekers of Adoulin's
    shownChanged() {
      if (st.to && st.adoulin !== ctx.shown().has("soa")) plan({ keep: true });
    },
    // from the live layer every few seconds: { me, away, marks, can }
    update(info) {
      const changed = JSON.stringify([st.info?.marks, st.info?.can]) !== JSON.stringify([info.marks, info.can]);
      st.info = info;
      if (!st.to) return;
      const now = origin(), was = st.at;
      const moved = !st.from && now && (!was || now.zone !== was.zone || Math.hypot(now.x - was.x, now.z - was.z) > MOVED);
      if (changed || moved) plan({ keep: true });
    },
  };
}
