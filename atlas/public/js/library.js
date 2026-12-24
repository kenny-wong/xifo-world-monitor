// The monster library, the hunting suggestions and the key places on the world map (HNMs, teleports).
// The words and sums are in mobs.js (DOM-free, tested); this wires them to the page. app.js passes what it shares.
import {
  BIG_KINDS, ECOSYSTEMS, FLAG, HUNT_COLORS, KEY_KINDS, areaMonsters, conOf, detectsOf, ecoName, expandMobs, huntBand,
  familyName, fitPoint, groupByFamily, iconOf, isAggro, isNm, keyPlaces, levelText, library, placeExp, placeOnShape, rankHunting, ringOffsets, ringRadius,
  itemWords, ringSlots, ringTurn, strongestByGroup, studyLinks, turned, VOID_MAP_TIER, voidLadder, voidSource,
} from "./mobs.js";
import { ordinals, unlockState } from "./unlocks.js";
import { WORDS, abyssiteName, expName } from "./i18n.js";
import { bbox } from "./catalog.js";
import { declutter, spreadBoxes } from "./labels.js";
import { edgePictures } from "./pic-edge.js";
import { nmKindName, span, spawnLines } from "./points.js";
import { dropRows, dropsHtml, itemTipHtml } from "./items.js";

const PAGE = 80; // library entries drawn at a time
const HUNT_KINDS = new Set(["field", "dungeon"]);
const TP_KINDS = new Set(["home", "guide", "crag", "maw", "waypoint"]);
const $ = (id) => document.getElementById(id);
const icon = (id, cls = "ico") => `<svg class="${cls}" aria-hidden="true"><use href="img/icons.svg#${id}"/></svg>`;

