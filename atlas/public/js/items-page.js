// The Items page of the panel (monitor 2.82.0, user: "picking an item and it'll highlight which enemies + areas have
// it", "the items could be more organized"): shelves -> sections -> items; an item's card (where it drops, best place
// first, with a Treasure Hunter switch); its monsters on the world map through the monster library's badges, with the
// chance in each area; and "Drops here" on an area's card. Data: game/drops.json, fetched the first time it is
// needed. Logic in drops.js (DOM-free); the page's markup in index.html.
import { SHELVES, SHELF, catalogue, shelfCounts, filterItems, whereItDrops, areaDrops, isGear, JOBS } from "./drops.js";
import { iconHtml, itemTipHtml, itemWord, typeText, gearText, pct, RARE, EX } from "./items.js";

const STORE = "atlas:items:v1";
const PAGE = 80;
// one line drawing per shelf (24 x 24, stroked by CSS)
const SHELF_ICON = {
  weapon: "M14.5 3.5h6v6l-9 9-6-6zM8 16l-4 4M3 17l4 4",
  armour: "M4 14a8 8 0 0 1 16 0v4h-5v-4H9v4H4z",
  acc: "M12 21a6 6 0 1 0 0-12 6 6 0 0 0 0 12zM9 6l3-3 3 3-3 3z",
  craft: "M4 20l8.5-8.5M10 7l4-4 7 7-4 4z",
  food: "M3 11h18a9 9 0 0 1-18 0zM8 8c0-2 2-2 2-4M13 8c0-2 2-2 2-4",
  magic: "M6 4h11a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6M9 9h7M9 13h7",
  pop: "M8 20a4.5 4.5 0 1 1 0-9 4.5 4.5 0 0 1 0 9zM11 12l9-9M17 6l3 3M14.5 8.5l2 2",
  token: "M12 3l2.6 5.3 5.9.9-4.2 4.1 1 5.8L12 16.4l-5.3 2.7 1-5.8-4.2-4.1 5.9-.9z",
  other: "M3 8l9-5 9 5v8l-9 5-9-5zM3 8l9 5 9-5M12 13v8",
};
const shelfSvg = (key) => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${SHELF_ICON[key]}"/></svg>`;

