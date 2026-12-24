// Where to hunt for your level (parts.js libraryPart): the ranked areas on the Monsters page, their prey on the world
// map, the map coloured by them, and how each monster checks at the level chosen. The sums are in hunt.js.
import { bbox } from "./catalog.js";
import { HUNT_COLORS, conOf, huntBand, rankHunting } from "./hunt.js";
import { ringOffsets, ringRadius } from "./mobs.js";

const HUNT_KINDS = new Set(["field", "dungeon"]);
const $ = (id) => document.getElementById(id);

// lib: app.js's shared things (ctx of library.js) and the library's own: api, byZone, badgeLayer, famByName, faceOf,
// lvText, num, setFocus, drawFocus, renderLibrary, spreadBadges, redrawArea
export function setupHunt(lib) {
  const { api, raw, zones, byId, mapEl, els, state, tr, esc, byZone, badgeLayer, famByName, faceOf, lvText, num, setFocus, spreadBadges } = lib;
  const saved = lib.saved || {};
  let focus = null; // the hunting area whose prey are on the map
  state.hunt = { lo: 10, hi: 15, mode: "solo" };
  if (saved.hunt && typeof saved.hunt === "object") {
    const lv = (v, d) => (Number.isFinite(Number(v)) ? Math.max(1, Math.min(99, Math.round(Number(v)))) : d);
    state.hunt = { lo: lv(saved.hunt.lo, 10), hi: lv(saved.hunt.hi, 15), mode: saved.hunt.mode === "party" ? "party" : "solo" };
  }

  // ---- how a monster checks at the hunting level (only while the hunting box is open or colours the map) ----
  const huntActive = () => $("huntBox").open || state.group === "hunt";
  const player = () => Math.round((state.hunt.lo + state.hunt.hi) / 2);
  const conFor = (lo, hi) => (huntActive() ? conOf(raw.exp, player(), Math.round((lo + hi) / 2)) : null);

  // (monitor 2.50.0, user: "click on where to hunt camp, should show like Mon lib, all the mons will be shown on that
  // area in big map") a hunting area's prey on the world map: a ring of badges round the area, one per monster
  function setFocusHunt(zone) {
    focus = zone;
    api.focus = null;
    api.focusFam = null;
    api.focusItem = null;
    lib.renderLibrary();
    renderHunt();
    lib.drawFocus();
  }
  // the ring on the map: true when it was drawn
  function drawFocus() {
    const h = huntRank.list.find((x) => x.zone === focus);
    const z = byId.get(focus);
    if (!h || !z) return false;
    const prey = h.prey;
    mapEl.classList.add("mob-focus");
    badgeLayer.classList.remove("fam-mode");
    badgeLayer.classList.add("ring-mode");
    for (const el of els.get(z.id) || []) el.classList.add("mob-in");
    $("mobFocus").hidden = false;
    $("mobFocus").innerHTML = `<span>${esc(tr("mobHuntOnMap", { a: lib.nameOf(z), n: prey.length, l: lvText(state.hunt.lo, state.hunt.hi) }))}</span> <button type="button" class="link-btn" id="mobUnfocus">${esc(tr("mobClear"))}</button>`;
    $("mobUnfocus").addEventListener("click", () => setFocus(null));
    if (!z.at || !prey.length) return true;
    // (2.50.2, user: "smaller circle, more compact and show on the middle of map") the ring round the middle of the
    // area (the point the view centres on), small badges, a tight oval wider than tall (the tags are wide and short)
    const box = z.shape ? bbox(z.shape) : null;
    const mid = box ? [box.x + box.w / 2, box.y + box.h / 2] : z.at;
    const offs = prey.length === 1 ? [[0, 0]]
      : ringOffsets(prey.length, ringRadius(prey.length, 58)).map(([x, y]) => [Math.round(x * 1.25), Math.round(y * 0.66)]);
    badgeLayer.innerHTML = prey.map((p, i) => {
      const e = { name: p.name, fam: famByName.get(p.name), eco: p.eco };
      return `<span class="mob-badge${prey.length > 1 ? " ring" : ""}" data-zone="${z.id}" data-names="${esc(p.name)}" data-n="${p.n}" data-left="${mid[0]}" data-top="${mid[1]}" data-rx="${offs[i][0]}" data-ry="${offs[i][1]}">${faceOf(e)}`
        + `<span class="mb-tag"><span class="con con-${p.con}" title="${esc(tr(`con_${p.con}`))}"></span><span class="mb-names">${esc(p.name)}</span> <b>${esc(lvText(p.lo, p.hi))}</b></span><span class="mb-n">×${p.n}</span></span>`;
    }).join("");
    for (const b of badgeLayer.children) {
      b.style.left = `${b.dataset.left}px`;
      b.style.top = `${b.dataset.top}px`;
      b.style.setProperty("--rx", `${b.dataset.rx}px`);
      b.style.setProperty("--ry", `${b.dataset.ry}px`);
    }
    spreadBadges();
    return true;
  }

  // ======== where to hunt ========
  const huntRank = { list: [], best: 0, band: new Map() };
  function rank() {
    const ok = (id) => {
      const z = byId.get(id);
      return !!z && state.exps.has(z.exp) && HUNT_KINDS.has(z.kind);
    };
    huntRank.list = rankHunting(byZone, raw.exp, state.hunt.lo, state.hunt.hi, state.hunt.mode, ok);
    huntRank.best = huntRank.list[0]?.score || 0;
    huntRank.band = new Map(huntRank.list.map((h) => [h.zone, huntBand(h.score, huntRank.best)]));
    for (const z of zones) z.hunt = `hb${huntRank.band.get(z.id) || 0}`;
    lib.onRanked?.();
  }
  // (1.22.0) the live layer: the ranking, and your level from the game
  api.huntTop = () => huntRank.list;
  api.setHuntLevel = (lo, hi = lo) => {
    if (state.hunt.lo === lo && state.hunt.hi === hi) return;
    state.hunt = { ...state.hunt, lo, hi };
    $("huntLo").value = String(lo);
    $("huntHi").value = String(hi);
    huntChanged();
  };
  function renderHunt() {
    rank();
    for (const b of document.querySelectorAll("[data-hunt]")) b.setAttribute("aria-pressed", String(b.dataset.hunt === state.hunt.mode));
    if (!$("huntBox").open) return;
    const top = huntRank.list.slice(0, 15);
    $("huntList").innerHTML = top.length ? top.map((h, i) => {
      const z = byId.get(h.zone);
      const prey = h.prey.slice(0, 4).map((p) => `<span class="prey" title="${esc(tr(`con_${p.con}`))}"><span class="con con-${p.con}"></span>${esc(p.name)} <span class="meta">${esc(lvText(p.lo, p.hi))} ×${p.n}</span></span>`).join("");
      const exp = h.prey[0]?.exp ? tr("huntExp", { e: h.prey[0].exp }) : "";
      const best = h.best[0] != null ? tr("huntBest", { a: h.best[0], b: h.best[1] }) : "";
      const danger = h.danger.length ? `<span class="hunt-danger">${esc(tr("huntDanger", { x: h.danger.slice(0, 3).join(", ") }))}</span>` : "";
      return `<li data-hunt-zone="${h.zone}"${focus === h.zone ? ' class="sel"' : ""}><span class="hunt-n" data-gc="${HUNT_COLORS[huntRank.band.get(h.zone)]}">${i + 1}</span><div class="hunt-body"><button type="button" class="link-btn goto" data-goto="${h.zone}" data-exp="${z.exp}"><span class="sw"></span>${esc(lib.nameOf(z))}</button><div class="hunt-prey">${prey}</div><div class="hunt-meta">${esc([best, exp].filter(Boolean).join(" · "))}${danger}</div></div></li>`;
    }).join("") : `<li class="empty">${esc(tr("huntNone"))}</li>`;
    lib.paint($("huntList"));
    if (focus != null) lib.drawFocus(); // (the prey change with the level)
  }
  // a click on a hunting area (its name opens the area as before) also shows its prey on the map; again to stop
  $("huntList").addEventListener("click", (ev) => {
    const li = ev.target.closest("[data-hunt-zone]");
    if (!li) return;
    const zone = Number(li.dataset.huntZone);
    const off = focus === zone && !ev.target.closest("[data-goto]");
    if (!ev.target.closest("[data-goto]")) lib.select(zone);
    setFocusHunt(off ? null : zone);
    const z = byId.get(zone);
    if (!off && z) setTimeout(() => lib.flyToBox(z.shape ? bbox(z.shape) : { x: z.at[0], y: z.at[1], w: 0, h: 0 }, 0.28, 0.5), 0);
  });
  const readHunt = () => {
    const lo = num($("huntLo")) || 1, hi = num($("huntHi")) || lo;
    state.hunt = { ...state.hunt, lo: Math.min(lo, hi), hi: Math.max(lo, hi) };
    huntChanged();
  };
  function huntChanged() {
    renderHunt();
    if (state.group === "hunt") lib.refreshGroup();
    lib.redrawPoints();
    lib.redrawArea();
    lib.saveSettings();
  }
  $("huntLo").addEventListener("change", readHunt);
  $("huntHi").addEventListener("change", readHunt);
  for (const b of document.querySelectorAll("[data-hunt]")) {
    b.addEventListener("click", () => {
      state.hunt = { ...state.hunt, mode: b.dataset.hunt };
      huntChanged();
    });
  }
  $("huntBox").addEventListener("toggle", () => {
    renderHunt();
    lib.redrawPoints();
    lib.redrawArea();
  });
  $("huntMap").addEventListener("change", (ev) => lib.setGroup(ev.target.checked ? "hunt" : lib.lastGroup()));
  api.groupChanged = () => ($("huntMap").checked = state.group === "hunt");

  return {
    settings: () => ({ hunt: state.hunt }),
    conFor,
    // the coloured dot after a monster's name; words: with what it means on pointing at it
    conMark(lo, hi, words) {
      const con = conFor(lo, hi);
      return con ? `<span class="con con-${con}"${words ? ` title="${esc(tr(`con_${con}`))}"` : ""}></span>` : "";
    },
    conLine(lo, hi) {
      const con = conFor(lo, hi);
      return con ? `<span class="tip-line"><span class="con con-${con}"></span>${esc(tr("conAt", { l: player(), c: tr(`con_${con}`) }))}</span>` : "";
    },
    listNote: () => (huntActive() ? tr("checkedAt", { l: player() }) : ""),
    focused: () => focus != null,
    clearFocus() {
      if (focus == null) return;
      focus = null;
      renderHunt();
    },
    drawFocus,
    onFilters() {
      renderHunt();
      if (state.group === "hunt") lib.refreshGroup();
    },
    applyLanguage: renderHunt,
    start() {
      $("huntBox").hidden = false;
      $("huntLo").value = String(state.hunt.lo);
      $("huntHi").value = String(state.hunt.hi);
      rank();
    },
  };
}