export function setupMonsters(ctx) {
  const { raw, zones, byId, viewer, mapEl, els, state, tr, esc } = ctx;
  const L = () => state.lang;
  // (monitor 2.46.0, user: "use its real image with size fitted into an icon", "the single monster icon to represent
  // the whole type") a monster's icon: its family's picture (game/fam/, tools/fetch_family_pics.py), else the drawn
  // family / ecosystem icon
  // (2.48.2) a monster of a mixed family ("unclassified") has a picture of its own (fam.json "mob"), looked up first
  const mobIcon = (fam, eco, cls = "mob-ico", name = null) => {
    const f = (name && ctx.fams?.mob?.[name]) || ctx.fams?.fam?.[fam];
    return f ? `<img class="${cls} fam-pic${f[2] === "cut" ? "" : " fam-box"}" src="game/fam/${encodeURIComponent(f[0])}" alt="" loading="lazy">`
      : icon(iconOf(fam, eco), `${cls} eco-${eco}`);
  };
  const api = { ok: false, focus: null };
  if (!raw?.zones) return api;
  api.ok = true;

  const rows = expandMobs(raw);
  const byZone = new Map();
  for (const r of rows) (byZone.get(r.zone) || byZone.set(r.zone, []).get(r.zone)).push(r);
  for (const list of byZone.values()) list.sort((a, b) => a.i - b.i);
  const familyOf = (sp) => raw.sp?.[sp] || ["", "other"];
  api.rowsOf = (id) => byZone.get(id) || [];
  api.has = (id) => byZone.has(id) || !!raw.zones[id];

  // per-area files: where each monster and teleport is on the area's maps
  const fileCache = new Map();
  api.zoneFile = (id) => {
    if (!raw.zones[id] && !keysByZone.has(id)) return Promise.resolve(null);
    if (!fileCache.has(id)) fileCache.set(id, fetch(`game/mobs/${id}.json`).then((r) => (r.ok ? r.json() : null)).catch(() => null));
    return fileCache.get(id);
  };

  // ---- settings: key places switched on, hunting level ----
  const saved = ctx.saved || {};
  state.kp = { hnm: true, pop: true, aby: false, void: false, home: false, guide: false, crag: false, maw: false, waypoint: false };
  if (saved.kp && typeof saved.kp === "object") {
    for (const k of KEY_KINDS) if (typeof saved.kp[k] === "boolean") state.kp[k] = saved.kp[k];
    // (before 1.19.0 the Abyssea NMs went with the pop NMs' switch: they stay as they were)
    if (typeof saved.kp.aby !== "boolean" && typeof saved.kp.pop === "boolean") state.kp.aby = saved.kp.pop;
  }
  state.hunt = { lo: 10, hi: 15, mode: "solo" };
  if (saved.hunt && typeof saved.hunt === "object") {
    const lv = (v, d) => (Number.isFinite(Number(v)) ? Math.max(1, Math.min(99, Math.round(Number(v)))) : d);
    state.hunt = { lo: lv(saved.hunt.lo, 10), hi: lv(saved.hunt.hi, 15), mode: saved.hunt.mode === "party" ? "party" : "solo" };
  }
  // how big the big NMs' pictures are on the world map (px, the slider in Key places)
  state.kpSize = Number.isFinite(Number(saved.kpSize)) ? Math.max(24, Math.min(80, Math.round(Number(saved.kpSize)))) : 50;
  // (monitor 2.48.0) the library's order: by level, or grouped by family (folded families kept for the visit)
  state.mobOrder = saved.mobOrder === "fam" ? "fam" : "lv";
  const foldedFams = new Set();
  api.settings = () => ({ kp: state.kp, hunt: state.hunt, kpSize: state.kpSize, mobOrder: state.mobOrder });

  // ---- how a monster checks at the hunting level (only while the hunting box is open or colours the map) ----
  const huntActive = () => $("huntBox").open || state.group === "hunt";
  const player = () => Math.round((state.hunt.lo + state.hunt.hi) / 2);
  api.conFor = (lo, hi) => (huntActive() ? conOf(raw.exp, player(), Math.round((lo + hi) / 2)) : null);
  api.player = player;

  // ======== key places on the world map ========
  // (the Voidwalker NMs: the map shows each area's boss, its card the whole ladder of the area)
  const allPlaces = keyPlaces(raw, (id) => byId.get(id)?.region === "Abyssea").filter((p) => byId.has(p.zone));
  const places = allPlaces.filter((p) => p.kind !== "void" || p.tier === VOID_MAP_TIER);
  // (monitor 2.100.0) which of its area's teleports of a kind each one is, to know whether you have unlocked it
  const nth = ordinals(places, (p) => `${p.zone}:${p.kind}`);
  places.forEach((p, i) => { p.nth = nth[i]; });
  const unlocked = (p) => (TP_KINDS.has(p.kind) ? unlockState(state.unlocks, p.zone, p.kind, p.nth) : null);
  api.paintUnlocks = () => {
    for (const { p, el } of kpEls) {
      const is = unlocked(p);
      el.classList.toggle("tp-yes", is === true);
      el.classList.toggle("tp-no", is === false);
    }
  };
  const keysByZone = new Map();
  for (const p of places) (keysByZone.get(p.zone) || keysByZone.set(p.zone, []).get(p.zone)).push(p);
  const kpLayer = document.createElement("div");
  kpLayer.className = "kp-layer";
  viewer.markers.append(kpLayer);
  // where each one goes: its exact spot when the area's drawing is fitted to the game's coordinates (zone.fit, or
  // for an Abyssea area its field's: zone.layoutFit), else inside the area's outline by the area's extent, else in a ring around its marker
  const ringN = new Map();
  for (const p of places) {
    const z = byId.get(p.zone);
    p.at = fitPoint(z.fit || z.layoutFit, p.x, p.z);
    p.exact = !!p.at && p.kind !== "void"; // a Voidwalker NM stands at one of many spots: its mark is the middle one
    if (!p.at && z.shape) p.at = placeOnShape(raw.zones[p.zone]?.ext, bbox(z.shape), z.shape, z.at, p.x, p.z);
    if (!p.at && z.at) ringN.set(p.zone, (ringN.get(p.zone) || 0) + 1);
  }
  // the big NMs are picture cards with their name: a ring that holds one is wider
  const isBig = (p) => BIG_KINDS.has(p.kind);
  const kindKey = (p) => (p.lesser ? "k_lesser" : `k_${p.kind}`);
  const ringBig = new Set(places.filter((p) => !p.at && isBig(p)).map((p) => p.zone));
  // (monitor 2.64.0) the stronger big NM of a ring takes its first slot (ringSlots): Za'Dha Adamantking over Diamond Quadav
  const ringList = new Map();
  for (const p of places) {
    const z = byId.get(p.zone);
    if (p.at || !z.at) continue;
    (ringList.get(p.zone) || ringList.set(p.zone, []).get(p.zone)).push(p);
  }
  for (const list of ringList.values()) {
    const slots = ringSlots(list, isBig);
    list.forEach((p, i) => {
      p.at = byId.get(p.zone).at;
      p.ring = slots[i];
    });
  }
  // the ring's radius follows the picture size
  const ringOff = (p) => ringOffsets(ringN.get(p.zone), ringBig.has(p.zone) ? ringRadius(ringN.get(p.zone), state.kpSize) : 20)[p.ring];
  // the ring around an area's marker is shared by the key places that are switched on, evenly spread and wide
  // enough for the pictures to stand clear of one another
  const ringNow = new Map(); // zone -> { list, offs, turn, big }: the ring as laid out (and turned, avoidRings)
  const setRing = (g) => g.list.forEach((k, i) => {
    const [dx, dy] = turned(g.offs[i], g.turn);
    k.el.style.setProperty("--dx", `${Math.round(dx)}px`);
    k.el.style.setProperty("--dy", `${Math.round(dy)}px`);
  });
  function layoutRings() {
    const byRing = new Map();
    for (const k of kpEls) {
      if (k.p.ring == null || !state.kp[k.p.kind]) continue;
      (byRing.get(k.p.zone) || byRing.set(k.p.zone, []).get(k.p.zone)).push(k);
    }
    ringNow.clear();
    for (const [zone, list] of byRing) {
      list.sort((a, b) => a.p.ring - b.p.ring); // (monitor 2.64.0) in slot order: the stronger big NM first (ringSlots)
      const big = list.some((k) => isBig(k.p));
      const g = { list, big, offs: ringOffsets(list.length, (big ? ringRadius(list.length, state.kpSize) : 20) + (byId.get(zone)?.kind === "dungeon" ? 8 : 0)), turn: 0 };
      ringNow.set(zone, g);
      setRing(g);
    }
  }
  // a ring of pictures that lands on a card fixed on the map (an HNM at its exact spot beside the marker) is turned
  // to its clearest side; run with the names' declutter, after the view settles
  function avoidRings() {
    const onScreen = (r) => r.width && r.right > 0 && r.bottom > 0 && r.left < innerWidth && r.top < innerHeight;
    const box = (r) => ({ x: r.left, y: r.top, w: r.width, h: r.height });
    const fixed = [];
    for (const k of kpEls) {
      if (!isBig(k.p) || k.p.ring != null || k.el.classList.contains("off") || k.el.classList.contains("live-hide")) continue;
      const r = k.el.getBoundingClientRect();
      if (onScreen(r)) fixed.push(box(r));
    }
    for (const m of viewer.markers.querySelectorAll(":scope > .marker.k-dungeon:not(.off)")) { // a card on a dungeon's badge hides what it says
      const r = m.getBoundingClientRect();
      if (onScreen(r)) fixed.push(box(r));
    }
    for (const g of ringNow.values()) {
      if (!g.big) continue;
      const shown = g.list.filter((k) => !k.el.classList.contains("off"));
      const rects = g.list.map((k) => k.el.getBoundingClientRect());
      if (!shown.length || !rects.some(onScreen)) continue;
      const cards = rects.map((r, i) => {
        const [ox, oy] = turned(g.offs[i], g.turn);
        return { cx: r.left + r.width / 2 - ox, cy: r.top + r.height / 2 - oy, w: r.width, h: r.height };
      });
      const turn = fixed.length ? ringTurn(cards, g.offs, fixed) : 0;
      if (turn !== g.turn) {
        g.turn = turn;
        setRing(g);
      }
      cards.forEach((c, i) => {
        const [ox, oy] = turned(g.offs[i], g.turn);
        if (c.w) fixed.push({ x: c.cx + ox - c.w / 2, y: c.cy + oy - c.h / 2, w: c.w, h: c.h });
      });
    }
  }
  // the strongest big NM of an area with several stands out (a star, a little larger, its name kept)
  // (within its region: the sky's is Kirin though it stands in the Shrine; Abyssea's areas each have their own)
  const regionOf = (p) => {
    const r = byId.get(p.zone)?.region;
    return r && r !== "Abyssea" ? r : null;
  };
  const groupOf = (p) => (regionOf(p) ? `r:${regionOf(p)}` : `z:${p.zone}`);
  // (picked among the NMs of the expansions shown, again whenever they change: with only the Original release on,
  // the wyrms and kings are hidden, so the star goes to the strongest left)
  const expShown = (p) => state.exps.has(placeExp(p, byId.get(p.zone)));
  let topOf = strongestByGroup(places.filter(expShown), groupOf);
  const isTop = (p) => topOf.get(groupOf(p)) === p;
  const topWhere = (p) => (regionOf(p) ? ctx.regionLabel?.(regionOf(p)) || regionOf(p) : ctx.nameOf(byId.get(p.zone)));
  const kpIcon = (p) => (isBig(p) ? iconOf(...familyOf(p.sp)) : `k-${p.kind}`);
  // pictures of the big NMs (game/pics.json from tools/fetch_pics.py: BG Wiki's screenshots), by name
  // ("cut": the monster cut out of its backdrop, shown bare; "box": a screenshot, shown framed)
  const picOf = (name) => {
    const f = ctx.pics?.nm?.[name];
    return f ? { src: `game/pics/${encodeURIComponent(f[0])}`, cut: f[3] === "cut" } : null;
  };
  // [site, url] a picture came from: BG Wiki, or another wiki named in pics.json "srcs" (FFXIclopedia: "ffx")
  const picSource = (name) => {
    const other = ctx.pics?.srcs?.[ctx.pics?.nm?.[name]?.[4]];
    return other || [ctx.pics?.src || "BG Wiki", ctx.pics?.url];
  };
  // (monitor 2.52.0) the picture of one of an area's monsters (by its row), for the area maps: a big NM's own, a mixed
  // family's monster's own, else its family's; null when only the drawn icon exists
  api.mobFace = (zoneId, rowIdx) => {
    const r = (byZone.get(zoneId) || []).find((x) => x.i === rowIdx);
    if (!r) return null;
    const pic = picOf(r.name);
    if (pic) return pic;
    const fam = ctx.fams?.mob?.[r.name] || ctx.fams?.fam?.[r.fam];
    return fam ? { src: `game/fam/${encodeURIComponent(fam[0])}`, cut: fam[2] === "cut" } : null;
  };
  // (monitor 2.53.0, user: "When opened full screen, show all monster name and icons, level range, spawn on the map")
  // every monster of an area with spawns on one floor of its map, for the big map's labels: where to stand (its spawn
  // spot nearest the middle of its spots there), its icon, its levels and spawns on that floor
  api.floorMobs = (zoneId, d, map) => {
    const rows = byZone.get(zoneId) || [];
    return areaMonsters(rows).map((m) => {
      const here = rows.filter((r) => m.rows.includes(r.i) && (d.mobs[r.i]?.p || []).some((q) => q[0] === map));
      const spots = here.flatMap((r) => d.mobs[r.i].p.filter((q) => q[0] === map));
      if (!spots.length) return null;
      const cx = spots.reduce((t, q) => t + q[1], 0) / spots.length;
      const cy = spots.reduce((t, q) => t + q[2], 0) / spots.length;
      const at = spots.reduce((b, q) => (Math.hypot(q[1] - cx, q[2] - cy) < Math.hypot(b[1] - cx, b[2] - cy) ? q : b));
      const levels = areaMonsters(here)[0].levels;
      return {
        name: m.name, rows: m.rows, nm: isNm(m), x: at[1], y: at[2], n: spots.reduce((t, q) => t + (q[3] || 1), 0),
        lv: levelText(levels), icon: mobIcon(m.fam, m.eco, "mob-ico", m.name), con: api.conFor(m.lo, m.hi),
        badges: badges(m.flags & ~FLAG.nm), // (A, L; an NM's name is coloured instead)
      };
    }).filter(Boolean);
  };
  api.picHtml = (name) => {
    const pic = picOf(name);
    // (a picture given by hand carries no wiki credit)
    const credit = ctx.pics?.nm?.[name]?.[4] === "given" ? "" : `<span class="tip-src">${esc(tr("picFrom", { src: picSource(name)[0] }))}</span>`;
    return pic ? `<img class="tip-pic${pic.cut ? " pic-cut" : ""}" src="${pic.src}" alt="" loading="lazy">${credit}` : "";
  };
  const kpEls = [];
  places.forEach((p, i) => {
    if (!p.at) return;
    const b = document.createElement("button");
    b.type = "button";
    const pic = isBig(p) ? picOf(p.name) : null;
    const look = !isBig(p) ? "" : pic ? (pic.cut ? " kp-card pic-cut" : " kp-card pic-box") : " kp-card pic-none";
    b.className = `kp kp-${p.kind}${TP_KINDS.has(p.kind) ? " kp-tp" : ""}${p.exact ? " exact" : ""}${look}${isTop(p) ? " kp-top" : ""}${p.lesser ? " kp-lesser" : ""}`;
    b.dataset.kp = String(i);
    b.style.left = `${p.at[0]}px`;
    b.style.top = `${p.at[1]}px`;
    if (p.ring != null) {
      const [dx, dy] = ringOff(p);
      b.style.setProperty("--dx", `${dx}px`);
      b.style.setProperty("--dy", `${dy}px`);
    }
    const face = pic ? `<img class="kp-pic" src="${pic.src}" alt="" loading="lazy" draggable="false">` : `<span class="kp-face">${icon(kpIcon(p), "kp-ico")}</span>`;
    b.innerHTML = isBig(p) ? `${face}<span class="kp-name"><b>${esc(tr(p.lesser ? "kpTag_lesser" : `kpTag_${p.kind}`))}</b>${esc(p.name)}</span>` : icon(kpIcon(p), "kp-ico");
    if (isBig(p)) b.setAttribute("aria-label", `${tr(kindKey(p))}: ${p.name}`);
    kpLayer.append(b);
    kpEls.push({ p, el: b, pic });
  });
  // (monitor 2.99.1) the outlines are drawn into the cut-out pictures (pic-edge.js), for the cards that are shown
  api.edgeSoon = edgePictures({
    size: () => state.kpSize,
    cards: () => kpEls.filter(({ el, pic }) => pic?.cut && !el.classList.contains("off") && !el.classList.contains("live-hide"))
      .map(({ p, el, pic }) => ({ el, src: pic.src, top: isTop(p), lesser: !!p.lesser, voidwalker: p.kind === "void", killed: el.classList.contains("live-killed") })),
  });
  window.addEventListener("resize", () => api.edgeSoon(300)); // (a browser zoom changes the screen's pixels)

  api.paintUnlocks(); // (the list may have come before the marks)

  // (1.22.0) the cards, for the live layer (live-ui.js): what is up, its timer, its kills
  api.kpList = () => kpEls;
  api.isBig = isBig;

  // the picture size slider
  function setKpSize(px, save) {
    state.kpSize = px;
    mapEl.style.setProperty("--kp-s", `${px}px`);
    $("kpSize").value = String(px);
    $("kpSizeOut").textContent = `${px} px`;
    if (kpEls.length) layoutRings();
    api.edgeSoon(150);
    api.declutterSoon?.();
    if (save) ctx.saveSettings();
  }
  $("kpSize").addEventListener("input", () => setKpSize(Number($("kpSize").value), true));
  setKpSize(state.kpSize, false);

  // the switches: one per kind there is, with how many
  const kindCount = Object.fromEntries(KEY_KINDS.map((k) => [k, places.filter((p) => p.kind === k).length]));
  function renderKeySwitches() {
    $("keyKinds").innerHTML = KEY_KINDS.filter((k) => kindCount[k]).map((k) => {
      const ico = k === "hnm" ? "f-wyrm" : k === "pop" || k === "aby" ? "k-nm" : `k-${k}`; // (void: k-void, an abyssite)
      return `<button type="button" class="kp-f kp-f-${k}" data-kpk="${k}" aria-pressed="${state.kp[k]}"><span class="kp-sw">${icon(ico, "kp-ico")}</span><span class="kp-f-nm">${esc(tr(`kp_${k}`))}</span><span class="count">${kindCount[k]}</span></button>`;
    }).join("");
  }
  $("keyKinds").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-kpk]");
    if (!b) return;
    state.kp = { ...state.kp, [b.dataset.kpk]: !state.kp[b.dataset.kpk] };
    b.setAttribute("aria-pressed", String(state.kp[b.dataset.kpk]));
    api.update();
    ctx.saveSettings();
  });
  $("keyBox").hidden = !places.length;

  // shown when its kind is on and its expansion is: an NM's own, as the World monitor counts it (Vrtra came with
  // Promathia though it lives in an Original area), else its area's (teleports hide when zoomed far out, in the
  // stylesheet).
  // The Cities / Dungeons / other switches don't hide them: key places have their own switches, and half the HNMs
  // (Serket in Garlaige Citadel...) live in dungeons.
  api.update = () => {
    topOf = strongestByGroup(places.filter(expShown), groupOf);
    for (const { p, el } of kpEls) {
      el.classList.toggle("off", !state.kp[p.kind] || !expShown(p));
      el.classList.toggle("kp-top", isTop(p));
    }
    layoutRings();
    api.edgeSoon();
    api.declutterSoon?.();
    if (api.focus || api.focusFam || api.focusItem) drawFocus();
  };

  // cards that overlap on screen: the one that matters more (an HNM, at its exact spot) keeps its name, the others
  // show only their picture (labels.js declutter, the same rule as the names on the map)
  let declutterTimer = 0;
  api.declutter = () => {
    avoidRings();
    spreadBadges();
    const cards = kpEls.filter(({ p, el }) => isBig(p) && !el.classList.contains("off") && !el.classList.contains("live-hide"));
    for (const { el } of cards) el.classList.remove("no-name");
    // zoomed in, every card keeps its name; farther out the names give way (and on the far band none show)
    if (mapEl.dataset.zoom === "near") return;
    const items = [];
    cards.forEach(({ p, el }, i) => {
      const r = el.getBoundingClientRect();
      if (!r.width || r.right < 0 || r.bottom < 0 || r.left > innerWidth || r.top > innerHeight) return;
      items.push({ key: i, x: r.left, y: r.top, w: r.width, h: r.height, prio: (p.lesser ? 0.3 : p.kind === "hnm" ? 2 : p.kind === "void" ? 0.8 : 1) + (p.exact ? 0.5 : 0) + (isTop(p) ? 3 : 0) + Math.min(0.4, (p.hp || 0) / 1e6) });
    });
    const shown = declutter(items, 2);
    for (const it of items) if (!shown.has(it.key)) cards[it.key].el.classList.add("no-name");
  };
  api.declutterSoon = () => {
    clearTimeout(declutterTimer);
    declutterTimer = setTimeout(api.declutter, 140);
  };

  // "Tier 3 · called with a blue abyssite"
  const vwTierKi = (p) => tr("vwTierKi", { n: p.tier, ki: abyssiteName(p.ki, L()) });
  function kpTip(p) {
    const z = byId.get(p.zone);
    const where = [ctx.nameOf(z), p.kind === "void" ? "" : p.grid].filter(Boolean).join(" · ");
    if (isBig(p)) {
      const [fam, eco] = familyOf(p.sp);
      const lv = p.lv ? `Lv${p.lv[0]}${p.lv[1] !== p.lv[0] ? `-${p.lv[1]}` : ""}` : "";
      const facts = [lv, p.hp ? `HP ${Number(p.hp).toLocaleString()}` : "", p.window ? `⟳ ${span(p.window, WORDS)}` : ""].filter(Boolean).join(" · ");
      const spot = `<span class="tip-kind">${esc(p.kind === "void" ? vwTierKi(p) : tr(p.exact ? "spotExact" : "spotNear"))}</span>`;
      return (api.picHtml(p.name) || `<span class="kp-tip-pic kp-${p.kind}">${mobIcon(fam, eco, "kp-ico")}</span>`) + `<b>${esc(p.name)}</b>`
        + `<span class="tip-kind">${esc(tr(kindKey(p)))} · ${esc(ecoName(eco, L()))}${fam ? ` · ${esc(fam.replace(/_/g, " "))}` : ""}</span>`
        + (facts ? `<span class="tip-line">${esc(facts)}</span>` : "")
        + (isTop(p) ? `<span class="tip-line nm-top">★ ${esc(tr("nmTop", { a: topWhere(p) }))}</span>` : "")
        + `${ctx.kpLiveTip?.(p) || ""}<span class="tip-kind">${esc(where)}</span>${spot}<span class="tip-kind">${esc(tr("kpClickNm"))}</span>`;
    }
    return `<span class="kp-tip-pic kp-${p.kind}">${icon(`k-${p.kind}`, "kp-ico")}</span><b>${esc(p.name)}</b>`
      + `<span class="tip-kind">${esc(tr(`k_${p.kind}`))}</span><span class="tip-kind">${esc(where)}</span>`
      + (unlocked(p) == null ? "" : `<span class="tip-line">${esc(tr(unlocked(p) ? "tpHave" : "tpMissing"))}</span>`)
      + `<span class="tip-kind">${esc(tr("kpClick"))}</span>`;
  }
  // app.js leaves the map's tooltip and clicks on key places to these
  api.kpAt = (target) => {
    const el = target?.closest?.(".kp");
    return el ? places[Number(el.dataset.kp)] : null;
  };
  api.kpTip = kpTip;
  const openArea = (p) => {
    ctx.select(p.zone);
    ctx.focusPlace({ kind: p.kind, name: p.name });
  };
  // a click on a big NM pins a card with everything known about it; other key places open their area
  api.kpClick = (p, el) => {
    if (!isBig(p)) return openArea(p);
    if (!nmCard.hidden && nmShown === p) return closeNm();
    openNm(p, el);
  };

  // ======== the pinned card of a big NM ========
  const nmCard = $("nmCard");
  let nmShown = null;
  function closeNm() {
    nmCard.hidden = true;
    hideItemTip();
    nmShown = null;
    for (const { el } of kpEls) el.classList.remove("pinned");
  }
  api.closeNm = closeNm;
  api.nmOpen = () => !nmCard.hidden;
  function placeNm(el) {
    // beside the monster, kept between the side panel and the info card and on the screen
    const r = el?.getBoundingClientRect() || { left: innerWidth / 2, right: innerWidth / 2, top: innerHeight / 3, bottom: innerHeight / 3 };
    const w = nmCard.offsetWidth, h = nmCard.offsetHeight;
    const panel = $("panel").getBoundingClientRect(), info = $("info").hidden ? null : $("info").getBoundingClientRect();
    const minX = innerWidth > 720 && panel.width && panel.right > 0 ? panel.right + 8 : 8;
    const maxX = (info && innerWidth > 720 ? info.left : innerWidth) - w - 8;
    let x = r.right + 14;
    if (x > maxX) x = r.left - w - 14;
    x = Math.max(minX, Math.min(maxX, x));
    const y = Math.max(8, Math.min(innerHeight - h - 8, r.top - 20));
    nmCard.style.left = `${x}px`;
    nmCard.style.top = `${y}px`;
  }
  // the expansion the NM counts under, and its area's when that is older (Vrtra: Promathia, in an Original area)
  const nmExpHtml = (p, z) => {
    const e = placeExp(p, z);
    if (!e) return "";
    return esc(expName(e, L())) + (z?.exp && z.exp !== e ? `<small>${esc(tr("nmExpArea", { e: expName(z.exp, L()) }))}</small>` : "");
  };
  function nmHtml(p, d) {
    const z = byId.get(p.zone);
    const [fam, eco] = familyOf(p.sp);
    const nm = d?.nm?.find((n) => n.n === p.name) || null; // the NM's own record (how it appears, jobs, drops)
    const row = rows.find((r) => r.zone === p.zone && r.name === p.name);
    const pic = picOf(p.name);
    const lv = p.lv ? `${p.lv[0]}${p.lv[1] !== p.lv[0] ? ` - ${p.lv[1]}` : ""}` : "";
    const ladder = p.kind === "void" ? voidLadder(allPlaces, p.zone) : [];
    const appears = p.kind === "void" ? voidLines(p, ladder, nm) : [
      ...(nm ? spawnLines(nm, d.items, L()) : []),
      ...(!nm?.t?.window && !nm?.t?.timer && p.window ? [`⟳ ${span(p.window, WORDS)}`] : []),
      ...(nm?.how ? [nm.how] : []),
    ];
    const det = row ? detectsOf(row.flags).map((x) => tr(`d_${x}`)) : [];
    const behave = row ? [isAggro(row) ? tr("aggressive") : tr("nmPassive"), row.flags & FLAG.link ? tr("linksTo") : "", det.length ? tr("detectsBy", { x: det.join(", ") }) : ""].filter(Boolean) : [];
    nmDrops = { rows: dropRows(nm?.d, d?.items), items: d?.items };
    const fact = (k, v) => (v ? `<dt>${esc(tr(k))}</dt><dd>${v}</dd>` : "");
    // the pop chain: whose drops pop this one, and what its own drops pop
    const [needs, gives] = raw.chain?.[`${p.zone}:${p.name}`] || [[], []];
    const chainRows = (list, arrow) => list.map(([item, name, zone]) => {
      const oz = byId.get(zone);
      return `<span>${esc(itemWords(item))} ${arrow} <button type="button" class="link-btn nm-other" data-nm-zone="${zone}" data-nm-name="${esc(name)}">${esc(name)}</button>${oz && zone !== p.zone ? ` <small class="nm-in">${esc(ctx.nameOf(oz))}</small>` : ""}</span>`;
    }).join("");
    const lines = (list) => list.map((l) => `<span>${esc(l)}</span>`).join("");
    // the area's Voidwalker ladder, tier by tier; each other NM opens its own card
    const ladderHtml = [1, 2, 3, 4].map((t) => {
      const at = ladder.filter((q) => q.tier === t);
      if (!at.length) return "";
      const names = at.map((q) => (q === p || q.name === p.name ? `<b>${esc(q.name)}</b>`
        : `<button type="button" class="link-btn nm-vw" data-vw-name="${esc(q.name)}">${esc(q.name)}</button>`)
        + (t === 4 ? ` <small class="nm-in">${esc(tr("vwEvery"))}</small>` : "")).join(", ");
      return `<span><span class="vw-t vw-${esc(at[0].ki)}">${esc(tr("vwTier", { n: t }))}</span> ${names}</span>`;
    }).join("");
    const page = ctx.pics?.nm?.[p.name];
    const links = studyLinks(p.name, ctx.pics?.pages?.[p.name] || (page?.[2] === "own" ? page[1] : null))
      .map((l) => `<a href="${esc(l.url)}" target="_blank" rel="noopener noreferrer">${esc(l.site)}<span aria-hidden="true"> ↗</span></a>`).join("");
    return `<header class="nm-head">
        <span class="nm-pic-box">${pic ? `<img class="nm-pic${pic.cut ? " pic-cut" : ""}" src="${pic.src}" alt="">` : `<span class="nm-pic nm-pic-none kp-${p.kind}">${mobIcon(fam, eco, "kp-ico")}</span>`}<span id="nmTimer" class="nm-timer" hidden></span></span>
        <div class="nm-title">
          <h3 id="nmName">${esc(p.name)}</h3>
          <p class="nm-tags"><b class="nm-tag nm-tag-${p.kind}${p.lesser ? " nm-tag-lesser" : ""}">${esc(tr(kindKey(p)))}</b>${nm?.k && p.kind !== "void" ? ` ${esc(nmKindName(nm.k, WORDS))}` : ""}</p>
          <p class="nm-tags">${esc(ecoName(eco, L()))}${fam ? ` · ${esc(fam.replace(/_/g, " "))}` : ""}</p>
          ${isTop(p) ? `<p class="nm-top">★ ${esc(tr("nmTop", { a: topWhere(p) }))}</p>` : ""}
        </div>
        <button type="button" class="nm-close" id="nmClose" aria-label="${esc(tr("nmClose"))}" title="${esc(tr("nmClose"))}">×</button>
      </header>
      <div id="nmLive" class="nm-live" hidden></div>
      <dl class="nm-facts">
        ${fact("nmArea", `<button type="button" class="link-btn" id="nmGo">${esc(ctx.nameOf(z))}</button>${p.grid && p.kind !== "void" ? ` · ${esc(p.grid)}` : ""}<small>${esc(p.kind === "void" ? vwTierKi(p) : tr(p.exact ? "spotExact" : "spotNear"))}</small>`)}
        ${fact("nmExp", nmExpHtml(p, z))}
        ${fact("nmLevel", esc(lv))}
        ${fact("nmHp", p.hp ? esc(Number(p.hp).toLocaleString()) : "")}
        ${fact("nmJobs", nm?.j?.length ? esc(nm.j.map((j) => j.toUpperCase()).join(" / ")) : "")}
        ${fact("nmAppears", appears.length ? lines(appears) : "")}
        ${fact("nmNeeds", chainRows(needs, "←"))}
        ${fact("nmGives", chainRows(gives, "→"))}
        ${fact("vwLadder", ladderHtml ? `<span class="vw-ladder">${ladderHtml}</span>` : "")}
        ${fact("nmBehave", behave.length ? lines(behave) : "")}
        ${fact("nmDrops", nmDrops.rows.length ? `<div class="nm-drops">${dropsHtml(nmDrops.rows, nmDrops.items, L(), esc)}</div>` : "")}
      </dl>
      <div class="nm-actions">
        <button type="button" class="nm-btn" id="nmMap">${esc(tr("nmShowMap"))}</button>
        ${p.kind === "void" ? "" : `<button type="button" class="nm-btn" id="nmLib">${esc(tr("nmInLibrary"))}</button>`}
      </div>
      <p class="nm-links"><span>${esc(tr("nmStudy"))}</span>${links}</p>
      <p class="nm-src">${esc(tr("nmSrc"))}</p>`;
  }
  // how a Voidwalker NM is found: its spots, the abyssite that calls it and where that comes from
  function voidLines(p, ladder, nm) {
    const ki = abyssiteName(p.ki, L());
    const src = voidSource(ladder, p.tier);
    const cap = (x) => x.charAt(0).toUpperCase() + x.slice(1);
    return [
      tr("vwHow", { n: nm?.vw?.[2] || p.spots || "?", ki }),
      src ? tr("vwFrom", { ki: cap(ki), n: src.tier, prev: abyssiteName(src.ki, L()) }) : tr("vwBuy", { ki: cap(ki) }),
      ...(p.tier >= 3 ? [tr("vwBreak")] : []),
      tr("vwFade"),
    ];
  }
  // the drops on the open card, and the box with one drop's details (hover, keyboard focus, or a tap on phones)
  let nmDrops = { rows: [], items: null };
  const itemTip = $("itemTip");
  // (1.30.0) a drop row or a pop item on the card's live part (the World monitor's, its box from ctx.popTip)
  const TIPPED = ".drop, .pop-item";
  function showItemTip(li) {
    const pop = li.dataset.pi != null ? ctx.popTip?.(Number(li.dataset.pi)) : null;
    const row = nmDrops.rows[Number(li.dataset.di)];
    if (pop == null && !row) return hideItemTip();
    if (pop === "") return hideItemTip();
    itemTip.innerHTML = pop || itemTipHtml(row, nmDrops.items, L(), esc, (z) => (byId.get(z) ? ctx.nameOf(byId.get(z)) : ""));
    itemTip.hidden = false;
    for (const x of nmCard.querySelectorAll(".drop.on, .pop-item.on")) x.classList.toggle("on", x === li);
    li.classList.add("on");
    // beside the card, on the side with room; level with the row, kept on screen
    const r = li.getBoundingClientRect(), c = nmCard.getBoundingClientRect(), t = itemTip.getBoundingClientRect();
    const right = c.right + 10 + t.width <= innerWidth - 8;
    const left = right ? c.right + 10 : c.left - 10 - t.width;
    const x = left >= 8 ? left : Math.max(8, Math.min(innerWidth - t.width - 8, r.left));
    const y = left >= 8 ? Math.max(8, Math.min(innerHeight - t.height - 8, r.top - 12))
      : (r.bottom + 6 + t.height <= innerHeight - 8 ? r.bottom + 6 : Math.max(8, r.top - 6 - t.height));
    itemTip.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px)`;
  }
  function hideItemTip() {
    itemTip.hidden = true;
    for (const x of nmCard.querySelectorAll(".drop.on, .pop-item.on")) x.classList.remove("on");
  }
  nmCard.addEventListener("pointerover", (e) => {
    const li = e.target.closest?.(TIPPED);
    if (li && e.pointerType !== "touch") showItemTip(li);
  });
  nmCard.addEventListener("pointerout", (e) => {
    const li = e.target.closest?.(TIPPED);
    if (li && e.pointerType !== "touch" && !li.contains(e.relatedTarget)) hideItemTip();
  });
  nmCard.addEventListener("focusin", (e) => { const li = e.target.closest?.(TIPPED); if (li) showItemTip(li); });
  nmCard.addEventListener("focusout", (e) => { if (e.target.closest?.(TIPPED) && !e.relatedTarget?.closest?.(TIPPED)) hideItemTip(); });
  nmCard.addEventListener("click", (e) => {
    // a tap (phones): the row's box opens, a second tap on the same row closes it
    const li = e.target.closest?.(".drop");   // (a pop item is a link: its click opens BG-Wiki)
    if (!li) return;
    if (li.classList.contains("on") && !itemTip.hidden && e.pointerType === "touch") hideItemTip();
    else showItemTip(li);
  });
  nmCard.addEventListener("scroll", hideItemTip, true); // (the drop list scrolls under the box)
  function openNm(p, el) {
    nmShown = p;
    hideItemTip();
    for (const k of kpEls) k.el.classList.toggle("pinned", k.p === p);
    const draw = (d) => {
      if (nmShown !== p) return;
      nmCard.innerHTML = nmHtml(p, d);
      nmCard.hidden = false;
      $("nmClose").addEventListener("click", closeNm);
      $("nmGo").addEventListener("click", () => openArea(p));
      $("nmMap").addEventListener("click", () => openArea(p));
      for (const b of nmCard.querySelectorAll(".nm-other")) {
        b.addEventListener("click", () => {
          // another NM of the chain: its own card when it is one of the big ones on the map, else its area's map
          const zone = Number(b.dataset.nmZone), name = b.dataset.nmName;
          const other = kpEls.find((k) => k.p.zone === zone && k.p.name === name && isBig(k.p));
          if (other) openNm(other.p, other.el);
          else openArea({ zone, kind: "hnm", name });
        });
      }
      for (const b of nmCard.querySelectorAll(".nm-vw")) {
        // another rung of the area's Voidwalker ladder: its card, beside the area's mark
        b.addEventListener("click", () => {
          const other = allPlaces.find((q) => q.kind === "void" && q.zone === p.zone && q.name === b.dataset.vwName);
          if (other) openNm(other, kpEls.find((k) => k.p.kind === "void" && k.p.zone === p.zone)?.el || el);
        });
      }
      $("nmLib")?.addEventListener("click", () => {
        ctx.showPanelTab?.("mon");
        $("mobBox").open = true;
        $("mobQuery").value = p.name;
        setFocus(p.name);
        renderLibrary();
        $("mobBox").scrollIntoView({ block: "nearest" });
      });
      placeNm(el);
      ctx.nmOpened?.(p, () => placeNm(el));
    };
    draw(null); // at once with what the map knows, then with the area's own record (drops, how it appears)
    Promise.resolve(ctx.loadPoints?.(p.zone)).then((d) => d && draw(d)).catch(() => {});
  }
  api.redrawNm = () => {
    if (nmShown && !nmCard.hidden) openNm(nmShown, kpEls.find((k) => k.p === nmShown)?.el);
  };

  // ======== the monster library ========
  const eco = $("mobEco");
  function fillEco() {
    const v = eco.value;
    const used = new Set(rows.map((r) => r.eco));
    eco.innerHTML = `<option value="">${esc(tr("mobEcoAll"))}</option>`
      + ECOSYSTEMS.filter((e) => used.has(e.key)).map((e) => `<option value="${e.key}">${esc(e[L()] || e.en)}</option>`).join("");
    eco.value = v;
  }
  const num = (el) => (el.value === "" ? null : Math.max(1, Math.min(99, Number(el.value) || 1)));
  let shownN = PAGE, found = [];
  function filterNow() {
    const shownZones = new Set(zones.filter((z) => state.exps.has(z.exp)).map((z) => z.id));
    return library(rows, {
      query: $("mobQuery").value, lo: num($("mobLo")), hi: num($("mobHi")), eco: eco.value,
      aggro: $("mobAggro").checked, nm: $("mobNm").value, zones: shownZones,
    });
  }
  const lvText = (lo, hi) => (lo === hi ? `Lv${lo}` : `Lv${lo}-${hi}`);
  const badges = (flags) => `${flags & FLAG.aggro ? `<span class="mb mb-ag" title="${esc(tr("aggressive"))}">A</span>` : ""}${flags & FLAG.link ? `<span class="mb mb-ln" title="${esc(tr("linksTo"))}">L</span>` : ""}${flags & FLAG.nm ? `<span class="mb mb-nm" title="${esc(tr("notorious"))}">NM</span>` : ""}`;
  function entryHtml(e, open) {
    const areas = e.areas.map((a) => {
      const z = byId.get(a.zone);
      return `<li><button type="button" class="link-btn goto" data-goto="${a.zone}" data-mob-area="${esc(e.name)}" data-exp="${z.exp}"><span class="sw"></span>${esc(ctx.nameOf(z))}</button><span class="meta">${esc(lvText(a.lo, a.hi))} · ×${a.n}</span></li>`;
    }).join("");
    const det = detectsOf(e.flags).map((d) => tr(`d_${d}`));
    const facts = [ecoName(e.eco, L()), e.fam ? e.fam.replace(/_/g, " ") : "", det.length ? tr("detectsBy", { x: det.join(", ") }) : ""].filter(Boolean).join(" · ");
    return `<div class="mob${open ? " open" : ""}" data-mob="${esc(e.name)}">
      <button type="button" class="mob-row" aria-expanded="${open}">${mobIcon(e.fam, e.eco, "mob-ico", e.name)}<span class="mob-nm">${esc(e.name)}</span>${badges(e.flags)}<span class="mob-meta">${esc(lvText(e.lo, e.hi))} · ${e.n} · ${e.areas.length}</span></button>
      ${open ? `<div class="mob-more"><p class="mob-facts">${esc(facts)}</p><ul class="mob-areas">${areas}</ul></div>` : ""}
    </div>`;
  }
  function renderLibrary() {
    found = filterNow();
    $("mobCount").textContent = String(found.length);
    for (const b of document.querySelectorAll("[data-mob-order]")) b.setAttribute("aria-pressed", String(b.dataset.mobOrder === state.mobOrder));
    // (2.50.1, user: "Level and Family switch should keep on same side") the links keep their room while hidden
    $("mobFold").classList.toggle("off", state.mobOrder !== "fam");
    // (2.50.1, user: "add clear filter button") shown while any filter is set
    $("mobClearFilters").hidden = !($("mobQuery").value || $("mobLo").value || $("mobHi").value || eco.value
      || $("mobAggro").checked || $("mobNm").value !== "both");
    if (!$("mobBox").open) return;
    if (!found.length) {
      $("mobList").innerHTML = `<p class="empty">${esc(tr("mobNone"))}</p>`;
      return;
    }
    let html = "", left = shownN, more = 0;
    if (state.mobOrder === "fam") {
      // one heading per family (its picture, name and count), folded ones without their monsters; the page counts
      // only the monsters drawn
      for (const g of groupByFamily(found)) {
        const open = !foldedFams.has(g.fam);
        const sample = g.list[0];
        const on = api.focusFam === g.fam;
        html += `<h4 class="mob-grp${on ? " sel" : ""}"><button type="button" class="grp grp-fold" data-fold="${esc(g.fam)}" aria-expanded="${open}" title="${esc(tr(open ? "collapseAll" : "expandAll"))}"><span class="chev" aria-hidden="true"></span></button>`
          + `<button type="button" class="grp grp-show" data-fam="${esc(g.fam)}" aria-pressed="${on}" title="${esc(tr("mobFamShow"))}">${mobIcon(g.fam, sample.eco)}<span class="grp-nm">${esc(familyName(g.fam))}</span><span class="count">${esc(tr("mobFamCount", { n: g.list.length }))}</span></button></h4>`;
        if (!open) continue;
        if (left <= 0) { more += g.list.length; continue; }
        html += g.list.slice(0, left).map((e) => entryHtml(e, api.focus === e.name)).join("");
        more += Math.max(0, g.list.length - left);
        left -= g.list.length;
      }
    } else {
      html = found.slice(0, shownN).map((e) => entryHtml(e, api.focus === e.name)).join("");
      more = Math.max(0, found.length - shownN);
    }
    if (api.focusFam) drawFocus();
    $("mobList").innerHTML = html + (more ? `<button type="button" class="link-btn mob-page" id="mobPage">${esc(tr("mobMore", { n: Math.min(PAGE, more) }))}</button>` : "");
    ctx.paint($("mobList"));
  }
  for (const b of document.querySelectorAll("[data-mob-order]")) {
    b.addEventListener("click", () => {
      if (state.mobOrder === b.dataset.mobOrder) return;
      state.mobOrder = b.dataset.mobOrder;
      shownN = PAGE;
      ctx.saveSettings();
      renderLibrary();
    });
  }
  $("mobOpenAll").addEventListener("click", () => { foldedFams.clear(); renderLibrary(); });
  $("mobCloseAll").addEventListener("click", () => {
    for (const g of groupByFamily(found)) foldedFams.add(g.fam);
    renderLibrary();
  });
  let libTimer = 0;
  const relist = () => {
    clearTimeout(libTimer);
    libTimer = setTimeout(() => {
      shownN = PAGE;
      renderLibrary();
    }, 120);
  };
  for (const id of ["mobQuery", "mobLo", "mobHi"]) $(id).addEventListener("input", relist);
  for (const id of ["mobEco", "mobAggro", "mobNm"]) $(id).addEventListener("change", relist);
  $("mobClearFilters").addEventListener("click", () => {
    for (const id of ["mobQuery", "mobLo", "mobHi"]) $(id).value = "";
    eco.value = "";
    $("mobAggro").checked = false;
    $("mobNm").value = "both";
    shownN = PAGE;
    renderLibrary();
  });
  $("mobBox").addEventListener("toggle", renderLibrary);
  $("mobList").addEventListener("click", (ev) => {
    if (ev.target.closest("#mobPage")) {
      shownN += PAGE;
      renderLibrary();
      return;
    }
    const fold = ev.target.closest("[data-fold]");
    if (fold) {
      const f = fold.dataset.fold;
      if (foldedFams.has(f)) foldedFams.delete(f);
      else foldedFams.add(f);
      renderLibrary();
      return;
    }
    const grp = ev.target.closest("[data-fam]");
    if (grp) {
      const f = grp.dataset.fam;
      setFocusFam(api.focusFam === f ? null : f, { fly: api.focusFam !== f });
      return;
    }
    const row = ev.target.closest(".mob-row");
    if (!row) return;
    const name = row.closest("[data-mob]").dataset.mob;
    setFocus(api.focus === name ? null : name, { fly: api.focus !== name });
  });

  // ---- one monster on the world map: its areas stand out, each with the monster's picture (big NMs) or icon, its
  // level range there and how many spawn there (monitor 2.44.0, user: "show the icon of the monster on map", "mark their
  // LV range on the map too") ----
  const badgeLayer = document.createElement("div");
  badgeLayer.className = "mob-badges";
  viewer.markers.append(badgeLayer);
  function flyToAreas(list) {
    const pts = list.flatMap((e) => e.areas).map((a) => byId.get(a.zone)).filter((z) => z?.at).flatMap((z) => (z.shape ? z.shape.flat() : [z.at]));
    if (pts.length) ctx.flyToBox(bbox([pts]), 0.8, 0.5);
  }
  function setFocus(name, { fly = false } = {}) {
    api.focus = name;
    api.focusFam = null;
    api.focusItem = null;
    if (api.focusHunt != null) { api.focusHunt = null; renderHunt(); }
    renderLibrary();
    drawFocus();
    if (fly && name) flyToAreas(found.filter((x) => x.name === name));
    if (infoArea) renderAreaList(); // the info card marks it too
  }
  api.setFocus = setFocus;
  // (monitor 2.49.0, user: "when I click on family it show all monster belong to it on the map") a whole family on
  // the map, as the library's filters leave it: one badge per area with its monsters' names, levels and spawns
  function setFocusFam(fam, { fly = false } = {}) {
    api.focusFam = fam;
    api.focus = null;
    api.focusItem = null;
    if (api.focusHunt != null) { api.focusHunt = null; renderHunt(); }
    if (fam) foldedFams.delete(fam);
    renderLibrary();
    drawFocus();
    if (fly && fam) flyToAreas(found.filter((e) => (e.fam || "other") === fam));
    if (infoArea) renderAreaList();
  }
  // (monitor 2.50.0, user: "click on where to hunt camp, should show like Mon lib, all the mons will be shown on that
  // area in big map") a hunting area's prey on the world map: a ring of badges round the area, one per monster
  function setFocusHunt(zone) {
    api.focusHunt = zone;
    api.focus = null;
    api.focusFam = null;
    api.focusItem = null;
    renderLibrary();
    renderHunt();
    drawFocus();
  }
  // (monitor 2.82.0) the Items page's item on the map: the monsters that drop it, each only in the areas where it
  // drops it, as one badge per area with the best chance there. fi = { byName: Map name -> Set of zones,
  // chanceOf(zone) -> text }; returns how many monsters are shown
  let allEntries = null;
  const entries = () => (allEntries ||= library(rows, { query: "" }));
  let entryByName = null;
  api.entryOf = (name) => (entryByName ||= new Map(entries().map((e) => [e.name, e]))).get(name);
  function itemList(fi) {
    return entries().map((e) => {
      const zs = fi.byName.get(e.name);
      return zs ? { ...e, areas: e.areas.filter((a) => zs.has(a.zone)) } : null;
    }).filter((e) => e && e.areas.length);
  }
  api.setFocusItem = (fi, { fly = false } = {}) => {
    api.focusItem = fi;
    api.focus = null;
    api.focusFam = null;
    if (api.focusHunt != null) { api.focusHunt = null; renderHunt(); }
    renderLibrary();
    drawFocus();
    if (!fi) return 0;
    const list = itemList(fi);
    if (fly) flyToAreas(list);
    return list.length;
  };
  const famByName = new Map(rows.map((r) => [r.name, r.fam]));
  // a monster's picture for its badge: a big NM's own, a mixed family's monster's own, its family's, else the icon
  const faceOf = (e) => {
    const pic = picOf(e.name);
    const fam = ctx.fams?.mob?.[e.name] || ctx.fams?.fam?.[e.fam];
    return pic ? `<img class="mb-pic${pic.cut ? "" : " box"}" src="${esc(pic.src)}" alt="">`
      : fam ? `<img class="mb-pic${fam[2] === "cut" ? "" : " box"}" src="game/fam/${encodeURIComponent(fam[0])}" alt="">`
        : icon(iconOf(e.fam, e.eco), `mb-pic eco-${e.eco}`);
  };
  // the names under a badge: one or two in full, more as the first "+n"
  const namesText = (names) => (names.length <= 2 ? names.join(", ") : `${names[0]} +${names.length - 1}`);
  function drawFocus() {
    for (const list of els.values()) for (const el of list) el.classList.remove("mob-in");
    badgeLayer.innerHTML = "";
    let list = [], title = "", head = "";
    if (api.focus) {
      const e = library(rows, { query: "" }).find((x) => x.name === api.focus);
      if (e) {
        list = [e];
        head = mobIcon(e.fam, e.eco, "mob-ico", e.name);
        title = tr("mobOnMap", { m: e.name });
      }
    } else if (api.focusHunt != null) {
      const h = huntRank.list.find((x) => x.zone === api.focusHunt);
      const z = byId.get(api.focusHunt);
      if (h && z) return drawHuntFocus(h, z);
    } else if (api.focusItem) {
      list = itemList(api.focusItem);
    } else if (api.focusFam) {
      list = found.filter((e) => (e.fam || "other") === api.focusFam);
      if (list.length) {
        head = mobIcon(api.focusFam, list[0].eco);
        title = tr("mobFamOnMap", { f: familyName(api.focusFam), n: list.length });
      }
    }
    mapEl.classList.toggle("mob-focus", list.length > 0);
    badgeLayer.classList.toggle("fam-mode", (!!api.focusFam || !!api.focusItem) && list.length > 0); // compact badges for a whole family
    badgeLayer.classList.toggle("item-mode", !!api.focusItem && list.length > 0); // (2.82.0) with the drop chance
    badgeLayer.classList.remove("hunt-mode");
    $("mobFocus").hidden = !list.length || !!api.focusItem; // (2.82.0) the Items page has its own line
    if (!list.length) return;
    $("mobFocus").innerHTML = `${head}<span>${esc(title)}</span> <button type="button" class="link-btn" id="mobUnfocus">${esc(tr("mobClear"))}</button>`;
    $("mobUnfocus").addEventListener("click", () => setFocus(null));
    // per area: the monsters there (lowest level first), their level range and spawns
    const byArea = new Map();
    for (const e of list) {
      for (const a of e.areas) {
        if (!byArea.has(a.zone)) byArea.set(a.zone, { zone: a.zone, lo: a.lo, hi: a.hi, n: 0, mobs: [] });
        const x = byArea.get(a.zone);
        x.lo = Math.min(x.lo, a.lo);
        x.hi = Math.max(x.hi, a.hi);
        x.n += a.n;
        x.mobs.push({ e, lo: a.lo });
      }
    }
    let html = "";
    for (const a of byArea.values()) {
      const z = byId.get(a.zone);
      for (const el of els.get(a.zone) || []) el.classList.add("mob-in");
      if (!z?.at || !state.exps.has(z.exp)) continue;
      a.mobs.sort((p, q) => p.lo - q.lo || p.e.name.localeCompare(q.e.name));
      const lv = a.lo === a.hi ? `Lv${a.lo}` : `Lv${a.lo}-${a.hi}`;
      const names = a.mobs.map((m) => m.e.name);
      html += `<span class="mob-badge" data-zone="${a.zone}" data-names="${esc(names.join("|"))}" data-n="${a.n}" data-left="${z.at[0]}" data-top="${z.at[1]}">${faceOf(a.mobs[0].e)}`
        + `<span class="mb-tag"><span class="mb-names">${esc(namesText(names))}</span> <b>${lv}</b>${api.focusItem ? ` <span class="mb-ch">${esc(api.focusItem.chanceOf(a.zone))}</span>` : ""}</span><span class="mb-n">×${a.n}</span></span>`;
    }
    badgeLayer.innerHTML = html;
    for (const b of badgeLayer.children) {
      b.style.left = `${b.dataset.left}px`;
      b.style.top = `${b.dataset.top}px`;
    }
    spreadBadges();
  }
  function drawHuntFocus(h, z) {
    const prey = h.prey;
    mapEl.classList.add("mob-focus");
    badgeLayer.classList.remove("fam-mode");
    badgeLayer.classList.add("hunt-mode");
    for (const el of els.get(z.id) || []) el.classList.add("mob-in");
    $("mobFocus").hidden = false;
    $("mobFocus").innerHTML = `<span>${esc(tr("mobHuntOnMap", { a: ctx.nameOf(z), n: prey.length, l: lvText(state.hunt.lo, state.hunt.hi) }))}</span> <button type="button" class="link-btn" id="mobUnfocus">${esc(tr("mobClear"))}</button>`;
    $("mobUnfocus").addEventListener("click", () => setFocus(null));
    if (!z.at || !prey.length) return;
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
  }
  // (monitor 2.51.0, user: "click on the monster will open the mini map where it is, not the region behind it") a badge
  // is its own target: a click opens its area's card on the floor where those monsters spawn, their spawns marked
  api.badgeAt = (target) => {
    const el = target?.closest?.(".mob-badge");
    const z = el ? byId.get(Number(el.dataset.zone)) : null;
    return z ? { z, names: el.dataset.names.split("|") } : null;
  };
  api.badgeClick = (b) => {
    const rows = (byZone.get(b.z.id) || []).filter((r) => b.names.includes(r.name)).map((r) => r.i);
    ctx.select(b.z.id);
    if (rows.length) ctx.focusPlace({ kind: "mob", zone: b.z.id, rows });
  };
  // badges of areas close together would cover each other: the one with the most spawns stays on its area, the
  // others move up or down out of the way (without their pointer), again at every zoom (labels.js spreadBoxes)
  function spreadBadges() {
    const list = [...badgeLayer.children];
    if (!list.length) return;
    for (const b of list) b.style.setProperty("--dy", "0px");
    const items = list.map((b, i) => {
      const r = b.getBoundingClientRect();
      return { key: i, x: r.left, y: r.top, w: r.width, h: r.height, prio: Number(b.dataset.n) || 0 };
    });
    // (a whole family: at most two steps each way, so a badge never lands far from its area; past that it overlaps)
    // (a hunting ring: one step at most, only where two tags of the ring touch)
    const dys = spreadBoxes(items, 2, badgeLayer.classList.contains("hunt-mode") ? 1 : badgeLayer.classList.contains("fam-mode") ? 2 : 4);
    list.forEach((b, i) => {
      const dy = dys.get(i) || 0;
      b.style.setProperty("--dy", `${dy}px`);
      b.classList.toggle("moved", dy !== 0);
    });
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
    ctx.onHuntRanked?.();
  }
  // (1.22.0) the live layer: the ranking, and your level from the game
  api.huntTop = () => huntRank.list;
  api.huntColorOf = (zone) => HUNT_COLORS[huntRank.band.get(zone) || 0];
  api.setHuntLevel = (lo, hi = lo) => {
    if (state.hunt.lo === lo && state.hunt.hi === hi) return;
    state.hunt = { ...state.hunt, lo, hi };
    $("huntLo").value = String(lo);
    $("huntHi").value = String(hi);
    huntChanged();
  };
  api.huntColor = (z) => HUNT_COLORS[huntRank.band.get(z.id) || 0];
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
      return `<li data-hunt-zone="${h.zone}"${api.focusHunt === h.zone ? ' class="sel"' : ""}><span class="hunt-n" data-gc="${HUNT_COLORS[huntRank.band.get(h.zone)]}">${i + 1}</span><div class="hunt-body"><button type="button" class="link-btn goto" data-goto="${h.zone}" data-exp="${z.exp}"><span class="sw"></span>${esc(ctx.nameOf(z))}</button><div class="hunt-prey">${prey}</div><div class="hunt-meta">${esc([best, exp].filter(Boolean).join(" · "))}${danger}</div></div></li>`;
    }).join("") : `<li class="empty">${esc(tr("huntNone"))}</li>`;
    ctx.paint($("huntList"));
    if (api.focusHunt != null) drawFocus(); // (the prey change with the level)
  }
  // a click on a hunting area (its name opens the area as before) also shows its prey on the map; again to stop
  $("huntList").addEventListener("click", (ev) => {
    const li = ev.target.closest("[data-hunt-zone]");
    if (!li) return;
    const zone = Number(li.dataset.huntZone);
    const off = api.focusHunt === zone && !ev.target.closest("[data-goto]");
    if (!ev.target.closest("[data-goto]")) ctx.select(zone);
    setFocusHunt(off ? null : zone);
    const z = byId.get(zone);
    if (!off && z) setTimeout(() => ctx.flyToBox(z.shape ? bbox(z.shape) : { x: z.at[0], y: z.at[1], w: 0, h: 0 }, 0.28, 0.5), 0);
  });
  const readHunt = () => {
    const lo = num($("huntLo")) || 1, hi = num($("huntHi")) || lo;
    state.hunt = { ...state.hunt, lo: Math.min(lo, hi), hi: Math.max(lo, hi) };
    huntChanged();
  };
  function huntChanged() {
    renderHunt();
    if (state.group === "hunt") ctx.refreshGroup();
    ctx.redrawPoints();
    if (infoArea) renderAreaList();
    ctx.saveSettings();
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
    ctx.redrawPoints();
    if (infoArea) renderAreaList();
  });
  $("huntMap").addEventListener("change", (ev) => ctx.setGroup(ev.target.checked ? "hunt" : ctx.lastGroup()));
  api.syncHuntMap = () => ($("huntMap").checked = state.group === "hunt");

  // ======== the info card: the area's monsters ========
  let infoArea = null; // { z, el, hot }
  api.areaSection = (z) => (byZone.has(z.id) ? '<div id="mobArea" class="mob-area"></div>' : "");
  api.renderArea = (z) => {
    infoArea = byZone.has(z.id) ? { z } : null;
    if (infoArea) renderAreaList();
  };
  api.clearArea = () => (infoArea = null);
  function renderAreaList() {
    const box = $("mobArea");
    if (!box || !infoArea) return;
    const list = areaMonsters(byZone.get(infoArea.z.id));
    infoArea.list = list;
    const at = huntActive() ? `<span class="count">${esc(tr("checkedAt", { l: player() }))}</span>` : "";
    box.innerHTML = `<details class="pt-list mob-list-area"${box.dataset.open === "0" ? "" : " open"}><summary>${esc(tr("monsters", { n: list.length }))} ${at}</summary><ul>${list.map((m, i) => {
      const con = api.conFor(m.lo, m.hi);
      const cls = [api.focus === m.name ? "sel" : "", isNm(m) ? "is-nm" : ""].filter(Boolean).join(" ");
      return `<li data-mi="${i}" tabindex="0"${cls ? ` class="${cls}"` : ""}>${mobIcon(m.fam, m.eco, "mob-ico", m.name)}<span class="nm">${esc(m.name)}</span>${badges(m.flags)}<span class="meta">Lv${esc(levelText(m.levels))} · ×${m.n}</span>${con ? `<span class="con con-${con}" title="${esc(tr(`con_${con}`))}"></span>` : ""}</li>`;
    }).join("")}</ul></details>`;
    box.querySelector("details").addEventListener("toggle", (ev) => (box.dataset.open = ev.target.open ? "1" : "0"));
    const i = api.focus ? list.findIndex((m) => m.name === api.focus) : -1;
    ctx.hotMobs(i >= 0 ? list[i].rows : [], i >= 0, true); // (2.51.0) unpinned: its marks go too
  }
  // (monitor 2.51.0) the monster of this area shown on the world map (clicked in the list) is pinned on the area map
  const pinnedHere = () => !!api.focus && !!infoArea?.list?.some((m) => m.name === api.focus);
  // the details of one of the area's monsters (by its rows), for the list and the marks on the map
  api.mobDetail = (zoneId, rowIdx, here) => {
    const zr = byZone.get(zoneId) || [];
    const r = zr.find((x) => x.i === rowIdx);
    if (!r) return "";
    const same = areaMonsters(zr.filter((x) => x.name === r.name))[0];
    return monsterTip(same, here);
  };
  function monsterTip(m, here) {
    const det = detectsOf(m.flags).map((d) => tr(`d_${d}`));
    const con = api.conFor(m.lo, m.hi);
    const lines = [
      [isAggro(m) ? tr("aggressive") : tr("passive"), m.flags & FLAG.link ? tr("linksTo") : ""].filter(Boolean).join(" · "),
      det.length ? tr("detectsBy", { x: det.join(", ") }) : "",
      m.respawn ? tr("respawn", { t: span(m.respawn, WORDS) }) : "",
      m.flags & FLAG.night ? tr("nightOnly") : "",
      m.flags & FLAG.weather ? tr("weatherOnly") : "",
    ].filter(Boolean);
    return `<b>${mobIcon(m.fam, m.eco, "mob-ico", m.name)} ${esc(m.name)}</b>`
      + `<span class="tip-kind">Lv${esc(levelText(m.levels))} · ${esc(ecoName(m.eco, L()))}${m.fam ? ` · ${esc(m.fam.replace(/_/g, " "))}` : ""}${isNm(m) ? ` · ${esc(tr("notorious"))}` : ""}</span>`
      + `<span class="tip-line">${esc(tr("spawns", { n: here != null ? `${here} / ${m.n}` : m.n }))}</span>`
      + lines.map((l) => `<span class="tip-line">${esc(l)}</span>`).join("")
      + (con ? `<span class="tip-line"><span class="con con-${con}"></span>${esc(tr("conAt", { l: player(), c: tr(`con_${con}`) }))}</span>` : "");
  }
  // pointing at a monster in the card's list: its spawns light up on the map, details beside the card
  const rowOf = (el) => (infoArea?.list ? infoArea.list[Number(el.dataset.mi)] : null);
  let hotRow = null;
  document.addEventListener("pointerover", (ev) => {
    const li = ev.target.closest?.("#mobArea li[data-mi]");
    if (li === hotRow) return;
    if (hotRow) leaveRow();
    if (!li) return;
    hotRow = li;
    const m = rowOf(li);
    if (!m) return;
    // (2.51.0, user: "When I click on a monster, fix it on mini map, no hover will change the map") while one is
    // pinned, pointing at the others only shows their details
    if (!pinnedHere()) ctx.hotMobs(m.rows, true);
    const r = li.getBoundingClientRect();
    ctx.ptTip(monsterTip(m), $("info").getBoundingClientRect().left, r.top + r.height / 2, true);
  });
  function leaveRow() {
    const m = rowOf(hotRow);
    hotRow = null;
    if (m && !pinnedHere()) ctx.hotMobs(m.rows, false);
    ctx.hidePtTip();
    if (api.focus && infoArea?.list) {
      const f = infoArea.list.find((x) => x.name === api.focus);
      if (f) ctx.hotMobs(f.rows, true, true);
    }
  }
  // a click on a monster in the card: show where it lives on the world map (again to stop)
  document.addEventListener("click", (ev) => {
    const li = ev.target.closest?.("#mobArea li[data-mi]");
    if (!li) return;
    const m = rowOf(li);
    if (!m) return;
    ctx.hotMobs(m.rows, false); // (the pointing-at marks: the pin takes over, or nothing is shown)
    setFocus(api.focus === m.name ? null : m.name);
    if (api.focus) ctx.focusPlace({ kind: "mob", zone: infoArea.z.id, rows: m.rows }); // (2.51.0) to its floor
  });

  // the expansions shown changed: key places, the library's areas and the hunting ranks follow
  api.onFilters = () => {
    api.update();
    shownN = PAGE;
    renderLibrary();
    renderHunt();
    if (state.group === "hunt") ctx.refreshGroup();
  };

  // ---- language ----
  // where the NM pictures come from, under the base map's credit
  const picCredit = () => {
    const el = $("picCredit");
    if (!el || !ctx.pics?.nm) return;
    // every site a picture on the map came from, BG Wiki first
    const used = new Set(Object.values(ctx.pics.nm).map((r) => r[4]));
    const sites = [[ctx.pics.src || "BG Wiki", ctx.pics.url], ...Object.entries(ctx.pics.srcs || {}).filter(([k]) => used.has(k)).map(([, v]) => v)];
    const link = ([site, url]) => `<a href="${esc(/^https:\/\//.test(url || "") ? url : "https://www.bg-wiki.com/")}" target="_blank" rel="noopener">${esc(site)}</a>`;
    el.innerHTML = esc(tr("picCredit")).replace("{src}", sites.map(link).join(", "));
    el.hidden = false;
  };
  api.applyLanguage = () => {
    api.redrawNm();
    picCredit();
    for (const { p, el } of kpEls) {
      const tag = el.querySelector(".kp-name b");
      if (tag) tag.textContent = tr(p.lesser ? "kpTag_lesser" : `kpTag_${p.kind}`);
    }
    fillEco();
    renderKeySwitches();
    renderLibrary();
    renderHunt();
    if (api.focus || api.focusFam || api.focusItem) drawFocus();
  };

  // ---- start ----
  picCredit();
  $("mobBox").hidden = false;
  $("huntBox").hidden = false;
  $("huntLo").value = String(state.hunt.lo);
  $("huntHi").value = String(state.hunt.hi);
  rank();
  return api;
}