export function setupItems(ctx) {
  const { state, byId, zones, lib, esc, tr, nameOf, select } = ctx;
  const $ = (id) => document.getElementById(id);
  const ja = () => state.lang === "ja";
  const lang = () => (ja() ? "ja" : "en");
  const api = { focus: null };

  // ---- what the page remembers (per browser) ----
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(STORE) || "{}") || {}; } catch { saved = {}; }
  const num = (v) => (v === null || v === undefined || v === "" || !Number.isFinite(Number(v)) ? null : Math.max(1, Math.min(99, Math.round(Number(v)))));
  const ui = {
    shelf: SHELF.has(saved.shelf) ? saved.shelf : "weapon",
    sub: typeof saved.sub === "string" ? saved.sub : null,
    job: JOBS.includes(saved.job) ? saved.job : "",
    lo: num(saved.lo), hi: num(saved.hi),
    order: ["mobs", "chance", "level", "name"].includes(saved.order) ? saved.order : "mobs",
    th: [0, 1, 2, 3, 4].includes(saved.th) ? saved.th : 0,
    query: "", shown: PAGE,
  };
  const save = () => {
    try {
      localStorage.setItem(STORE, JSON.stringify({ shelf: ui.shelf, sub: ui.sub, job: ui.job, lo: ui.lo, hi: ui.hi, order: ui.order, th: ui.th, item: api.focus }));
    } catch { /* storage blocked: the page still works */ }
  };

  // ---- data: game/drops.json, fetched once ----
  let data = null, list = [], byKey = new Map(), loading = null;
  const zonesOn = () => new Set(zones.filter((z) => state.exps.has(z.exp)).map((z) => z.id));
  function load() {
    loading ||= fetch("game/drops.json").then((r) => (r.ok ? r.json() : null)).catch(() => null).then((d) => {
      data = d?.items ? d : { items: {}, drops: {} };
      rebuild();
    });
    return loading;
  }
  function rebuild() {
    list = catalogue(data, zonesOn());
    byKey = new Map(list.map((it) => [it.key, it]));
  }
  const mainName = (it) => (ja() && it.ja) || it.en;
  const otherName = (it) => (ja() ? (it.ja ? it.en : "") : it.ja);
  const kindName = (s) => (ja() ? s.ja : s.en);
  const subName = (shelf, sub) => (SHELF.get(shelf).subs.find(([k]) => k === sub) || [])[ja() ? 2 : 1] || "";
  const tags = (info) => `${info.f & RARE ? `<span class="it-tag rare">${esc(itemWord("rare", lang()))}</span>` : ""}${info.f & EX ? `<span class="it-tag ex">${esc(itemWord("ex", lang()))}</span>` : ""}`;
  const lvText = (lo, hi) => (lo === hi ? `Lv${lo}` : `Lv${lo}-${hi}`);

  // ---- shelves, sections, filters ----
  function renderTools() {
    const counts = shelfCounts(list);
    $("itShelves").innerHTML = SHELVES.map((s) => {
      const on = !ui.query && ui.shelf === s.key;
      return `<button type="button" class="it-shelf${on ? " on" : ""}" data-shelf="${s.key}" aria-pressed="${on}">${shelfSvg(s.key)}`
        + `<span class="it-shelf-nm">${esc(kindName(s))}</span><span class="count">${counts.get(s.key) || 0}</span></button>`;
    }).join("");
    const s = SHELF.get(ui.shelf);
    if (ui.sub && !counts.get(`${s.key}/${ui.sub}`)) ui.sub = null;
    $("itSubs").hidden = !!ui.query;
    $("itSubs").innerHTML = `<button type="button" class="it-chip${ui.sub ? "" : " on"}" data-sub="" aria-pressed="${!ui.sub}">${esc(tr("itAll"))} <span class="count">${counts.get(s.key) || 0}</span></button>`
      + s.subs.filter(([k]) => counts.get(`${s.key}/${k}`)).map(([k]) => `<button type="button" class="it-chip${ui.sub === k ? " on" : ""}" data-sub="${k}" aria-pressed="${ui.sub === k}">${esc(subName(s.key, k))} <span class="count">${counts.get(`${s.key}/${k}`)}</span></button>`).join("");
    $("itGearRow").hidden = !ui.query && !isGear(ui.shelf);
    $("itClear").hidden = !(ui.job || ui.lo != null || ui.hi != null);
    for (const b of document.querySelectorAll("[data-it-order]")) b.setAttribute("aria-pressed", String(b.dataset.itOrder === ui.order));
  }
  function fillJobs() {
    $("itJob").innerHTML = `<option value="">${esc(tr("itAnyJob"))}</option>` + JOBS.map((j) => `<option value="${j}">${j}</option>`).join("");
    $("itJob").value = ui.job;
    $("itLo").value = ui.lo ?? "";
    $("itHi").value = ui.hi ?? "";
  }

  // ---- the item list ----
  function renderList() {
    const found = filterItems(list, { query: ui.query, shelf: ui.query ? null : ui.shelf, sub: ui.query ? null : ui.sub, job: ui.job, lo: ui.lo, hi: ui.hi, order: ui.order });
    const s = SHELF.get(ui.shelf);
    $("itHead").textContent = ui.query ? tr("itSearchCount", { n: found.length })
      : `${kindName(s)}${ui.sub ? ` › ${subName(s.key, ui.sub)}` : ""} · ${tr("itCount", { n: found.length })}`;
    if (!found.length) {
      $("itList").innerHTML = `<p class="empty">${esc(tr("itNone"))}</p>`;
      return;
    }
    let html = "", lastShelf = null;
    for (const it of found.slice(0, ui.shown)) {
      if (ui.query && it.shelf !== lastShelf) {
        lastShelf = it.shelf;
        html += `<h4 class="it-grp">${shelfSvg(it.shelf)}${esc(kindName(SHELF.get(it.shelf)))}</h4>`;
      }
      html += rowHtml(it);
    }
    if (found.length > ui.shown) html += `<button type="button" class="link-btn mob-page" id="itMore">${esc(tr("mobMore", { n: Math.min(PAGE, found.length - ui.shown) }))}</button>`;
    $("itList").innerHTML = html;
  }
  function rowHtml(it) {
    const mobs = new Set(it.rows.map((r) => `${r[0]}|${r[1]}`)).size;
    const areas = new Set(it.rows.map((r) => r[0])).size;
    const lv = it.info.lv && isGear(it.shelf) ? `Lv${it.info.lv} · ` : "";
    const other = otherName(it);
    return `<button type="button" class="it-row${api.focus === it.key ? " sel" : ""}" data-item="${esc(it.key)}">${iconHtml(it.info, "iicon it-ico")}`
      + `<span class="it-nm"><span class="it-main">${esc(mainName(it))}${tags(it.info)}</span>${other ? `<small>${esc(other)}</small>` : ""}</span>`
      + `<span class="it-meta">${esc(lv)}${esc(tr("itMobs", { n: mobs }))}<br>${esc(tr("itAreas", { n: areas }))}</span></button>`;
  }

  // ---- one item: its card, and its monsters on the world map ----
  function pick(key, { fly = true } = {}) {
    if (!byKey.has(key)) return;
    api.focus = key;
    save();
    for (const el of $("itList").querySelectorAll(".it-row")) el.classList.toggle("sel", el.dataset.item === key);
    renderCard();
    focusOnMap(fly);
  }
  function unfocus() {
    if (!api.focus) return;
    api.focus = null;
    save();
    $("itCard").hidden = true;
    $("itFocus").hidden = true;
    lib.setFocusItem(null);
    for (const el of $("itList").querySelectorAll(".it-row.sel")) el.classList.remove("sel");
  }
  api.unfocus = unfocus;
  function focusOnMap(fly) {
    const it = byKey.get(api.focus);
    if (!it) return;
    const byName = new Map(), best = new Map();
    for (const [zone, name] of it.rows) (byName.get(name) || byName.set(name, new Set()).get(name)).add(zone);
    for (const a of whereItDrops(it.rows, ui.th)) best.set(a.zone, a.best);
    const n = lib.setFocusItem({ byName, chanceOf: (zone) => pct(best.get(zone) || 0) }, { fly });
    $("itFocus").hidden = false;
    $("itFocus").innerHTML = `${iconHtml(it.info, "iicon")}<span>${esc(tr("itOnMap", { i: mainName(it), m: n, a: best.size }))}</span> <button type="button" class="link-btn" id="itUnfocus">${esc(tr("mobClear"))}</button>`;
  }
  function renderCard() {
    const it = byKey.get(api.focus);
    const card = $("itCard");
    if (!it) { card.hidden = true; return; }
    const info = it.info, other = otherName(it);
    const desc = (ja() && info.dj) || info.de || "";
    const gear = gearText(info, lang());
    const where = whereItDrops(it.rows, ui.th);
    card.hidden = false;
    card.innerHTML = `<div class="it-card-top">${iconHtml(info, "iicon it-big")}<div class="it-card-names"><b>${esc(mainName(it))}</b>${other ? `<span class="itip-sub">${esc(other)}</span>` : ""}`
      + `<span class="it-kind">${esc(typeText(info, lang()))} ${tags(info)}</span>${gear ? `<span class="it-gear">${esc(gear)}</span>` : ""}</div>`
      + `<button type="button" class="icon-btn it-close" id="itClose" title="${esc(tr("close"))}" aria-label="${esc(tr("close"))}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>`
      + (desc ? `<p class="it-desc">${esc(desc)}</p>` : "")
      + `<div class="lv-row it-th-row"><span>${esc(tr("itTh"))}</span><div class="seg seg-sm" role="group" aria-label="${esc(tr("itTh"))}">${[0, 1, 2, 3, 4].map((t) => `<button type="button" data-th="${t}" aria-pressed="${ui.th === t}">${t ? `TH${t}` : "0"}</button>`).join("")}</div></div>`
      + `<h3 class="it-where-h">${esc(tr("itWhere"))} <span class="count">${esc(tr("itAreas", { n: where.length }))}</span></h3><p class="mob-hint">${esc(tr("itWhereNote"))}</p>`
      + `<ol class="it-where">${where.map((a, i) => {
        const z = byId.get(a.zone);
        return `<li><button type="button" class="it-area" data-goto="${a.zone}" data-exp="${z?.exp || ""}"><span class="it-rank">${i + 1}</span><span class="sw"></span><span class="nm">${esc(z ? nameOf(z) : `#${a.zone}`)}</span><span class="it-best">${pct(a.best)}</span></button>`
          + `<ul>${a.rows.map((r) => {
            const e = lib.entryOf(r.name)?.areas.find((x) => x.zone === a.zone);
            return `<li><span class="nm">${esc(r.name)}</span><span class="meta">${e ? esc(`${lvText(e.lo, e.hi)} · ×${e.n}`) : ""}</span><span class="it-pct">${pct(r.chance)}</span></li>`;
          }).join("")}</ul></li>`;
      }).join("")}</ol>`;
  }

  // ---- events ----
  const relist = () => { ui.shown = PAGE; save(); renderTools(); renderList(); };
  $("itShelves").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-shelf]");
    if (!b) return;
    ui.shelf = b.dataset.shelf;
    ui.sub = null;
    ui.query = "";
    $("itQuery").value = "";
    relist();
  });
  $("itSubs").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-sub]");
    if (b) { ui.sub = b.dataset.sub || null; relist(); }
  });
  let qTimer = 0;
  $("itQuery").addEventListener("input", () => {
    clearTimeout(qTimer);
    qTimer = setTimeout(() => { ui.query = $("itQuery").value.trim(); relist(); }, 120);
  });
  $("itJob").addEventListener("change", () => { ui.job = $("itJob").value; relist(); });
  for (const id of ["itLo", "itHi"]) $(id).addEventListener("input", () => { ui.lo = num($("itLo").value); ui.hi = num($("itHi").value); relist(); });
  $("itClear").addEventListener("click", () => { ui.job = ""; ui.lo = ui.hi = null; fillJobs(); relist(); });
  $("itOrder").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-it-order]");
    if (b) { ui.order = b.dataset.itOrder; relist(); }
  });
  $("itList").addEventListener("click", (ev) => {
    if (ev.target.closest("#itMore")) { ui.shown += PAGE; renderList(); return; }
    const r = ev.target.closest("[data-item]");
    if (r) (api.focus === r.dataset.item ? unfocus() : pick(r.dataset.item));
  });
  $("itFocus").addEventListener("click", (ev) => { if (ev.target.closest("#itUnfocus")) unfocus(); });
  $("itCard").addEventListener("click", (ev) => {
    if (ev.target.closest("#itClose")) { unfocus(); return; }
    const t = ev.target.closest("[data-th]");
    if (t) { ui.th = Number(t.dataset.th); save(); renderCard(); focusOnMap(false); return; }
    const g = ev.target.closest("[data-goto]");
    if (g) select(Number(g.dataset.goto));
  });
  // the item's hover box (the NM card's), on the list
  const tip = $("itemTip");
  $("itList").addEventListener("pointerover", (ev) => {
    const r = ev.target.closest("[data-item]");
    const it = r && byKey.get(r.dataset.item);
    if (!it) { tip.hidden = true; return; }
    const best = Math.max(...it.rows.map((x) => x[2])) / 10;
    tip.innerHTML = itemTipHtml({ key: it.key, chance: best, chances: [best] }, data.items, lang(), esc);
    tip.hidden = false;
    const box = r.getBoundingClientRect();
    tip.style.left = `${Math.round(box.right + 10)}px`;
    tip.style.top = `${Math.round(Math.max(8, Math.min(box.top, window.innerHeight - tip.offsetHeight - 8)))}px`;
  });
  $("itList").addEventListener("pointerleave", () => (tip.hidden = true));

  // ---- the area card: what drops in this area ----
  api.areaSection = () => '<div id="itemArea" class="mob-area it-area-box"></div>';
  let areaOpen = false;
  api.renderArea = (z) => {
    if (!$("itemArea")) return;
    if (!data) $("itemArea").innerHTML = `<p class="note">${esc(tr("itLoading"))}</p>`;
    load().then(() => {
      const el = $("itemArea");
      if (!el) return;
      const groups = areaDrops(list, z.id);
      const n = groups.reduce((s, g) => s + g.items.length, 0);
      if (!n) { el.innerHTML = ""; return; }
      el.innerHTML = `<details class="pt-list it-here"${areaOpen ? " open" : ""}><summary>${esc(tr("itDropsHere", { n }))}</summary>`
        + groups.map((g) => `<h4 class="it-grp">${shelfSvg(g.shelf.key)}${esc(kindName(g.shelf))} <span class="count">${g.items.length}</span></h4><ul>`
          + g.items.map((x) => `<li data-item="${esc(x.it.key)}" tabindex="0">${iconHtml(x.it.info, "iicon")}<span class="nm">${esc(mainName(x.it))}</span>`
            + `<span class="meta">${esc(x.mobs.length > 1 ? `${x.mobs[0]} +${x.mobs.length - 1}` : x.mobs[0])}</span><span class="it-pct">${pct(x.best / 10)}</span></li>`).join("")
          + "</ul>").join("") + "</details>";
      el.querySelector("details").addEventListener("toggle", (ev) => (areaOpen = ev.target.open));
      const go = (li) => {
        const it = byKey.get(li.dataset.item);
        if (!it) return;
        ctx.showPanelTab("items");
        ui.shelf = it.shelf;
        ui.sub = it.sub;
        ui.query = "";
        $("itQuery").value = "";
        relist();
        pick(it.key, { fly: false });
        $("itList").querySelector(`[data-item="${CSS.escape(it.key)}"]`)?.scrollIntoView({ block: "nearest" });
      };
      if (el.dataset.wired) return; // the box is redrawn in place (language, expansions): its listeners stay
      el.dataset.wired = "1";
      el.addEventListener("click", (ev) => { const li = ev.target.closest("[data-item]"); if (li) go(li); });
      el.addEventListener("keydown", (ev) => { const li = ev.target.closest("[data-item]"); if (li && ev.key === "Enter") go(li); });
    });
  };

  // ---- hooks for app.js ----
  // the page opened: data in, lists drawn, the item picked before (on an earlier visit) shown again
  api.opened = () => load().then(() => {
    renderTools();
    renderList();
    if (api.focus && byKey.has(api.focus)) pick(api.focus, { fly: false });
  });
  // the expansions switched: their areas' drops in or out
  api.onFilters = () => {
    if (!data) return;
    rebuild();
    renderTools();
    renderList();
    if (api.focus && state.ptab === "items") { renderCard(); focusOnMap(false); }
  };
  api.applyLanguage = () => {
    fillJobs();
    if (!data) return;
    renderTools();
    renderList();
    if (api.focus && state.ptab === "items") { renderCard(); focusOnMap(false); }
  };

  fillJobs();
  if (typeof saved.item === "string") api.focus = saved.item;
  return api;
}
