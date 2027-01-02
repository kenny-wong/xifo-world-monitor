import { MapViewer } from "./viewer.js";
import { INFO_WIDTH, PANEL_WIDTH, centreOn, startView, fitView, formatHash, infoWidth, panelWidth, parseHash, screenToWorld, viewForBox, worldToScreen, zoomBand } from "./view.js";
import {
  EXPANSIONS, EXP_BY_KEY, EXP_KEYS, bbox, countByExpansion, filterZones,
  START_STEP, ringsToPath, timelineIndex, upTo,
} from "./catalog.js";
import { GROUP_MODES, LAND_BY_KEY, byKindThenName, groupColor, groupKey, groupOrder, groupZones, landOf, regionAnchors, regionColors, regionOrder } from "./groups.js";
import { setupRegionFrames } from "./region-frames.js";
import { clusterOffsets, declutter, edgePointer, labelPriority, placeBeside, spreadNear } from "./labels.js";
import { ALL_PEOPLE, EXTRA_GROUPS, SOURCE_NOTE } from "./site.js";
import { ordinals, unlockClass, unlockState } from "./unlocks.js";
import { LANG_KEY, WORDS, abyssiteName, areaName, expName, kindName, namePair, otherName, regionName, startLang, t, wordsFor } from "./i18n.js";
import { iconHtml, mergeDrops } from "./items.js";
import { goods, personName, personNotes, PEOPLE_KINDS, roleText, tieNpcs } from "./people.js";
import { capList, dropText, joinWarps, logName, mapLists, nmKindName, nmNames, placesOn, plainName, POINT_KINDS, spawnLines, TP_KINDS, tpShown, voidSpots, wayEnds } from "./points.js";
import { buildGraph, exitsTowards, findRoute, throughAreas } from "./routes.js";
import { linkPath, routeChain, smoothPath, routeLines } from "./curves.js";
import { applyRoads, bestPair, gateLinks, pairMid } from "./gates.js";
import { setupMonsters } from "./library.js";
import { setupItems } from "./items-page.js";
import { gamePoint } from "./travel.js";
import { setupLook } from "./look.js";
import { setupTrip } from "./travel-ui.js";
import { askLive, setupLive } from "./live-ui.js";
import { servedByMonitor } from "./live.js";

const SVGNS = "http://www.w3.org/2000/svg";
const SETTINGS_KEY = "vanadiel-map:settings:v1";
const NAME_MODES = ["off", "main", "both"];
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const getJson = (url) => fetch(url).then((r) => (r.ok ? r.json() : null)).catch(() => null);

const state = {
  exps: upTo(START_STEP), // the expansions up to Aht Urhgan to start; the address keeps any other choice
  selected: null,
  hover: null, // area pointed at in the list, search or info card
  query: "",
  lang: "en",
  group: "exp", // colour and group by: exp, land, region, kind
  names: "main", // names on the map: off, main (page language), both
  links: true,
  gates: true, // connections drawn as every zone line where it really is, not one line per pair of areas
  panelW: PANEL_WIDTH, // the side panel's width on wide screens, dragged by its right edge
  infoW: INFO_WIDTH, // the info card's width on wide screens, dragged by its left edge
  collapsed: {}, // list groups folded away, per grouping: { land: ["quon", ...] }
  pts: { exit: true, way: true, tp: true, nm: true, vw: false, mob: true, q: true, m: true, shop: false, guild: false, serv: false, folk: false }, // marks shown on the area maps (POINT_KINDS)
  route: null, // { from, to, steps } (routes.js findRoute), drawn on the world map
  cameFrom: null, // the area selected before this one: its exit back is marked as where you arrive
  picking: false, // the next area clicked on the map is the route's destination
  ptab: "map", // the panel's page: live / travel (World monitor only), map, mon (monsters), areas
};

function loadSettings() {
  try {
    return JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}") || {};
  } catch {
    return {};
  }
}

function saveSettings() {
  const s = {
    opacity: $("opacity").value,
    shapes: $("showShapes").checked,
    regions: $("showRegions").checked,
    cities: $("showCities").checked,
    dungeons: $("showDungeons").checked,
    other: $("showOther").checked,
    panel: $("panelToggle").getAttribute("aria-expanded") === "true",
    lang: state.lang,
    group: state.group,
    names: state.names,
    links: state.links,
    gates: state.gates,
    panelW: state.panelW,
    infoW: state.infoW,
    collapsed: state.collapsed,
    pts: state.pts,
    ptab: state.ptab,
    lbMobs: state.lbMobs,
    lbOff: state.lbOff,
    lbFold: state.lbFold,
    ...(lib.settings?.() || {}),
  };
  try {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(s));
  } catch {
    // storage blocked: settings just won't persist
  }
}

// which layer switch an area's marker follows; a field the base map doesn't draw ("field") follows none: it is a
// main area like the drawn ones, not one of the "battlefields, instances, other"
function markerGroup(z) {
  if (z.kind === "city") return "city";
  if (z.kind === "dungeon") return "dungeon";
  if (z.kind === "field") return "field";
  return "other";
}

let lib = { ok: false }; // the monster library (library.js), once the data is in
let items = null; // (2.82.0) the Items page (items-page.js), with the library
let live = null; // the live layers (live-ui.js), only when the World monitor serves the page
let trip = null; // "Suggest route" on a right-clicked spot (travel-ui.js)

// (1.29.1) The panel's first page, chosen before the map's data loads (index.html opens none): the page chosen before,
// else Live in the World monitor (its Live and Travels pages show "Connecting..." until the first answer, and go if
// the monitor says no), else Map. Before, the panel opened on Map and jumped to Live a few seconds later.
const monitored = servedByMonitor(location.pathname);
const liveTabBtns = ["live", "travel"].map((t) => document.querySelector(`#ptabs [data-ptab="${t}"]`));
function firstPanelPage() {
  if (monitored) {
    for (const b of liveTabBtns) b.hidden = false;
    for (const id of ["liveBox", "travelBox"]) $(id).setAttribute("data-wait", "");
  }
  let tab = loadSettings().ptab || (monitored ? "live" : "map");
  if (!document.querySelector(`#ptabs [data-ptab="${tab}"]:not([hidden])`)) tab = "map";
  for (const b of document.querySelectorAll("#ptabs [data-ptab]")) b.setAttribute("aria-selected", String(b.dataset.ptab === tab));
  for (const p of document.querySelectorAll("[data-ptab-panel]")) p.hidden = p.dataset.ptabPanel !== tab;
}

async function main() {
  const firstLive = askLive(); // the live layers' first answer, asked for beside the map's data
  firstPanelPage();
  // game/ is made on this PC from the FFXI client (tools/extract_game.py); the page works without it
  const [info, data, roadsData, names, gameMaps, pointsIndex, lineExits, mobsData, picsData, famsData, peopleIndex, groundWays, warpsData, wikiData] = await Promise.all([
    getJson("tiles/info.json"),
    getJson("data/zones.json"),
    getJson("data/roads.json"), // ways traced along the grey lines drawn on the base map (tools/make_roads.py)
    getJson("game/names.json"),
    getJson("game/maps.json"),
    getJson("game/points.json"), // {zone: [NMs, quest NPCs, mission NPCs]} (tools/extract_points.py)
    getJson("game/exits.json"), // {zone: [[to, map, px, py, grid, kind]]}: where each exit is on the area's map
    getJson("game/mobs.json"), // the monster library and the key places (tools/extract_mobs.py)
    getJson("game/pics.json"), // pictures of the big NMs, from BG Wiki (tools/fetch_pics.py)
    getJson("game/fam.json"), // one picture per monster family, as icons (tools/fetch_family_pics.py)
    getJson("game/people.json"), // {zone: [shops, guild NPCs, services, townspeople]} (tools/extract_people.py)
    getJson("game/ways.json"), // {zone: [[kind, place, place]]}: the ways between an area's own maps (tools/extract_ways.py)
    getJson("game/warps.json"), // teleporters, portals, ladders and doors, more of both (tools/extract_warps.py)
    getJson("game/wiki.json"), // {nms: {name: {bg, ffx}}}: NMs whose wiki page is not their name (tools/make_wiki_names.py)
  ]);
  const [exitsData, waysData] = joinWarps(lineExits, groundWays, warpsData);
  const logos = new Set(names?.logos || []);
  const zones = data.zones.filter((z) => EXP_BY_KEY[z.exp]);
  for (const z of zones) z.en = z.name;
  const byId = new Map(zones.map((z) => [z.id, z]));
  const children = new Map();
  for (const z of zones) {
    if (z.parent == null) continue;
    if (!children.has(z.parent)) children.set(z.parent, []);
    children.get(z.parent).push(z);
  }
  const L = () => state.lang;
  const tr = (key, vars) => t(key, wordsFor(key, state.lang), vars); // (2.43.0) the page's words in English, game terms in the choice
  const nameOf = (z) => areaName(z, names, state.lang);
  // (2.43.0) Both names where there is room, the chosen language's first: the Japanese name, then "Western Altepa Desert"
  const dualHtml = (en, ja) => {
    const [a, b] = namePair(en, ja, state.lang);
    return b ? `${esc(a)} <span class="alt" lang="${state.lang === "ja" ? "en" : "ja"}">${esc(b)}</span>` : esc(a);
  };
  const areaDual = (z) => dualHtml(z.en, names?.zones?.[z.id]?.ja);
  const regionDual = (r) => dualHtml(r, names?.regions?.[r]);
  const landDual = (k) => dualHtml(LAND_BY_KEY[k]?.en || k, LAND_BY_KEY[k]?.ja);
  const expDual = (k) => dualHtml(expName(k, "en"), expName(k, "ja"));
  const byName = (a, b) => nameOf(a).localeCompare(nameOf(b), state.lang);

  const mapEl = $("map");
  let hashTimer = 0;
  const viewer = new MapViewer(mapEl, info, {
    onView: () => {
      drawMinimap();
      scheduleOverlay();
      clearTimeout(hashTimer);
      hashTimer = setTimeout(writeHash, 300);
    },
  });

  // ---- shapes and markers ----
  const els = new Map(); // id -> [elements]
  const frag = document.createDocumentFragment();
  for (const z of zones) {
    const list = [];
    if (z.shape) {
      const p = document.createElementNS(SVGNS, "path");
      p.setAttribute("d", ringsToPath(z.shape));
      p.setAttribute("class", "zone");
      p.dataset.id = z.id;
      p.dataset.exp = z.exp;
      viewer.svg.append(p);
      list.push(p);
    }
    if (!z.shape && z.at) {
      const m = document.createElement("button");
      m.type = "button";
      m.className = `marker k-${markerGroup(z)}${z.near ? " near" : ""}`;
      m.dataset.id = z.id;
      m.style.left = `${z.at[0]}px`;
      m.style.top = `${z.at[1]}px`;
      m.dataset.exp = z.exp;
      if (z.kind === "dungeon") m.innerHTML = '<svg aria-hidden="true"><use href="img/icons.svg#k-cave"/></svg>';
      frag.append(m);
      list.push(m);
    }
    els.set(z.id, list);
  }
  // an area shown only as a mark opens from its name too: a see-through plate on the name, under every mark, so that a
  // mark standing on the name still gets its own click
  const nameHits = document.createElement("div");
  nameHits.className = "name-hits";
  viewer.markers.append(nameHits, frag);

  // ---- colours by group (expansion colours come from the stylesheet; other groups are set here) ----
  const regionPalette = regionColors(regionOrder(zones));
  const colorOf = (z) => groupColor(state.group, groupKey(z, state.group), regionPalette);
  const groupName = (key) => {
    if (state.group === "land") return LAND_BY_KEY[key]?.[L()] || key;
    if (state.group === "region") return key === "none" ? tr("noRegion") : regionName(key, names, L());
    if (state.group === "kind") return kindName(key, WORDS);
    if (EXTRA_GROUPS[state.group]) return tr(key);
    return expName(key, L());
  };
  // a list group's heading: both names (lands, regions, expansions) where groupName has one
  const groupHtml = (key) => {
    if (state.group === "land") return landDual(key);
    if (state.group === "region" && key !== "none") return regionDual(key);
    if (state.group === "exp") return expDual(key);
    return esc(groupName(key));
  };
  // generated HTML carries data-gc="<colour>"; the CSP forbids style attributes, so the colour is set here
  const paint = (root) => {
    for (const el of root.querySelectorAll("[data-gc]")) el.style.setProperty("--c", el.dataset.gc);
  };
  function applyColors() {
    for (const z of zones) {
      for (const el of els.get(z.id)) {
        if (state.group === "exp") el.style.removeProperty("--c");
        else el.style.setProperty("--c", colorOf(z));
      }
    }
  }

  // ---- connections: one line per zone line between two areas ----
  const linkG = document.createElementNS(SVGNS, "g");
  linkG.setAttribute("class", "links");
  const links = [];
  const neighbours = new Map(zones.map((z) => [z.id, []]));
  const borderAt = new Map(); // "a-b" -> where the two areas meet on the map (zones.json links' third item)
  // the actual ways (each zone line, ship door, maw...) from where they are to where they land you (gates.js), drawn
  // in their own group: for every pair of areas when state.gates, else only for the selected or pointed-at area
  const gateG = document.createElementNS(SVGNS, "g");
  gateG.setAttribute("class", "gates");
  const extOf = (id) => mobsData?.zones?.[id]?.ext || null;
  const linkOf = new Map(); // "a-b" -> the link object (both ways round)
  const gateInfo = []; // every way drawn: { a, b, kind, pair } (the index is on its hit path, for the tooltip)
  const gateFor = (za, zb, kinds, cls, kind = "walk") => {
    // a way with a grey line drawn for it on the base map follows that line, ending where the line does
    const pairs = applyRoads(gateLinks(za, zb, kinds, extOf), roadsData?.[`${za.id}-${zb.id}`]);
    if (!pairs) return null;
    let lines = "", dots = "", approx = "", hits = "";
    for (const pair of pairs) {
      const { a, b, road } = pair;
      const d = road ? smoothPath(road) : Math.hypot(a.at[0] - b.at[0], a.at[1] - b.at[1]) > 4 ? linkPath(a.at, b.at, null, 0.08) : "";
      lines += d;
      // a wide unseen path over the line and its two ends takes the pointer (what the line is, on hover)
      hits += `<path class="gate-hit" data-gate="${gateInfo.length}" d="${d}M${a.at[0]} ${a.at[1]}h0M${b.at[0]} ${b.at[1]}h0"/>`;
      gateInfo.push({ a: za, b: zb, kind, pair });
      for (const s of [a, b]) {
        if (s.anchor || s.landing) continue; // a marker is its own end; a landing place is not a way out
        const d = `M${s.at[0]} ${s.at[1]}h0`;
        if (s.exact) dots += d;
        else approx += d;
      }
    }
    const g = document.createElementNS(SVGNS, "g");
    g.setAttribute("class", `gate ${cls}`);
    g.innerHTML = `<path class="gate-line under" d="${lines}"/><path class="gate-line" d="${lines}"/><path class="gate-dot under" d="${dots}${approx}"/><path class="gate-dot" d="${dots}"/><path class="gate-dot approx" d="${approx}"/>${hits}`;
    gateG.append(g);
    return { el: g, pairs };
  };
  const addLink = (l) => {
    links.push(l);
    linkOf.set(`${l.a.id}-${l.b.id}`, l);
    linkOf.set(`${l.b.id}-${l.a.id}`, l);
  };
  const WALK = new Set(["walk"]);
  let mapHot = null; // the area under the pointer on the map
  // an area's other era: a past ([S]) area and the present-day area whose drawing it shares (zone.twin)
  const eraOf = new Map();
  for (const z of zones) {
    if (z.twin == null || !byId.has(z.twin)) continue;
    eraOf.set(z.id, z.twin);
    eraOf.set(z.twin, z.id);
  }
  for (const [a, b, at] of data.links || []) {
    const za = byId.get(a), zb = byId.get(b);
    if (at) {
      borderAt.set(`${a}-${b}`, at);
      borderAt.set(`${b}-${a}`, at);
    }
    if (!za?.at || !zb?.at) continue;
    // a curve through where the two areas meet (or bent a little when they don't touch on the map)
    const ln = document.createElementNS(SVGNS, "path");
    ln.setAttribute("d", linkPath(za.at, zb.at, at, 0.12));
    ln.setAttribute("class", "link");
    linkG.append(ln);
    addLink({ a: za, b: zb, el: ln, gate: gateFor(za, zb, WALK, "") });
    neighbours.get(a).push(zb);
    neighbours.get(b).push(za);
  }
  // boats, airships and the hand-written entrances (waypoints, doors, portals) as dashed lines
  const wayKind = new Map(); // "a-b" -> how the two connect other than walking
  const addWay = (a, b, kind) => {
    const za = byId.get(a), zb = byId.get(b);
    if (!za || !zb) return;
    wayKind.set(`${a}-${b}`, kind);
    wayKind.set(`${b}-${a}`, kind);
    if (!neighbours.get(a).includes(zb)) neighbours.get(a).push(zb);
    if (!neighbours.get(b).includes(za)) neighbours.get(b).push(za);
    if (!za.at || !zb.at) return;
    const ln = document.createElementNS(SVGNS, "path"); // sea and warp routes arc more
    ln.setAttribute("d", linkPath(za.at, zb.at, null, kind === "boat" || kind === "airship" ? 0.2 : 0.15));
    ln.setAttribute("class", `link way way-${kind}`);
    linkG.append(ln);
    if (!linkOf.has(`${a}-${b}`)) addLink({ a: za, b: zb, el: ln, gate: gateFor(za, zb, new Set([kind]), `way way-${kind}`, kind) });
    else links.push({ a: za, b: zb, el: ln });
  };
  for (const [a, b, kind] of data.ships || []) addWay(a, b, kind);
  for (const [a, b, kind] of data.entrances || []) addWay(a, b, kind);
  // one frame around each region, over the coloured areas
  const frameG = document.createElementNS(SVGNS, "g");
  frameG.setAttribute("class", "region-frames");
  const frames = setupRegionFrames(frameG, ringsToPath);
  const updateFrames = () => frames.show($("showRegions").checked ? zones.filter((z) => state.exps.has(z.exp)) : null);
  mapEl.addEventListener("pointerover", (ev) => frames.hot(ev.target.closest?.(".lbl.region")?.dataset.region ?? null));
  viewer.svg.append(frameG, linkG, gateG); // above the coloured areas, below the markers
  const graph = buildGraph(data);
  // the marker areas that stay on the zoomed-out map with their connections: undrawn fields, and areas on the way
  // between two main areas (so the map shows how to get everywhere without clicking)
  const through = throughAreas(zones, graph);
  for (const id of through) for (const el of els.get(id) || []) el.classList.add("through");
  const wayName = (kind) => (kind && kind !== "walk" ? tr(`way${kind[0].toUpperCase()}${kind.slice(1)}`) : "");

  // the route on the world map: a thick line through the areas on the way, numbered stops
  const routeG = document.createElementNS(SVGNS, "g");
  routeG.setAttribute("class", "route");
  viewer.svg.append(routeG);
  const routeStops = document.createElement("div");
  routeStops.className = "route-stops";
  viewer.markers.append(routeStops);

  // ---- names on the map: one per placed area, one per region with drawn areas ----
  const labels = []; // { key, el, kind, drawn, at, zone?, region?, offset, w, h }
  const lfrag = document.createDocumentFragment();
  const areaNames = new Map(); // area id -> its name on the map
  for (const z of zones) {
    if (!z.at) continue;
    const el = document.createElement("span");
    el.className = `lbl${z.shape ? " on-shape" : z.kind === "dungeon" ? " on-cave" : ""}`;
    el.style.left = `${z.at[0]}px`;
    el.style.top = `${z.at[1]}px`;
    lfrag.append(el);
    areaNames.set(z.id, el);
    let hit = null;
    if (!z.shape) {
      hit = document.createElement("span");
      hit.className = el.className.replace("lbl", "name-hit");
      hit.dataset.id = z.id;
      hit.style.left = el.style.left;
      hit.style.top = el.style.top;
      nameHits.append(hit);
    }
    // below: how far under the spot the name starts (screen px; the same numbers as .lbl in style.css)
    labels.push({ key: `z${z.id}`, el, hit, kind: z.kind, drawn: !!z.shape, at: z.at, zone: z, below: z.shape ? 0 : z.kind === "dungeon" ? 15 : 8 });
  }
  for (const [region, at] of regionAnchors(zones)) {
    const el = document.createElement("span");
    el.className = "lbl region";
    el.dataset.region = region;
    el.style.left = `${at[0]}px`;
    el.style.top = `${at[1]}px`;
    lfrag.append(el);
    labels.push({ key: `r${region}`, el, kind: "region", drawn: false, at, region, below: 0 });
  }
  viewer.labels.append(lfrag);
  const look = setupLook({ mapEl, elsOf: (id) => [...(els.get(id) || []), areaNames.get(id)].filter(Boolean) });
  const regionZones = new Map();
  for (const z of zones) if (z.region) (regionZones.get(z.region) || regionZones.set(z.region, []).get(z.region)).push(z);

  // label text in the page language (and the other one under it in "both"), then measure each once
  function renderLabelTexts() {
    mapEl.classList.toggle("hide-names", state.names === "off");
    if (state.names === "off") return;
    for (const lb of labels) {
      if (lb.zone) {
        const sub = state.names === "both" ? otherName(lb.zone, names, L()) : "";
        lb.el.innerHTML = `<b>${esc(nameOf(lb.zone))}</b>${sub ? `<small>${esc(sub)}</small>` : ""}`;
      } else {
        lb.el.textContent = regionName(lb.region, names, L());
      }
    }
    for (const lb of labels) {
      lb.w = lb.el.offsetWidth;
      lb.h = lb.el.offsetHeight;
      if (!lb.hit) continue;
      lb.hit.style.width = `${lb.w}px`;
      lb.hit.style.height = `${lb.h}px`;
    }
    updateLabels();
  }

  // Is an area's marker or shape on the map right now (filters, layer switches, zoom)?
  const LAYER_BOX = { city: "showCities", dungeon: "showDungeons", other: "showOther" };
  const layerOn = (z) => !!z.shape || !LAYER_BOX[markerGroup(z)] || $(LAYER_BOX[markerGroup(z)]).checked;
  // the areas the selected one leads to stay on the map whatever the layer switches and the zoom say, so that every
  // one of its ways out has its line (as many as the exits on its own map)
  const selNb = new Set();
  function markNeighbours() {
    for (const id of selNb) for (const el of els.get(id) || []) el.classList.remove("nb");
    selNb.clear();
    for (const o of state.selected != null ? neighbours.get(state.selected) || [] : []) {
      selNb.add(o.id);
      for (const el of els.get(o.id) || []) el.classList.add("nb");
    }
  }
  const isShown = (z, band) => state.exps.has(z.exp) && (layerOn(z) || selNb.has(z.id))
    && (band !== "far" || z.kind === "city" || !!z.shape || through.has(z.id) || z.id === state.selected || z.id === state.hover?.id || selNb.has(z.id));

  function updateLabels() {
    if (state.names === "off") return;
    const v = viewer.view, band = zoomBand(v.s);
    const items = [];
    for (const lb of labels) { // (those off the screen too: else which names fit would change as the map is moved)
      let prio;
      if (lb.zone) {
        if (!isShown(lb.zone, band)) continue;
        prio = lb.zone.id === state.selected || lb.zone.id === state.hover?.id ? 99
          : labelPriority(lb.kind, lb.drawn, band) || (band === "far" && through.has(lb.zone.id) ? 1 : 0);
      } else {
        if (!regionZones.get(lb.region)?.some((z) => state.exps.has(z.exp))) continue;
        prio = labelPriority("region", false, band);
      }
      if (!prio) continue;
      const p = worldToScreen(v, lb.at[0], lb.at[1]);
      const x = p.x - lb.w / 2, y = lb.below ? p.y + lb.below : p.y - lb.h / 2;
      items.push({ key: lb.key, x, y, w: lb.w, h: lb.h, prio });
    }
    const shown = declutter(items);
    for (const lb of labels) {
      lb.el.classList.toggle("show", shown.has(lb.key));
      lb.hit?.classList.toggle("show", shown.has(lb.key));
    }
  }

  // lines show when both ends are on the map; those of the selected or pointed-at area stand out
  // with "each zone line" on, every pair of areas shows its actual ways; otherwise one line per pair, and the selected
  // or pointed-at area's own ways replace its lines (shown even with the connections switched off)
  function updateLinks() {
    mapEl.classList.toggle("hide-links", !state.links);
    const band = zoomBand(viewer.view.s);
    const hot = new Set([state.selected, state.hover?.id].filter((id) => id != null));
    const all = state.links && state.gates;
    const era = state.selected != null ? eraOf.get(state.selected) : null;
    mapEl.classList.toggle("links-hot", hot.size > 0 || !!mapHot);
    mapEl.classList.toggle("gates-all", all);
    for (const l of links) {
      const shown = isShown(l.a, band) && isShown(l.b, band);
      const isHot = hot.has(l.a.id) || hot.has(l.b.id);
      // the area under the pointer, and the selected area's other era (its past twin, or the present-day one)
      const warm = (!!mapHot && (l.a === mapHot || l.b === mapHot)) || (era != null && !isHot && (l.a.id === era || l.b.id === era));
      const gateOn = !!l.gate && shown && (all || isHot || warm);
      l.el.classList.toggle("off", !state.links || !shown || gateOn);
      l.el.classList.toggle("hot", isHot);
      l.el.classList.toggle("near-hot", warm);
      if (!l.gate) continue;
      l.gate.el.classList.toggle("off", !gateOn);
      l.gate.el.classList.toggle("hot", isHot);
      l.gate.el.classList.toggle("near-hot", warm && !isHot);
    }
  }

  // names, lines and the hover pointer follow the view, at most once a frame. What fits beside what hangs on the zoom
  // alone, so moving the map lays nothing out again: pictures jumped and names blinked at every pause of a drag
  let overlayRaf = 0, lastBand = null, laidScale = null;
  function scheduleOverlay() {
    if (overlayRaf) return;
    overlayRaf = requestAnimationFrame(() => {
      overlayRaf = 0;
      const band = zoomBand(viewer.view.s);
      if (band !== lastBand) {
        lastBand = band;
        updateLinks();
      }
      placePointer();
      if (viewer.view.s === laidScale) return;
      laidScale = viewer.view.s;
      updateLabels();
      if (lib.ok) lib.declutterSoon();
      live?.declutterSoon?.();
    });
  }

  // ---- pointing at an area from the list, search or info card: highlight it, ring it, arrow if off screen ----
  const locator = document.createElement("div");
  locator.className = "locator";
  locator.hidden = true;
  viewer.markers.append(locator);
  function setHover(z) {
    if (state.hover === z) return;
    if (state.hover) for (const el of els.get(state.hover.id)) el.classList.remove("hl");
    state.hover = z;
    if (z) {
      for (const el of els.get(z.id)) el.classList.add("hl");
      if (z.at) {
        locator.style.left = `${z.at[0]}px`;
        locator.style.top = `${z.at[1]}px`;
        locator.style.setProperty("--c", colorOf(z));
      }
    }
    locator.hidden = !z?.at;
    $("pointerName").textContent = z ? nameOf(z) : "";
    updateLinks();
    updateLabels();
    placePointer();
    drawMinimap();
  }
  function placePointer() {
    const z = state.hover, ptr = $("pointer");
    if (!z?.at) {
      ptr.hidden = true;
      return;
    }
    const p = worldToScreen(viewer.view, z.at[0], z.at[1]);
    const edge = edgePointer(p.x, p.y, viewer.screen.w, viewer.screen.h, { left: panelEdge() });
    ptr.hidden = !edge;
    if (!edge) return;
    ptr.style.transform = `translate(${edge.x}px, ${edge.y}px)`;
    ptr.querySelector(".pointer-arrow").style.transform = `translate(-50%, -50%) rotate(${edge.angle}deg)`;
    ptr.classList.toggle("flip", edge.x > viewer.screen.w / 2);
  }
  const hoverTarget = (ev) => {
    const g = ev.target.closest?.("[data-goto]");
    return g && !mapEl.contains(g) ? byId.get(Number(g.dataset.goto)) : null;
  };
  document.addEventListener("pointerover", (ev) => {
    if (ev.pointerType === "touch") return;
    const z = hoverTarget(ev);
    if (z || state.hover) setHover(z);
  });
  document.addEventListener("focusin", (ev) => {
    const z = hoverTarget(ev);
    if (z || state.hover) setHover(z);
  });

  // An expansion's logo from the client, else its name as text.
  const logo = (key, cls = "logo") => (logos.has(`${key}-${L()}`)
    ? `<img class="${cls}" src="game/logos/${key}-${L()}.png" alt="${esc(expName(key, L()))}">`
    : `<span class="${cls} logo-text">${esc(expName(key, L(), true))}</span>`);

  // ---- expansion chips ----
  const counts = countByExpansion(zones);
  const chips = new Map();
  for (const e of EXPANSIONS) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "chip";
    b.dataset.exp = e.key;
    b.addEventListener("click", () => {
      if (state.exps.has(e.key)) state.exps.delete(e.key);
      else state.exps.add(e.key);
      applyFilters();
    });
    chips.set(e.key, b);
    $("exps").append(b);
  }
  function renderChips() {
    for (const e of EXPANSIONS) {
      const b = chips.get(e.key);
      b.title = `${expName(e.key, L())} (${e.year}): ${counts[e.key]}`;
      b.innerHTML = `<span class="sw"></span><span class="nm">${logo(e.key, "chip-logo")}</span><span class="yr">${e.year}</span><span class="ct">${counts[e.key]}</span>`;
    }
  }

  // ---- language ----
  function applyLanguage() {
    document.documentElement.lang = WORDS; // (2.43.0) the page's words stay English; game names carry their own lang
    document.title = "Vana'diel Atlas: Final Fantasy XI world map by expansion";
    for (const el of document.querySelectorAll("[data-i18n]")) el.textContent = tr(el.dataset.i18n);
    document.querySelector('[data-names="main"]').textContent = tr(L() === "ja" ? "namesJa" : "namesMain"); // the chosen language
    for (const el of document.querySelectorAll("[data-i18n-ph]")) el.placeholder = tr(el.dataset.i18nPh);
    for (const el of document.querySelectorAll("[data-i18n-title]")) el.title = tr(el.dataset.i18nTitle);
    for (const el of document.querySelectorAll("[data-i18n-aria]")) el.setAttribute("aria-label", tr(el.dataset.i18nAria));
    for (const b of document.querySelectorAll("[data-lang]")) b.setAttribute("aria-pressed", String(b.dataset.lang === L()));
    // search matches both languages: the shown name, and the other one as an extra name
    for (const z of zones) {
      const ja = names?.zones?.[z.id]?.ja;
      z.name = nameOf(z);
      z.aka = [L() === "ja" ? z.en : ja].filter(Boolean);
    }
    for (const z of zones) for (const el of els.get(z.id)) if (el.tagName === "BUTTON") el.setAttribute("aria-label", z.name);
    renderChips();
    renderLabelTexts();
    if (lib.ok) lib.applyLanguage();
    items?.applyLanguage();
    live?.applyLanguage();
    trip?.applyLanguage();
    applyFilters();
    if (state.selected != null) renderInfo(byId.get(state.selected));
    if (lb.zone) openLightbox(lb.zone, lb.idx);
    if (search.value) renderResults();
  }
  // (2.43.0) One language switch, shared with the World monitor: inside its World map tab the top bar's EN | JP chooses
  // (this switch is hidden there; the monitor tells this frame of a change, and the storage key is the same); opened on
  // its own, this switch chooses and keeps the same key.
  const framed = window.top !== window;
  const readShared = () => {
    try { return localStorage.getItem(LANG_KEY); } catch { return null; } // storage blocked: the monitor's message tells
  };
  function setLanguage(value, { keep = false } = {}) {
    if (value !== "en" && value !== "ja") return;
    if (keep) try { localStorage.setItem(LANG_KEY, value); } catch { /* storage blocked: this visit only */ }
    if (value === state.lang) return;
    state.lang = value;
    saveSettings();
    applyLanguage();
  }
  document.querySelector(".search .lang").hidden = framed;
  for (const b of document.querySelectorAll("[data-lang]")) b.addEventListener("click", () => setLanguage(b.dataset.lang, { keep: true }));
  window.addEventListener("message", (ev) => {
    if (ev.origin !== location.origin || ev.source !== window.parent) return;
    if (ev.data?.wmLang) setLanguage(ev.data.wmLang);
    if (ev.data?.wmSpot) showSpot(ev.data.wmSpot);
    if (ev.data?.wmNmCounts) {
      nmCounts = ev.data.wmNmCounts;
      paintNmsHere();
    }
  });
  // "NMs here", in the right-click menu and on an area's card: opens the World monitor's NMs tab at that area. nmCounts:
  // { area: [the NMs its filters show, all of them] }, told by the monitor's page
  let nmCounts = null;
  function nmsHereText(id) { // '' where the area has no NMs, or outside the monitor
    const [shown, all] = nmCounts?.[id] || [0, 0];
    return !all ? "" : shown === all ? tr("nmsHere", { n: all }) : tr("nmsHereOf", { n: shown, all });
  }
  const openNms = (id) => window.parent.postMessage({ wmNms: id }, location.origin);
  function paintNmsHere() {
    const b = $("nmsHere");
    if (!b || state.selected == null) return;
    b.textContent = nmsHereText(state.selected);
    b.parentElement.hidden = !b.textContent;
  }
  window.addEventListener("storage", (ev) => { if (ev.key === LANG_KEY && ev.newValue) setLanguage(ev.newValue); });

  // ---- filters ----
  function applyFilters() {
    // (1.26.0, the user: "remove this part") the "World as of" timeline is gone: the expansion buttons choose
    for (const [k, b] of chips) b.setAttribute("aria-pressed", String(state.exps.has(k)));
    for (const z of zones) {
      const on = state.exps.has(z.exp);
      for (const el of els.get(z.id)) el.classList.toggle("off", !on);
    }
    if (lib.ok) lib.onFilters();
    items?.onFilters();
    trip?.shownChanged();
    renderList();
    renderLegend();
    updateLinks();
    updateLabels();
    updateFrames();
    drawMinimap();
    writeHash();
    if (infoCard?.data && peopleIndex?.[infoCard.z.id]) renderPointsUi(); // the people a later expansion added
  }

  $("allBtn").addEventListener("click", () => {
    state.exps = new Set(EXP_KEYS);
    applyFilters();
  });
  $("noneBtn").addEventListener("click", () => {
    state.exps = new Set();
    applyFilters();
  });

  const layerToggles = { showShapes: "hide-shapes", showCities: "hide-city", showDungeons: "hide-dungeon", showOther: "hide-other" };
  for (const [id, cls] of Object.entries(layerToggles)) {
    $(id).addEventListener("change", (ev) => {
      mapEl.classList.toggle(cls, !ev.target.checked);
      updateLinks();
      updateLabels();
      if (lib.ok) lib.update();
      saveSettings();
    });
  }
  $("showRegions").addEventListener("change", () => {
    updateFrames();
    saveSettings();
  });
  $("showLinks").addEventListener("change", (ev) => {
    state.links = ev.target.checked;
    $("showGates").disabled = !state.links;
    updateLinks();
    saveSettings();
  });
  $("showGates").addEventListener("change", (ev) => {
    state.gates = ev.target.checked;
    updateLinks();
    saveSettings();
  });
  function setNames(mode) {
    state.names = NAME_MODES.includes(mode) ? mode : "main";
    for (const b of document.querySelectorAll("[data-names]")) b.setAttribute("aria-pressed", String(b.dataset.names === state.names));
    renderLabelTexts();
  }
  for (const b of document.querySelectorAll("[data-names]")) {
    b.addEventListener("click", () => {
      setNames(b.dataset.names);
      saveSettings();
    });
  }

  // ---- colour and group by ----
  let lastGroup = "exp"; // the grouping to go back to when the map stops being coloured by one of site.js's own
  function setGroup(mode) {
    state.group = GROUP_MODES.includes(mode) && (!EXTRA_GROUPS[mode] || lib.ok) ? mode : "exp";
    if (!EXTRA_GROUPS[state.group]) lastGroup = state.group;
    for (const b of document.querySelectorAll("[data-group]")) b.setAttribute("aria-pressed", String(b.dataset.group === state.group));
    mapEl.dataset.group = state.group;
    lib.groupChanged?.();
    refreshGroup();
    if (state.selected != null) renderInfo(byId.get(state.selected));
  }
  function refreshGroup() {
    applyColors();
    renderList();
    renderLegend();
    drawMinimap();
  }
  for (const b of document.querySelectorAll("[data-group]")) {
    b.addEventListener("click", () => {
      setGroup(b.dataset.group);
      saveSettings();
    });
  }
  const setGroupSaved = (mode) => {
    setGroup(mode);
    saveSettings();
  };
  // the groups of the shown areas, as swatches; click one to fly to it
  function renderLegend() {
    const box = $("legend");
    box.hidden = state.group === "exp";
    if (box.hidden) return;
    const shown = zones.filter((z) => state.exps.has(z.exp));
    const groups = groupZones(shown, state.group, groupOrder(state.group, zones));
    box.innerHTML = [...groups].map(([k, zs]) => `<button type="button" class="leg" data-leg="${esc(k)}" data-gc="${groupColor(state.group, k, regionPalette)}" title="${esc(tr("legendHint"))}"><span class="sw"></span><span class="leg-nm">${esc(groupName(k))}</span><span class="count">${zs.length}</span></button>`).join("");
    paint(box);
  }
  $("legend").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-leg]");
    if (b) flyToGroup(groupMembers(b.dataset.leg, false));
  });
  // a group's areas: those the list shows (expansions and search), or the legend's (expansions only)
  function groupMembers(key, listed) {
    const from = listed ? filterZones(zones, { exps: state.exps, query: state.query }) : zones.filter((z) => state.exps.has(z.exp));
    return from.filter((z) => groupKey(z, state.group) === key);
  }
  function flyToGroup(zs) {
    const pts = zs.filter((z) => z.at).flatMap((z) => (z.shape ? z.shape.flat() : [z.at]));
    if (pts.length) flyToBox(bbox([pts]), 0.75, 0.6);
  }
  // (2.55.0) the group pointed at: its areas stand out, the others fade (#map.grp-focus, .grp-in)
  let hotGroup = null;
  function setHotGroup(key, listed = true) {
    if (hotGroup === key) return;
    for (const list of els.values()) for (const el of list) el.classList.remove("grp-in");
    hotGroup = key;
    mapEl.classList.toggle("grp-focus", key != null);
    if (key == null) return;
    for (const z of groupMembers(key, listed)) for (const el of els.get(z.id) || []) el.classList.add("grp-in");
  }

  // (monitor 2.44.1, user: "option to totally remove coloured zone") the left end is Off: no fill and no outline, the
  // areas still light up when pointed at or picked, and still take clicks
  function applyStrength() {
    const v = Number($("opacity").value);
    mapEl.style.setProperty("--fill", String(v));
    mapEl.classList.toggle("no-colour", v === 0);
    $("opacityOut").textContent = v === 0 ? tr("strengthOff") : `${Math.round((v / 0.8) * 100)}%`;
  }
  $("opacity").addEventListener("input", () => {
    applyStrength();
    saveSettings();
  });
  $("panelToggle").addEventListener("click", () => {
    const open = $("panelToggle").getAttribute("aria-expanded") !== "true";
    setPanel(open);
    saveSettings();
  });
  // ---- the panel's pages (1.25.0): one at a time, each keeping where it was scrolled to ----
  const ptabScroll = {};
  const monBoxes = () => [$("mobBox"), $("huntBox")].filter(Boolean); // the Monsters page's lists (a page may have one)
  function setPanelTab(tab, { save = true } = {}) {
    const btn = document.querySelector(`#ptabs [data-ptab="${tab}"]`);
    if (!btn || btn.hidden) tab = "map";
    if (state.ptab) ptabScroll[state.ptab] = $("panelBody").scrollTop;
    // (monitor 2.44.2, user: "auto stop showing monster selected in monsters tab when switch to other tab")
    if (state.ptab === "mon" && tab !== "mon" && lib.focused?.()) lib.setFocus(null);
    if (state.ptab === "items" && tab !== "items") items?.unfocus(); // (2.82.0) the same for the item picked
    state.ptab = tab;
    for (const b of document.querySelectorAll("#ptabs [data-ptab]")) {
      b.setAttribute("aria-selected", String(b.dataset.ptab === tab));
      b.tabIndex = b.dataset.ptab === tab ? 0 : -1;
    }
    for (const p of document.querySelectorAll("[data-ptab-panel]")) p.hidden = p.dataset.ptabPanel !== tab;
    // (monitor 2.44.0, user: "temporarily turn off other things shown on the map") the Monsters page shows the areas and
    // the monsters only: key places (HNMs, NMs, teleports), live marks, travel lines and connections hide meanwhile
    mapEl.classList.toggle("mon-view", tab === "mon" || tab === "items"); // (2.82.0) the Items page too
    if (tab === "items") items?.opened();
    // the Monsters page is not left all folded: the library opens the first time
    if (tab === "mon" && !monBoxes().some((b) => b.open) && !$("mobBox").hidden) $("mobBox").open = true;
    $("panelBody").scrollTop = ptabScroll[tab] || 0;
    if (tab === "areas") showListSel(); // (2.56.0) an area picked on the map meanwhile
    if (save) saveSettings();
  }
  $("ptabs").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-ptab]");
    if (b) setPanelTab(b.dataset.ptab);
  });
  $("ptabs").addEventListener("keydown", (ev) => {
    if (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight") return;
    const shown = [...document.querySelectorAll("#ptabs [data-ptab]")].filter((b) => !b.hidden);
    const i = shown.findIndex((b) => b.dataset.ptab === state.ptab);
    const next = shown[(i + (ev.key === "ArrowRight" ? 1 : shown.length - 1)) % shown.length];
    setPanelTab(next.dataset.ptab);
    next.focus();
    ev.preventDefault();
  });

  function setPanel(open) {
    $("panelToggle").setAttribute("aria-expanded", String(open));
    $("panel").classList.toggle("collapsed", !open);
  }

  // ---- the panel's width: drag its right edge, arrow keys on the handle, double-click for the default ----
  function setPanelWidth(w) {
    state.panelW = panelWidth(w, window.innerWidth);
    $("panel").style.setProperty("--panel-w", `${state.panelW}px`);
    $("panelResize").setAttribute("aria-valuenow", String(state.panelW));
    placePointer();
  }
  // the info card's width, the same way from its left edge (dragging left makes it wider)
  function setInfoWidth(w) {
    state.infoW = infoWidth(w, window.innerWidth);
    $("info").style.setProperty("--info-w", `${state.infoW}px`);
    $("infoResize").setAttribute("aria-valuenow", String(state.infoW));
    sizePoints($("miniPts"));
  }
  // a drag handle: width(pointer x) while dragging, `grow` = +1 when the arrow right widens it, -1 when left does
  function resizeHandle(handle, { width, set, current, reset, grow }) {
    handle.addEventListener("pointerdown", (ev) => {
      ev.preventDefault();
      handle.setPointerCapture(ev.pointerId);
      document.body.classList.add("resizing");
    });
    handle.addEventListener("pointermove", (ev) => {
      if (handle.hasPointerCapture(ev.pointerId)) set(width(ev.clientX));
    });
    const end = (ev) => {
      if (!handle.hasPointerCapture(ev.pointerId)) return;
      handle.releasePointerCapture(ev.pointerId);
      document.body.classList.remove("resizing");
      saveSettings();
    };
    handle.addEventListener("pointerup", end);
    handle.addEventListener("pointercancel", end);
    handle.addEventListener("dblclick", () => {
      set(reset);
      saveSettings();
    });
    handle.addEventListener("keydown", (ev) => {
      const step = { ArrowLeft: -16, ArrowRight: 16 }[ev.key];
      if (!step) return;
      ev.preventDefault();
      ev.stopPropagation(); // not the map's arrow keys
      set(current() + step * grow);
      saveSettings();
    });
  }
  resizeHandle($("panelResize"), {
    width: (x) => x - $("panel").getBoundingClientRect().left, set: setPanelWidth, current: () => state.panelW, reset: PANEL_WIDTH, grow: 1,
  });
  resizeHandle($("infoResize"), {
    width: (x) => $("info").getBoundingClientRect().right - x, set: setInfoWidth, current: () => state.infoW, reset: INFO_WIDTH, grow: -1,
  });
  window.addEventListener("resize", () => {
    setPanelWidth(state.panelW);
    setInfoWidth(state.infoW);
  });

  // ---- tooltip ----
  const tip = $("tip");
  // the area under the pointer on the map lights up its connections, and its mark and name (from either of them)
  function setMapHot(z) {
    if (mapHot === z) return;
    const light = (o, on) => {
      for (const el of o ? [...(els.get(o.id) || []), areaNames.get(o.id)] : []) el?.classList.toggle("hot", on);
    };
    light(mapHot, false);
    light(z, true);
    mapHot = z;
    updateLinks();
  }
  // what a connection's line is: the two areas, how you cross, whose exit it is
  const wayNote = new Map(); // "a-b" -> the entrance's own name ({ en, ja }), e.g. "Cavernous Maw (to Abyssea)"
  for (const [a, b, , en, ja] of data.entrances || []) {
    wayNote.set(`${a}-${b}`, { en, ja });
    wayNote.set(`${b}-${a}`, { en, ja });
  }
  function gateTip({ a, b, kind, pair }) {
    const note = wayNote.get(`${a.id}-${b.id}`)?.[L()];
    const how = kind === "walk" ? tr("gateWalk")
      : kind === "boat" || kind === "airship" ? tr("gateShip", { way: wayName(kind) })
        : tr("gateWarp", { way: note || wayName(kind) });
    const sel = state.selected != null ? byId.get(state.selected) : null;
    const era = sel ? eraOf.get(sel.id) : null;
    const own = sel && (a === sel || b === sel);
    const eraZone = !own && era != null ? [a, b].find((z) => z.id === era) : null;
    const role = own ? tr("gateOwn", { a: nameOf(sel) }) : eraZone ? tr("gateEra", { a: nameOf(eraZone), b: nameOf(sel) }) : "";
    const ends = [pair.a, pair.b];
    const place = pair.road ? tr("gateRoad") : ends.some((e) => !e.exact && !e.anchor && !e.landing) ? tr("gateApprox") : "";
    return `<b>${esc(nameOf(a))} ⇄ ${esc(nameOf(b))}</b><span class="tip-sub">${esc(how)}</span>`
      + `${role ? `<span class="tip-kind tip-role${own ? " own" : ""}">${esc(role)}</span>` : ""}`
      + `${place ? `<span class="tip-kind">${esc(place)}</span>` : ""}`;
  }
  const zoneOf = (target) => {
    const el = target?.closest?.("[data-id]");
    return el && mapEl.contains(el) ? byId.get(Number(el.dataset.id)) : null;
  };
  mapEl.addEventListener("pointermove", (ev) => {
    if (viewer.pointers.size || mapEl.classList.contains("panning")) { // (dragged, or gliding on after a drag)
      tip.hidden = true;
      return;
    }
    const beat = live?.beatTipAt?.(ev.target);
    const kp = beat ? null : lib.ok ? lib.kpAt(ev.target) : null;
    if (beat || kp) {
      tip.innerHTML = beat || lib.kpTip(kp);
      tip.hidden = false;
      const r = tip.getBoundingClientRect();
      const y = ev.clientY + 18 + r.height > window.innerHeight ? ev.clientY - r.height - 10 : ev.clientY + 18;
      tip.style.transform = `translate(${Math.min(window.innerWidth - r.width - 8, ev.clientX + 14)}px, ${y}px)`;
      if (mapHot) setMapHot(null);
      return;
    }
    const gateEl = ev.target.closest?.(".gate-hit");
    if (gateEl) {
      tip.innerHTML = gateTip(gateInfo[Number(gateEl.dataset.gate)]);
      tip.hidden = false;
      const r = tip.getBoundingClientRect();
      const y = ev.clientY + 18 + r.height > window.innerHeight ? ev.clientY - r.height - 10 : ev.clientY + 18;
      tip.style.transform = `translate(${Math.min(window.innerWidth - r.width - 8, ev.clientX + 14)}px, ${y}px)`;
      return;
    }
    const regionEl = ev.target.closest?.(".lbl.region");
    if (regionEl) {
      const r = regionEl.dataset.region;
      const n = (regionZones.get(r) || []).filter((o) => state.exps.has(o.exp)).length;
      const other = L() === "ja" ? r : names?.regions?.[r];
      tip.innerHTML = `<b>${esc(regionName(r, names, L()))}</b>${other && other !== regionName(r, names, L()) ? `<span class="tip-sub">${esc(other)}</span>` : ""}<span class="tip-kind">${esc(tr("regionTip", { n }))}</span>`;
      tip.hidden = false;
      tip.style.transform = `translate(${Math.min(window.innerWidth - 240, ev.clientX + 14)}px, ${ev.clientY + 18}px)`;
      return;
    }
    const badge = lib.ok ? lib.badgeAt(ev.target) : null; // (2.51.0) a monster's badge stands for its area
    const z = badge?.z || zoneOf(ev.target);
    if (!z || (!badge && ev.target.classList.contains("off"))) {
      tip.hidden = true;
      if (mapHot) setMapHot(null);
      return;
    }
    if (mapHot !== z) setMapHot(z);
    const hasMap = gameMaps?.[z.id]?.length;
    const sub = otherName(z, names, L());
    const grp = state.group !== "exp" ? `<span class="tip-exp" data-gc="${colorOf(z)}">${esc(groupName(groupKey(z, state.group)))}</span>` : "";
    tip.innerHTML = `<b>${esc(nameOf(z))}</b>${sub ? `<span class="tip-sub">${esc(sub)}</span>` : ""}${grp}<span class="tip-exp" data-exp="${z.exp}">${esc(expName(z.exp, L(), true))}</span>`
      + `${z.kind !== "field" ? `<span class="tip-kind">${esc(kindName(z.kind, WORDS))}</span>` : ""}`
      + `${hasMap ? `<span class="tip-kind">${esc(tr("areaMap"))} ×${hasMap}</span>` : ""}`
      + `${pointsIndex?.[z.id] ? `<span class="tip-kind">${esc(tr("ptCounts", { nm: pointsIndex[z.id][0], q: pointsIndex[z.id][1], m: pointsIndex[z.id][2] }))}</span>` : ""}`
      + `${badge ? `<span class="tip-kind">${esc(tr("kpClick"))}</span>` : ""}`;
    paint(tip);
    tip.hidden = false;
    const r = tip.getBoundingClientRect();
    const x = Math.min(window.innerWidth - r.width - 8, ev.clientX + 14);
    const y = ev.clientY + 18 + r.height > window.innerHeight ? ev.clientY - r.height - 10 : ev.clientY + 18;
    tip.style.transform = `translate(${x}px, ${y}px)`;
  });
  mapEl.addEventListener("pointerleave", () => {
    tip.hidden = true;
    setMapHot(null);
  });
  mapEl.addEventListener("click", (ev) => {
    if (viewer.wasDrag()) return;
    const kp = lib.ok ? lib.kpAt(ev.target) : null;
    if (kp) {
      tip.hidden = true;
      lib.kpClick(kp, ev.target.closest(".kp"));
      return;
    }
    const badge = lib.ok ? lib.badgeAt(ev.target) : null; // (2.51.0) a monster's badge: its own area, not the one behind
    if (badge) {
      tip.hidden = true;
      lib.badgeClick(badge);
      return;
    }
    const region = ev.target.closest?.(".lbl.region")?.dataset.region;
    if (region) {
      flyToRegion(region);
      return;
    }
    // a click on a connection's line goes to the area under it (on open map it does nothing)
    const onGate = !!ev.target.closest?.(".gate-hit");
    const target = onGate
      ? document.elementsFromPoint(ev.clientX, ev.clientY).find((el) => el.dataset?.id != null && mapEl.contains(el)) || null
      : ev.target;
    if (onGate && !target) return;
    const z = zoneOf(target);
    if (state.picking) {
      if (z && state.selected != null) setRoute(state.selected, z.id);
      return;
    }
    if (z && !target.classList.contains("off")) select(z.id, { fly: false });
    else if (!z) select(null);
  });
  function flyToRegion(region) {
    const pts = zones.filter((o) => o.region === region && o.at && state.exps.has(o.exp)).flatMap((o) => (o.shape ? o.shape.flat() : [o.at]));
    if (pts.length) flyToBox(bbox([pts]), 0.75, 0.6);
  }

  // ---- selection and the info panel ----
  // ---- a spot named by the World monitor (a quest guide's map square): its area, floor and large map, and a pin ----
  let pin = null; // { zone, map, x, y (on the 512 picture), name, grid }
  async function showSpot(s) {
    const z = byId.get(s?.zone);
    if (!z) return;
    closeLightbox();
    live?.leaveMe?.(); // the view stays on the spot, not on you
    select(null);
    if (s.route) { // the ways there too: on the world map, or on the area's own map when you are in it
      const near = await trip.goTo({ zone: z.id, map: s.map, px: s.map != null ? s.x : null, py: s.y, name: s.name, grid: s.grid });
      if (!near) return;
      select(z.id);
      const floor = (gameMaps?.[z.id] || []).findIndex((f) => f.map === s.map);
      if (floor >= 0) infoCard.setFloor(floor);
      return;
    }
    pin = s.map != null ? s : null; // (an area without a spot: from the NMs tab)
    select(z.id);
    const idx = (gameMaps?.[z.id] || []).findIndex((f) => f.map === s.map);
    if (idx < 0) return;
    infoCard.setFloor(idx);
    openLightbox(z, idx);
    drawPins();
  }
  // the pin, on the card's map and the large one while each shows the spot's floor (beside the marks' SVG, which is
  // drawn over and over)
  let tripPin = null; // the same, for a suggested route's destination
  function drawPins() {
    for (const [box, zone, map] of [[$("miniMap"), infoCard?.z.id, infoCard?.floors[infoCard.shown]?.map], [$("lbFrame"), lb.zone?.id, lbMap()]]) {
      if (!box) continue;
      for (const old of box.querySelectorAll(":scope > .spot-pin")) old.remove();
      for (const p of [pin, tripPin]) {
        if (!p || p.zone !== zone || p.map !== map) continue;
        const el = document.createElement("span");
        el.className = `spot-pin${p.y < 70 ? " below" : ""}${p.x < 100 ? " left" : p.x > 412 ? " right" : ""}`;
        el.style.left = `${(p.x / 512) * 100}%`;
        el.style.top = `${(p.y / 512) * 100}%`;
        el.innerHTML = `<b>${esc(p.name)}${p.grid ? ` (${esc(p.grid)})` : ""}</b>`;
        box.append(el);
      }
    }
  }
  // what a right click is on, for "Suggest route": a spot of an area map (its picture's 512 x 512), a key place or an
  // area of the world map (its game position), or null
  function spotAt(ev) {
    const t = ev.target;
    const onMap = t.closest?.("#miniMap") ? ["miniMapImg", infoCard?.z, infoCard?.floors[infoCard.shown], infoCard?.data]
      : t.closest?.("#lbStage") ? ["lbImg", lb.zone, gameMaps?.[lb.zone?.id]?.[lb.idx], lb.data] : null;
    if (onMap) {
      const [imgId, z, floor, d] = onMap;
      if (!z || !floor) return null;
      const r = $(imgId).getBoundingClientRect();
      let px = ((ev.clientX - r.left) / r.width) * 512, py = ((ev.clientY - r.top) / r.height) * 512;
      let name = "";
      const g = t.closest(".pt"); // on a mark: its own spot and name
      const at = g && /translate\(([-\d.]+)[ ,]+([-\d.]+)\)/.exec(g.getAttribute("transform") || "");
      if (at && d) {
        [px, py] = [Number(at[1]), Number(at[2])];
        const i = Number(g.dataset.pi), pk = g.dataset.pk;
        name = (pk === "nm" ? d.nm[i]?.n : pk === "npc" ? d.npc[i]?.n : pk === "tp" ? d.tp[i]?.[1] : "") || "";
      }
      if (!(px >= 0 && px <= 512 && py >= 0 && py <= 512)) return null;
      return { zone: z.id, map: floor.map, px: Math.round(px * 10) / 10, py: Math.round(py * 10) / 10, name };
    }
    if (!mapEl.contains(t)) return null;
    const kp = lib.ok ? lib.kpAt(t) : null;
    if (kp) return { zone: kp.zone, x: kp.x, z: kp.z, name: kp.name, grid: kp.grid };
    const z = zoneOf(t) || zoneOf(document.elementsFromPoint(ev.clientX, ev.clientY).find((el) => el.dataset?.id != null && mapEl.contains(el)));
    if (!z || !state.exps.has(z.exp)) return null;
    const r = mapEl.getBoundingClientRect();
    const w = screenToWorld(viewer.view, ev.clientX - r.left, ev.clientY - r.top);
    const at = z.shape ? gamePoint(z, w.x, w.y, extOf(z.id)) : null; // an area shown as a marker: the area as a whole
    return { zone: z.id, x: at ? at[0] : null, z: at ? at[1] : null };
  }
  function select(id, { fly = true } = {}) {
    if (pin && pin.zone !== id) pin = null; // another area: the pin goes
    if (state.route && state.route.from !== id) clearRoute({ quiet: true });
    setPicking(false);
    // going from one area to another: remember where from, to mark where you arrive
    if (id != null && state.selected != null && id !== state.selected) state.cameFrom = state.selected;
    else if (id == null) state.cameFrom = null;
    if (state.selected != null) for (const el of els.get(state.selected) || []) el.classList.remove("sel");
    state.selected = id;
    markNeighbours();
    const z = id != null ? byId.get(id) : null;
    if (!z) {
      $("info").hidden = true;
      markListSel();
      if (lib.ok) lib.clearArea();
      updateLinks();
      updateLabels();
      writeHash();
      return;
    }
    for (const el of els.get(id) || []) el.classList.add("sel");
    updateLinks();
    updateLabels();
    if (!state.exps.has(z.exp)) {
      state.exps.add(z.exp);
      applyFilters();
    }
    renderInfo(z);
    if (fly) flyToZone(z);
    writeHash();
    showListSel(); // (2.56.0) the Areas list jumps to it
  }

  function flyToZone(z) {
    if (z.shape) flyToBox(bbox(z.shape), 0.6, 0.6);
    else if (z.at) flyToBox({ x: z.at[0], y: z.at[1], w: 0, h: 0 }, 0.6, Math.max(viewer.view.s, 0.45));
  }
  // fly so a box of the world fills the map between the open panel (left) and the info card (right)
  function flyToBox(box, pad = 0.75, maxS = 0.6) {
    const scr = viewer.screen;
    const left = panelEdge();
    let right = scr.w > 720 && !$("info").hidden ? $("info").getBoundingClientRect().left : scr.w;
    let bottom = scr.h;
    if (!$("tripCard").hidden) { // a suggested route's card: beside it (on phones it is below)
      const card = $("tripCard").getBoundingClientRect();
      if (scr.w > 720) right = Math.min(right, card.left);
      else bottom = Math.max(200, card.top);
    }
    const free = { w: Math.max(200, right - left), h: bottom };
    const v = viewForBox(box, free, pad, maxS);
    viewer.flyTo({ ...v, x: v.x + left });
  }

  const link = (z) =>
    `<button class="link-btn goto" data-goto="${z.id}" data-exp="${z.exp}"${state.group !== "exp" ? ` data-gc="${colorOf(z)}"` : ""}><span class="sw"></span>${esc(nameOf(z))}</button>`;
  const mapUrl = (zone, idx) => `game/maps/${zone}-${idx}.webp`;
  // (2.65.0) a floor's name: the number its picture shows ("3", "16a"; maps.json "label"), with "/ count" when that is
  // simply its place in the list
  const floorLabel = (floors, i) => floors[i]?.label ?? String(i + 1);
  const floorCount = (floors, i) => (floorLabel(floors, i) === String(i + 1) ? `${i + 1}/${floors.length}` : floorLabel(floors, i));

  // The area's own in-game map(s): a picture with a button per floor; click it for the large view.
  function mapSection(z) {
    if (!gameMaps) return `<h3>${esc(tr("areaMap"))}</h3><p class="note">${esc(tr("noGame"))}</p>`;
    const floors = gameMaps[z.id] || [];
    if (!floors.length) return `<h3>${esc(tr("areaMap"))}</h3><p class="note">${esc(tr("noMap"))}</p>`;
    const tabs = floors.length > 1
      ? `<div class="floors" role="tablist">${floors.map((f, i) => `<button role="tab" class="floor" data-floor="${i}" aria-selected="${i === 0}">${esc(tr("floor", { n: floorLabel(floors, i) }))}</button>`).join("")}</div>`
      : "";
    return `<h3>${esc(tr("areaMap"))}${floors.length > 1 ? ` <span class="count">${esc(tr("floor", { n: floorCount(floors, 0) }))}</span>` : ""}</h3>${tabs}
      ${arrivalNote(z)}
      <div id="ptFilters" class="pt-filters" hidden></div>
      <button class="mini-map" id="miniMap" title="${esc(tr("enlarge"))}"><img id="miniMapImg" src="${mapUrl(z.id, floors[0].map)}" alt="${esc(nameOf(z))}" width="${floors[0].w}" height="${floors[0].h}"><svg id="miniPts" class="pts" viewBox="0 0 512 512" preserveAspectRatio="none" aria-hidden="true"></svg></button>
      <div id="ptLists"></div>`;
  }

  function renderInfo(z) {
    const e = EXP_BY_KEY[z.exp];
    const parent = z.parent != null ? byId.get(z.parent) : null;
    const besideOf = z.besideOf != null ? byId.get(z.besideOf) : null;
    const near = (neighbours.get(z.id) || []).slice().sort(byName);
    const nearIds = new Set(near.map((o) => o.id));
    // areas entered from here some other way (battlefields, instances): the ones a zone line doesn't already list
    const kids = (children.get(z.id) || []).filter((o) => !nearIds.has(o.id)).sort(byName);
    let where;
    if (z.shape) where = tr("drawn");
    else if (z.near && (parent || besideOf)) where = tr("beside", { p: esc(nameOf(parent || besideOf)) });
    else if (z.at) where = tr("marked");
    else where = tr("notOnMap");
    $("infoBody").innerHTML = `
      <div class="info-title"><h2>${areaDual(z)}</h2><button type="button" id="routeMe" class="pt-f camp-route route-me" hidden>${esc(tr("campRoute"))}</button></div>
      <p class="badge" data-exp="${e.key}">${logo(e.key, "badge-logo")}<span>${expDual(e.key)} &middot; ${e.year}</span></p>
      <dl>
        <dt>${esc(tr("type"))}</dt><dd>${esc(kindName(z.kind, WORDS))}</dd>
        ${z.region ? `<dt>${esc(tr("region"))}</dt><dd>${regionDual(z.region)}</dd>` : ""}
        <dt>${esc(tr("land"))}</dt><dd>${landDual(landOf(z))}</dd>
        ${z.released ? `<dt>${esc(tr("added"))}</dt><dd>${esc(z.released)}</dd>` : ""}
        <dt>${esc(tr("onMap"))}</dt><dd>${where}</dd>
      </dl>
      <p class="actions" hidden><button type="button" class="btn" id="nmsHere" title="${esc(tr("nmsHereHint"))}"></button></p>
      ${routeSection()}
      ${mapSection(z)}
      ${lib.ok ? lib.areaSection(z) : ""}
      ${items ? items.areaSection(z) : ""}
      ${z.note ? `<p class="note">${esc(z.note)}</p>` : ""}
      ${parent ? `<h3>${esc(tr("foundIn"))}</h3><p>${link(parent)}</p>` : ""}
      ${!parent && besideOf ? `<h3>${esc(tr("shownBeside"))}</h3><p>${link(besideOf)}</p>` : ""}
      ${near.length ? `<h3>${esc(tr("connects", { n: near.length }))}</h3><div class="kids">${near.map((o) => connRow(z, o)).join("")}</div>` : ""}
      ${kids.length ? `<h3>${esc(tr("reached", { n: kids.length }))}</h3><div class="kids">${kids.map(link).join("")}</div>` : ""}
      <p class="actions"><button class="btn" id="zoomTo">${esc(tr("zoomTo"))}</button></p>`;
    paint($("infoBody"));
    $("info").hidden = false;
    $("zoomTo").addEventListener("click", () => flyToZone(z));
    $("nmsHere").addEventListener("click", () => openNms(z.id));
    paintNmsHere();
    const floors = gameMaps?.[z.id] || [];
    const card = { z, floors, shown: 0, data: null };
    infoCard = card;
    card.setFloor = (i) => {
      if (i === card.shown || !floors[i]) return;
      card.shown = i;
      $("miniMapImg").src = mapUrl(z.id, floors[i].map);
      for (const o of $("infoBody").querySelectorAll("[data-floor]")) o.setAttribute("aria-selected", String(Number(o.dataset.floor) === i));
      const c = $("infoBody").querySelector("h3 .count");
      if (c) c.textContent = tr("floor", { n: floorCount(floors, i) });
      drawMiniPoints();
      if (!card.data) live?.drawArea($("miniPts"), z.id, floors[i].map);
      drawPins();
    };
    $("miniMap")?.addEventListener("click", (ev) => {
      if (ev.target.closest(".pt")) return; // a mark shows its details instead
      openLightbox(z, card.shown);
    });
    for (const b of $("infoBody").querySelectorAll("[data-floor]")) b.addEventListener("click", () => card.setFloor(Number(b.dataset.floor)));
    paintWhere();
    wireRoute(z);
    live?.infoOpened?.(); // (1.27.0) "Route there" from where you are now
    const arrive = arrivalExits(z)[0];
    if (arrive) {
      const idx = floors.findIndex((f) => f.map === arrive[1]);
      if (idx > 0) card.setFloor(idx); // open on the floor you arrive on
    }
    mobHot = { rows: [], sticky: [] };
    if (lib.ok) lib.renderArea(z);
    items?.renderArea(z);
    if (floors.length) live?.drawArea($("miniPts"), z.id, floors[card.shown].map);
    drawPins();
    if (floors.length && hasAreaData(z.id)) {
      loadAreaData(z.id).then((d) => {
        if (infoCard !== card) return;
        card.data = d;
        renderPointsUi();
        applyPendingFocus();
      });
    }
  }

  // ---- where you arrive: the exit back to the area you came from ----
  const arrivalExits = (z) => (state.cameFrom != null ? exitsTowards(exitsData, z.id, state.cameFrom) : []);
  function arrivalNote(z) {
    const from = state.cameFrom != null ? byId.get(state.cameFrom) : null;
    if (!from || !neighbours.get(z.id)?.includes(from)) return "";
    const grids = [...new Set(arrivalExits(z).map((e) => e[4]).filter(Boolean))].join(", ");
    return `<p class="arrival"><span class="arrive-ico" aria-hidden="true"></span><span>${esc(tr(grids ? "arrivedAt" : "arrived", { a: nameOf(from), g: grids }))}</span> <button type="button" class="link-btn" data-goto="${from.id}">${esc(tr("goBack"))}</button></p>`;
  }
  const isCameFrom = (to) => state.cameFrom != null && to === state.cameFrom;

  // ---- connections in the info card: each with how (boat, door...) and where its exits are on the map ----
  function connRow(z, o) {
    const kind = wayKind.get(`${z.id}-${o.id}`);
    const grids = [...new Set(exitsTowards(exitsData, z.id, o.id).map((e) => e[4]).filter(Boolean))];
    const meta = [wayName(kind), grids.join(", ")].filter(Boolean).join(" · ");
    return `<div class="conn" data-exit-to="${o.id}">${link(o)}${meta ? `<span class="meta">${esc(meta)}</span>` : ""}</div>`;
  }

  // ---- the way to another area: from the info card's area to one typed, picked on the map or in the address ----
  function routeSection() {
    return `<h3>${esc(tr("routeH"))}</h3>
      <div class="route-form">
        <input id="routeTo" type="search" autocomplete="off" spellcheck="false" placeholder="${esc(tr("routeTo"))}" aria-label="${esc(tr("routeTo"))}">
        <button type="button" id="routePick" class="pt-f route-pick" aria-pressed="${state.picking}">${esc(tr("routePick"))}</button>
      </div>
      <ul id="routeSug" class="results route-sug" role="listbox" hidden></ul>
      <p id="routeHint" class="note"${state.picking ? "" : " hidden"}>${esc(tr("routePicking"))}</p>
      <div id="routeOut" class="route-out"></div>`;
  }
  function wireRoute(z) {
    const input = $("routeTo"), sug = $("routeSug");
    let found = [], active = 0;
    const show = () => {
      const q = input.value.trim();
      found = q ? filterZones(zones, { query: q }).filter((o) => o.id !== z.id).slice(0, 8) : [];
      active = Math.min(active, Math.max(0, found.length - 1));
      sug.innerHTML = found.map((o, i) => `<li role="option" aria-selected="${i === active}" data-route-to="${o.id}" data-exp="${o.exp}"><span class="sw"></span><span class="nm">${esc(nameOf(o))}</span><span class="meta">${esc(otherName(o, names, L()))}</span></li>`).join("");
      sug.hidden = !found.length;
    };
    input.addEventListener("input", () => {
      active = 0;
      show();
    });
    input.addEventListener("keydown", (ev) => {
      if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
        ev.preventDefault();
        if (!found.length) return;
        active = (active + (ev.key === "ArrowDown" ? 1 : -1) + found.length) % found.length;
        show();
      } else if (ev.key === "Enter" && found[active]) {
        setRoute(z.id, found[active].id);
      } else if (ev.key === "Escape") {
        input.value = "";
        sug.hidden = true;
      }
    });
    sug.addEventListener("click", (ev) => {
      const li = ev.target.closest("[data-route-to]");
      if (li) setRoute(z.id, Number(li.dataset.routeTo));
    });
    $("routePick").addEventListener("click", () => setPicking(!state.picking));
    if (state.route?.from === z.id) renderRouteOut();
  }
  function setPicking(on) {
    state.picking = on;
    mapEl.classList.toggle("picking", on);
    $("routePick")?.setAttribute("aria-pressed", String(on));
    if ($("routeHint")) $("routeHint").hidden = !on;
  }
  function setRoute(from, to, { fly = true } = {}) {
    setPicking(false);
    trip?.clear(); // one route on the map at a time
    state.route = { from, to, steps: findRoute(graph, from, to) };
    drawRoute();
    drawMiniPoints(); // the exit the route leaves by stands out on the area map
    if (infoCard?.z.id === from) {
      $("routeTo").value = "";
      $("routeSug").hidden = true;
      renderRouteOut();
    }
    if (fly) flyToRoute();
    writeHash();
  }
  function clearRoute({ quiet = false } = {}) {
    state.route = null;
    drawRoute();
    if (!quiet) {
      if ($("routeOut")) $("routeOut").innerHTML = "";
      writeHash();
    }
  }
  function flyToRoute() {
    const pts = (state.route?.steps || []).map((s) => byId.get(s.id)?.at).filter(Boolean);
    if (pts.length > 1) flyToBox(bbox([pts]), 0.8, 0.5);
    else if (pts.length) flyToZone(byId.get(state.route.to));
  }
  // where a route crosses from one area into the next: through the actual way it takes (the zone line nearest the
  // straight way on), else where the two areas meet on the map
  function routeVia(from, to) {
    const za = byId.get(from), zb = byId.get(to);
    const l = linkOf.get(`${from}-${to}`);
    if (za?.at && zb?.at && l?.gate) {
      const p = bestPair(l.gate.pairs, za.at, zb.at);
      if (p?.road) return l.a === za ? p.road : [...p.road].reverse();
      if (p) {
        const [inFrom, inTo] = l.a === za ? [p.a.at, p.b.at] : [p.b.at, p.a.at];
        return Math.hypot(inFrom[0] - inTo[0], inFrom[1] - inTo[1]) < 12 ? [pairMid(p)] : [inFrom, inTo];
      }
    }
    const at = borderAt.get(`${from}-${to}`);
    return at ? [at] : null;
  }
  function drawRoute() {
    const steps = state.route?.steps || [];
    mapEl.classList.toggle("has-route", steps.length > 1);
    look.way("area", steps.length > 1 ? steps.map((s) => s.id) : null);
    for (const el of document.querySelectorAll(".on-route")) el.classList.remove("on-route");
    let stops = "";
    // one smooth chain through the areas, crossing each border where the two areas meet
    const chain = routeChain(steps.map((s, i) => ({
      at: byId.get(s.id)?.at,
      via: i ? routeVia(steps[i - 1].id, s.id) : null,
      bend: s.kind === "boat" || s.kind === "airship" ? 0.2 : 0.1,
    })));
    const lines = routeLines(chain.map(({ step, d }) => [`k-${steps[step].kind}`, d]));
    steps.forEach((s, i) => {
      const z = byId.get(s.id);
      for (const el of els.get(s.id) || []) el.classList.add("on-route");
      if (!z?.at) return;
      const cls = `${i === 0 ? "start" : i === steps.length - 1 ? "end" : ""}${z.shape ? "" : " at-dot"}`;
      stops += `<span class="route-stop ${cls}" data-rstep="${i}" data-left="${z.at[0]}" data-top="${z.at[1]}">${i === 0 ? "" : i}</span>`;
    });
    routeG.innerHTML = lines;
    routeStops.innerHTML = stops;
    for (const el of routeStops.children) {
      el.style.left = `${el.dataset.left}px`;
      el.style.top = `${el.dataset.top}px`;
    }
  }
  // the steps in words, with where to leave each area (exit grid squares from the client's maps)
  function renderRouteOut() {
    const out = $("routeOut");
    const r = state.route;
    if (!out || !r) return;
    const name = (id) => (byId.get(id) ? nameOf(byId.get(id)) : String(id));
    if (!r.steps) {
      out.innerHTML = `<p class="note">${esc(tr("routeNone", { a: name(r.from), b: name(r.to) }))}</p><p class="route-actions"><button type="button" class="link-btn" id="routeClear">${esc(tr("routeClear"))}</button></p>`;
    } else {
      const grids = (a, b) => [...new Set(exitsTowards(exitsData, a, b).map((e) => e[4]).filter(Boolean))].join(", ");
      const rows = r.steps.map((s, i) => {
        if (i === 0) return `<li data-rstep="0"><span class="r-n start"></span><span class="r-txt"><b>${esc(name(s.id))}</b><span class="r-how">${esc(tr("routeStart"))}</span></span></li>`;
        const p = r.steps[i - 1].id;
        const g = grids(p, s.id);
        let how;
        if (s.kind === "walk") how = tr("rWalk", { p: name(p) }) + (g ? tr("rExit", { p: name(p), g }) : "");
        else if (s.kind === "boat" || s.kind === "airship") {
          how = tr(s.kind === "boat" ? "rBoat" : "rAirship", { p: name(p) }) + (g ? tr("rBoard", { g }) : "");
          // the voyage that leaves from this port (its catalogue parent), not the pirates' copy
          const vias = (s.via || []).filter((v) => byId.get(v)?.parent === p);
          const via = vias.find((v) => !/Pirates/.test(byId.get(v)?.en || "")) ?? vias[0];
          if (via != null) how += tr("rVia", { v: name(via) });
        } else if (s.kind === "entry") how = tr("rEntry", { p: name(p) });
        else {
          const note = (s.note?.[L()] || s.note?.en || wayName(s.kind)).replace(/ \(scripts\/[^)]*\)/, "").replace(/; scripts\/[^)]*/, "");
          how = tr("rWay", { w: note, p: name(p) }) + (g ? tr("rWayAt", { g }) : "");
        }
        return `<li data-rstep="${i}" data-route-zone="${s.id}"><span class="r-n${i === r.steps.length - 1 ? " end" : ""}">${i}</span><span class="r-txt"><b>${esc(name(s.id))}</b><span class="r-how">${esc(how)}</span></span></li>`;
      }).join("");
      out.innerHTML = `<p class="route-sum"><span>${esc(tr("routeCount", { n: r.steps.length }))}</span><span class="route-actions"><button type="button" class="link-btn" id="routeShow">${esc(tr("routeShow"))}</button> · <button type="button" class="link-btn" id="routeClear">${esc(tr("routeClear"))}</button></span></p><ol class="route-steps">${rows}</ol>`;
      $("routeShow").addEventListener("click", flyToRoute);
    }
    $("routeClear").addEventListener("click", () => clearRoute());
  }
  // pointing at a step lights its area on the world map; clicking it flies there
  document.addEventListener("pointerover", (ev) => {
    const li = ev.target.closest?.(".route-steps li[data-rstep]");
    if (li && state.route?.steps) setHover(byId.get(state.route.steps[Number(li.dataset.rstep)].id));
  });
  document.addEventListener("click", (ev) => {
    const li = ev.target.closest?.(".route-steps li[data-rstep]");
    if (li && state.route?.steps) flyToZone(byId.get(state.route.steps[Number(li.dataset.rstep)].id));
  });
  // pointing at a connection lights its exits on the area map (and shows their floor)
  document.addEventListener("pointerover", (ev) => {
    for (const g of document.querySelectorAll(".pts .pt.exit-hot")) g.classList.remove("exit-hot");
    const row = ev.target.closest?.("#infoBody .conn[data-exit-to]");
    if (!row || !infoCard?.data) return;
    const to = Number(row.dataset.exitTo);
    const first = infoCard.data.exits.find((e) => e[0] === to);
    if (first) card0SetFloor(first[1]);
    for (const g of document.querySelectorAll(`#miniPts .pt[data-to="${to}"]`)) g.classList.add("exit-hot");
  });

  // ---- NMs and quest / mission NPCs on the area maps: marks, lists, details on hover ----
  let infoCard = null; // the info card's area: { z, floors, shown, data, setFloor }
  const ptsCache = new Map();
  function loadPoints(id) {
    if (!ptsCache.has(id)) ptsCache.set(id, getJson(`game/points/${id}.json`));
    return ptsCache.get(id);
  }
  // everything marked on an area's maps: NMs and NPCs, exits, monster spawns and teleports
  const peopleCache = new Map();
  function loadPeople(id) {
    if (!peopleCache.has(id)) peopleCache.set(id, getJson(`game/people/${id}.json`));
    return peopleCache.get(id);
  }
  // the expansions whose people are there: those switched on, and always the area's own (null: everyone)
  const peopleExps = (id) => (ALL_PEOPLE ? null : new Set([...state.exps, byId.get(id)?.exp]));
  const hasAreaData = (id) => !!(pointsIndex?.[id] || peopleIndex?.[id] || exitsData?.[id]?.length || waysData?.[id] || (lib.ok && lib.has(id)));
  function loadAreaData(id) {
    return Promise.all([
      pointsIndex?.[id] ? loadPoints(id) : null,
      lib.ok ? lib.zoneFile(id) : null,
      peopleIndex?.[id] ? loadPeople(id) : null,
    ]).then(([d, m, p]) => ({
      people: tieNpcs(p?.p, d?.npc, plainName), goods: p?.items || {},
      nm: [], npc: [], items: {}, quests: {}, missions: {}, ...(d || {}),
      exits: exitsData?.[id] || [], ways: wayEnds(waysData?.[id]), mobs: m?.m || [], tp: m?.tp || [], zone: id,
    }));
  }
  const ptKey = (kind) => (["nm", "vw", "exit", "way", "mob", "tp"].includes(kind) ? kind : PEOPLE_KINDS.includes(kind) ? "ppl" : "npc");
  // the marks of a row: a quest NPC who keeps a shop has the shop's mark (data-npc)
  const marksOf = (pk, i) => `.pt[data-pk="${pk}"][data-pi="${i}"]${pk === "npc" ? `, .pt[data-npc="${i}"]` : ""}`;
  // the marks of the people, 2 units across: a bag, a hammer, a star; townspeople a plain dot
  const PEOPLE_SHAPES = {
    shop: '<circle r="1"/><path class="glyph" d="M-.5 -.18H.5L.42 .58H-.42ZM-.24 -.18C-.24 -.66 .24 -.66 .24 -.18"/>',
    guild: '<circle r="1"/><path class="glyph" d="M-.5 -.5H.36V-.12H-.5ZM-.16 -.12H.1V.62H-.16Z"/>',
    serv: '<circle r="1"/><path class="glyph" d="M0 -.66L.19 -.22 .64 -.18 .3 .13 .4 .58 0 .34-.4 .58-.3 .13-.64 -.18-.19 -.22Z"/>',
    folk: '<circle r="0.7"/>',
  };
  const peopleIcon = (k) => `<svg class="pt-pic pt-${k}" viewBox="-1.25 -1.25 2.5 2.5" aria-hidden="true">${PEOPLE_SHAPES[k]}</svg>`;
  // whether the area's teleport mark d.tp[i] is unlocked for you (null: not a kind that unlocks, or not known)
  function tpUnlocked(d, i) {
    const kind = d.tp[i][0];
    return unlockState(state.unlocks, d.zone, kind, ordinals(d.tp, (t) => t[0])[i]);
  }
  // marks for one floor; their size is set in screen pixels through --u (picture units per screen pixel)
  function drawPoints(svg, d, map, on = null) { // on: which kinds to mark, when not the card's switches (the big map's list)
    if (!svg) return;
    const places = placesOn(d, map, on || state.pts, peopleExps(d.zone));
    const rows = lib.ok ? lib.rowsOf(d.zone) : [];
    svg.innerHTML = places.map((p) => {
      let cls = p.kind.split(" ").map((k) => `pt-${k}`).join(" ");
      if (p.kind === "mob") {
        const r = rows[p.i];
        const con = r ? lib.conFor(r.lo, r.hi) : null;
        cls += con ? ` con-${con}` : "";
        if (r && r.flags & 1) cls += " aggro";
        if (r && r.flags & 4) cls += " is-nm";
      }
      if (p.kind === "tp") cls += ` tp-${p.tk} ${unlockClass(tpUnlocked(d, p.i))}`;
      const shape = p.kind === "nm" ? '<path d="M0 -1.15L1.15 0 0 1.15-1.15 0Z"/>'
        : p.kind === "exit" ? '<rect x="-0.95" y="-0.95" width="1.9" height="1.9" rx="0.45"/>'
          : p.kind === "way" ? '<rect x="-0.95" y="-0.95" width="1.9" height="1.9" rx="0.45"/><path class="glyph" d="M0 -.72L.5 -.14H-.5ZM0 .72L.5 .14H-.5Z"/>'
          : p.kind === "mob" ? '<circle r="0.55"/>'
            : p.kind === "tp" ? '<path d="M0 -1.25L1.05 0 0 1.25-1.05 0Z"/>'
              : p.kind === "vw" ? '<path d="M0 -1.2L.8 -.25 0 1.2-.8 -.25Z"/>'
                : PEOPLE_SHAPES[p.kind] ? PEOPLE_SHAPES[p.kind] + (p.badge ? `<circle class="badge badge-${p.badge}" cx="0.85" cy="-0.85" r="0.5"/>` : "") : '<circle r="1"/>';
      const onRoute = p.kind === "exit" && isRouteExit(p.to) ? " route-exit" : "";
      const arrive = p.kind === "exit" && isCameFrom(p.to);
      if (p.aside) cls += p.aside < 0 ? " aside aside-l" : " aside";
      return `<g class="pt ${cls}${onRoute}${arrive ? " came-from" : ""}" data-pk="${ptKey(p.kind)}" data-pi="${p.i}"${p.to != null ? ` data-to="${p.to}"` : ""}${p.n ? ` data-n="${p.n}"` : ""}${p.npc != null ? ` data-npc="${p.npc}"` : ""} transform="translate(${p.x} ${p.y})"><circle class="pt-hit" r="${p.kind === "mob" ? 1.3 : 1.9}"/>${arrive ? '<circle class="arrive-ring" r="1"/>' : ""}${shape}</g>`; // (2.49.1) pt-hit: an unseen, larger target
    }).join("");
    sizePoints(svg);
    paintMobHot();
    live?.drawArea(svg, d.zone, map);
  }

  // ---- one monster's spawns on the area maps: its marks stand out and its spawn areas are drawn ----
  let mobHot = { rows: [], sticky: [] }; // rows pointed at; rows kept marked (the monster shown on the world map)
  function hotMobs(rowIdx, on, sticky = false) {
    if (sticky) mobHot.sticky = on ? rowIdx : [];
    else mobHot.rows = on ? rowIdx : [];
    if (on && !sticky && infoCard?.data) {
      // show a floor it spawns on
      const f = infoCard.floors[infoCard.shown]?.map;
      const spots = rowIdx.flatMap((r) => infoCard.data.mobs[r]?.p || []);
      if (spots.length && !spots.some((q) => q[0] === f)) card0SetFloor(spots[0][0]);
    }
    paintMobHot();
  }
  function paintMobHot() {
    const show = [...new Set([...mobHot.rows, ...mobHot.sticky])];
    for (const [svg, d, floors, idx, zone] of [[$("miniPts"), infoCard?.data, infoCard?.floors, infoCard?.shown, infoCard?.z], [$("lbPts"), lb.data, gameMaps?.[lb.zone?.id], lb.idx, lb.zone]]) {
      if (!svg || !d || !floors?.[idx]) continue;
      const map = floors[idx].map;
      for (const g of svg.querySelectorAll('.pt[data-pk="mob"]')) {
        const r = Number(g.dataset.pi);
        g.classList.toggle("hot", mobHot.rows.includes(r));
        g.classList.toggle("mob-sel", mobHot.sticky.includes(r));
      }
      let g = svg.querySelector(".mob-spawn");
      if (!g) {
        g = document.createElementNS(SVGNS, "g");
        g.setAttribute("class", "mob-spawn");
        svg.prepend(g);
      }
      g.innerHTML = show.flatMap((r) => [
        ...(d.mobs[r]?.a || []).filter((a) => a[0] === map).map((a) => `<polygon points="${a[1].join(" ")}"/>`),
        ...(d.mobs[r]?.p || []).filter((q) => q[0] === map).map((q) => `<circle class="spot" cx="${q[1]}" cy="${q[2]}" r="1"/>`),
      ]).join("");
      // (monitor 2.52.0, user: "when clicked on monster, show its icon and spawn points on the map") the monster
      // clicked in the card's list stands on each of its spawn points, on top of the other marks
      let faces = svg.querySelector(".mob-faces");
      if (!faces) {
        faces = document.createElementNS(SVGNS, "g");
        faces.setAttribute("class", "mob-faces");
      }
      svg.append(faces);
      faces.innerHTML = mobHot.sticky.flatMap((r) => {
        const face = lib.ok && zone ? lib.mobFace(zone.id, r) : null;
        if (!face) return [];
        return (d.mobs[r]?.p || []).filter((q) => q[0] === map).map((q) => `<g class="mob-face${face.cut ? "" : " box"}" transform="translate(${q[1]} ${q[2]})"><image href="${esc(face.src)}" x="-0.5" y="-1.1" width="1" height="1" preserveAspectRatio="xMidYMid meet"/></g>`);
      }).join("");
    }
  }

  // ---- a key place clicked on the world map: once its area's card has loaded, point at it on the area map ----
  let pendingFocus = null;
  function focusPlace(p) {
    pendingFocus = p;
    if (infoCard?.data) applyPendingFocus();
  }
  function applyPendingFocus() {
    const p = pendingFocus;
    pendingFocus = null;
    const d = infoCard?.data;
    if (!p || !d || infoCard.z.id == null) return;
    if (p.kind === "mob") {
      // (2.51.0) a monster's badge clicked: the floor with most of its spawns, its spawns marked
      if (p.zone !== infoCard.z.id) return;
      const per = new Map();
      for (const r of p.rows) for (const q of [...(d.mobs[r]?.p || []), ...(d.mobs[r]?.a || [])]) per.set(q[0], (per.get(q[0]) || 0) + 1);
      if (!per.size) return;
      if (!state.pts.mob) {
        state.pts = { ...state.pts, mob: true };
        renderPointsUi();
      }
      card0SetFloor([...per].sort((a, b) => b[1] - a[1])[0][0]);
      hotMobs(p.rows, true, true);
      $("miniMap")?.scrollIntoView({ block: "nearest", behavior: "smooth" });
      return;
    }
    let pk, i, at;
    if (p.kind === "hnm" || p.kind === "pop" || p.kind === "aby" || p.kind === "void") {
      pk = "nm";
      i = d.nm.findIndex((n) => n.n === p.name);
      at = d.nm[i]?.at?.[0];
    } else {
      pk = "tp";
      i = d.tp.findIndex((t) => t[0] === p.kind && t[1] === p.name);
      at = d.tp[i] && d.tp[i][2] != null ? [d.tp[i][2]] : null;
    }
    if (i < 0 || !at) return;
    const shownAs = d.nm[i]?.vw && pk === "nm" ? "vw" : pk; // a Voidwalker NM: the area's Voidwalker spots
    if (pk === "tp" ? !tpShown(state.pts, p.kind) : !state.pts[shownAs]) {
      state.pts = { ...state.pts, [shownAs]: true, ...(pk === "tp" ? { [`tp_${p.kind}`]: true } : {}) };
      renderPointsUi();
    }
    card0SetFloor(at[0]);
    $("miniMap")?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    setTimeout(() => {
      const g = $("miniPts")?.querySelector(shownAs === "vw" ? '.pt[data-pk="vw"]' : `.pt[data-pk="${pk}"][data-pi="${i}"]`);
      if (!g) return;
      if (hotPt) markHot(hotPt.pk, hotPt.i, false);
      hotPt = { pk, i };
      markHot(pk, i, true);
      const r = g.getBoundingClientRect();
      showPtTip(d, pk, i, $("info").getBoundingClientRect().left, r.top + r.height / 2, true);
    }, 350);
  }
  // an exit of the info card's area that the route leaves through
  function isRouteExit(to) {
    const st = state.route?.steps;
    return !!st && st.length > 1 && infoCard?.z.id === st[0].id && st[1].id === to;
  }
  function sizePoints(svg) {
    const w = svg?.getBoundingClientRect().width;
    if (w) svg.style.setProperty("--u", String(512 / w));
  }
  function drawMiniPoints() {
    if (!infoCard?.data) return;
    const f = infoCard.floors[infoCard.shown];
    drawPoints($("miniPts"), infoCard.data, f.map);
  }

  const PEOPLE_LABEL = { shop: "ptShop", guild: "ptGuild", serv: "ptServ", folk: "ptFolk" };
  function renderPointsUi() {
    const d = infoCard.data;
    const counts = {
      exit: d.exits.length, way: d.ways.length, tp: d.tp.filter((t) => t[2] != null).length, nm: d.nm.length, vw: voidSpots(d).length,
      mob: d.mobs.filter((m) => m.p?.length).length, q: d.npc.filter((n) => n.q).length, m: d.npc.filter((n) => n.m).length,
    };
    const exps = peopleExps(infoCard.z.id);
    const people = Object.fromEntries(PEOPLE_KINDS.map((k) => [k, mapLists(d, infoCard.floors[0].map, exps)[k].map((r) => r.i).sort((a, b) => a - b)]));
    for (const k of PEOPLE_KINDS) counts[k] = people[k].length;
    const label = { exit: "ptExit", way: "ptWay", tp: "ptTp", nm: "ptNm", vw: "ptVw", mob: "ptMob", q: "ptQuest", m: "ptMission", ...PEOPLE_LABEL };
    const box = $("ptFilters");
    // teleports: one chip per kind (home points, survival guides...), each in its own colour
    const placedTp = d.tp.filter((t) => t[2] != null).map((t) => t[0]);
    const tpKinds = [...TP_KINDS, ...placedTp].filter((k, j, a) => placedTp.includes(k) && a.indexOf(k) === j);
    const chip = (pf, ico, text, n, on) => `<button type="button" class="pt-f" data-pf="${pf}" aria-pressed="${on}">${PEOPLE_SHAPES[pf] ? peopleIcon(pf) : `<span class="pt-ico ${ico}"></span>`}${esc(text)} <span class="count">${n}</span></button>`;
    box.innerHTML = `<span class="pt-show">${esc(tr("ptShow"))}</span>` + POINT_KINDS.filter((k) => counts[k]).map((k) => (k === "tp"
      ? tpKinds.map((tk) => chip(`tp_${tk}`, `pt-tp tp-${tk}`, tr(`kp_${tk}`) || tr(label.tp), placedTp.filter((x) => x === tk).length, tpShown(state.pts, tk))).join("")
      : chip(k, `pt-${k}`, tr(label[k]), counts[k], state.pts[k]))).join("");
    box.hidden = false;
    const row = (kind, p, i) => {
      const at = p.at ? (Array.isArray(p.at[0]) ? p.at[0] : p.at) : null;
      const floorNote = at && infoCard.floors.length > 1 ? ` · ${tr("floor", { n: floorLabel(infoCard.floors, infoCard.floors.findIndex((f) => f.map === at[0])) })}` : "";
      const meta = kind === "nm"
        ? `${p.lv ? `Lv${p.lv[0]}${p.lv[1] !== p.lv[0] ? `-${p.lv[1]}` : ""} · ` : ""}${at ? at[3] || "" : tr("noSpot")}${p.at?.length > 1 ? ` ×${p.at.length}` : ""}`
        : `${at ? at[3] || "" : tr("noSpot")}`;
      return `<li data-pk="${ptKey(kind)}" data-pi="${i}" tabindex="0"${at ? "" : ' class="no-spot"'}>${PEOPLE_SHAPES[kind] ? peopleIcon(kind) : `<span class="pt-ico pt-${kind === "nm" ? (p.vw ? "vw" : "nm") : kind}"></span>`}<span class="nm">${esc(PEOPLE_SHAPES[kind] ? personName(p) : p.n)}</span><span class="meta">${esc(meta + floorNote)}</span></li>`;
    };
    const list = (kind, title, items) => (items.length
      ? `<details class="pt-list"><summary>${esc(tr(title, { n: items.length }))}</summary><ul>${items.map(([p, i]) => row(kind, p, i)).join("")}</ul></details>` : "");
    $("ptLists").innerHTML = `<p class="note pt-hint">${esc(tr("ptsHint"))}</p>`
      + list("nm", "nmList", d.nm.map((p, i) => [p, i]))
      + list("q", "questNpcs", d.npc.map((p, i) => [p, i]).filter(([p]) => p.q))
      + list("m", "missionNpcs", d.npc.map((p, i) => [p, i]).filter(([p]) => p.m))
      + PEOPLE_KINDS.filter((k) => people[k].length).map((k) => `<details class="pt-list"><summary>${esc(tr("peopleList", { k: tr(PEOPLE_LABEL[k]), n: people[k].length }))}</summary><ul>${people[k].map((i) => row(k, d.people[i], i)).join("")}</ul></details>`).join("");
    for (const b of box.querySelectorAll("[data-pf]")) {
      b.addEventListener("click", () => {
        const pf = b.dataset.pf;
        if (pf.startsWith("tp_")) {
          const tk = pf.slice(3);
          if (!state.pts.tp) { // every teleport was off (the one Teleports switch before 2.55.0): turn on only this kind
            state.pts = { ...state.pts, tp: true };
            for (const k of tpKinds) state.pts[`tp_${k}`] = k === tk;
          } else state.pts = { ...state.pts, [pf]: !tpShown(state.pts, tk) };
          for (const c of box.querySelectorAll('[data-pf^="tp_"]')) c.setAttribute("aria-pressed", String(tpShown(state.pts, c.dataset.pf.slice(3))));
        } else {
          state.pts = { ...state.pts, [pf]: !state.pts[pf] };
          b.setAttribute("aria-pressed", String(state.pts[pf]));
        }
        drawMiniPoints();
        if (lb.zone && lb.data) drawLbPoints();
        saveSettings();
      });
    }
    drawMiniPoints();
  }

  // what a shop, guild or service does, and the first of its goods
  const TIP_GOODS = 14;
  function personLines(d, p) {
    const role = roleText(p, L());
    const list = goods(p, d.goods, L());
    return (role ? `<span class="tip-exp pt-k">${peopleIcon(p.k)}${esc(role)}</span>` : "")
      + (p.x ? `<span class="tip-kind">${esc(tr("addedWith", { x: expName(p.x, L()) }))}</span>` : "")
      + personNotes(p, L(), (r) => regionName(r, names, L())).map((l) => `<span class="tip-line">${esc(l)}</span>`).join("")
      + (list.length ? `<span class="tip-h">${esc(tr("goodsOf", { n: list.length }))}</span>${goodsHtml(list.slice(0, TIP_GOODS))}`
        + (list.length > TIP_GOODS ? `<span class="tip-kind">+${list.length - TIP_GOODS} more. ${esc(tr("goodsClick"))}</span>` : "") : "");
  }
  const goodsHtml = (list) => `<span class="goods">${list.map((g) => `<span class="good"><span>${esc(g.name)}${g.when ? ` <i>${esc(g.when)}</i>` : ""}</span><b>${esc(g.price)}</b></span>`).join("")}</span>`;

  // a way to another map of the same area: "To Map 2", "Lift to Map 3"
  function wayText(d, w) {
    const floors = gameMaps[d.zone];
    return tr(`wayTo_${w.kind}`, { m: tr("floor", { n: floorLabel(floors, floors.findIndex((f) => f.map === w.to[0])) }) });
  }
  // the details of one NM or NPC, in the page language
  function pointDetail(d, pk, i, el) {
    const lang = L();
    if (pk === "mob") return lib.ok ? lib.mobDetail(d.zone, i, el?.dataset.n ? Number(el.dataset.n) : null) : "";
    if (pk === "tp") {
      const tpr = d.tp[i];
      const is = tpUnlocked(d, i);
      return `<b>${esc(tpr[1])}</b><span class="tip-kind">${esc(tr(`k_${tpr[0]}`))}${tpr[5] ? ` · ${esc(tpr[5])}` : ""}</span>`
        + (is == null ? "" : `<span class="tip-line">${esc(tr(is ? "tpHave" : "tpMissing"))}</span>`);
    }
    if (pk === "exit") {
      const e = d.exits[i];
      const to = byId.get(e[0]);
      const key = e[5] === "boat" ? "boatTo" : e[5] === "airship" ? "airshipTo" : "toArea";
      return `<b>${esc(tr(key, { a: to ? nameOf(to) : e[0] }))}</b>${to && otherName(to, names, lang) ? `<span class="tip-sub">${esc(otherName(to, names, lang))}</span>` : ""}`
        + (isCameFrom(e[0]) && to ? `<span class="tip-line arrive-line">${esc(tr("arrivedHere", { a: nameOf(to) }))}</span>` : "")
        + `<span class="tip-kind">${esc(e[4] || "")}</span><span class="tip-kind">${esc(tr("exitClick"))}</span>`;
    }
    if (pk === "way") {
      const w = d.ways[i];
      return `<b>${esc(wayText(d, w))}</b><span class="tip-kind">${esc(w.at[3] || "")}</span>`
        + `<span class="tip-line">${esc(w.to[3] ? tr("wayLands", { g: w.to[3] }) : tr("wayLandsAny"))}</span>` + `<span class="tip-kind">${esc(tr("wayClick"))}</span>`;
    }
    if (pk === "vw") {
      const spots = voidSpots(d);
      const nms = d.nm.filter((n) => n.vw).sort((a, b) => a.vw[0] - b.vw[0] || a.n.localeCompare(b.n));
      return `<b>${esc(tr("vwSpot", { i: i + 1, n: spots.length }))}</b><span class="tip-kind">${esc(spots[i]?.[3] || "")}</span>`
        + `<span class="tip-line">${esc(tr("vwSpotNote"))}</span>`
        + nms.map((n) => `<span class="tip-line"><span class="vw-t vw-${esc(n.vw[1])}">${esc(tr("vwTier", { n: n.vw[0] }))}</span> ${esc(n.n)}</span>`).join("");
    }
    if (pk === "nm") {
      const nm = d.nm[i];
      const lv = nm.lv ? `Lv${nm.lv[0]}${nm.lv[1] !== nm.lv[0] ? `-${nm.lv[1]}` : ""}` : "";
      const facts = [nm.sp ? nm.sp.replace(/_/g, " ") : "", nm.j ? nm.j.map((j) => j.toUpperCase()).join("/") : "", nm.hp ? `HP ${nm.hp}` : ""].filter(Boolean);
      const where = nm.vw ? [] : (nm.at || []).map((a) => a[3]).filter(Boolean);
      return (lib.ok ? lib.picHtml(nm.n) : "") + `<b>${esc(nm.n)}</b><span class="tip-exp pt-k"><span class="pt-ico pt-nm"></span>${esc([nmKindName(nm.k, WORDS), lv].filter(Boolean).join(" · "))}</span>`
        + (facts.length ? `<span class="tip-kind">${esc(facts.join(" · "))}</span>` : "")
        + spawnLines(nm, d.items, lang).map((l) => `<span class="tip-line">${esc(l)}</span>`).join("")
        + (nm.how ? `<span class="tip-line tip-how">${esc(nm.how)}</span>` : "")
        + (nm.d?.length ? `<span class="tip-h">${esc(tr("drops"))}</span>${capList(mergeDrops(nm.d).map(({ d: x, n }) => iconHtml(d.items?.[x[0] ?? x[2]?.[0]?.[0]]?.[2]) + esc(dropText(x, d.items, lang)) + (n > 1 ? ` ×${n}` : "")), 6, WORDS)
          .map((l) => `<span class="tip-line">${l.startsWith("<") ? l : esc(l)}</span>`).join("")}` : "")
        + (where.length ? `<span class="tip-kind">${esc([...new Set(where)].join(", "))}</span>` : "")
        + (SOURCE_NOTE ? `<span class="tip-kind">${esc(tr(SOURCE_NOTE))}</span>` : "")
        + (nm.vw ? `<span class="tip-kind">${esc(tr("vwTierKi", { n: nm.vw[0], ki: abyssiteName(nm.vw[1], lang) }))}</span><span class="tip-line">${esc(tr("vwSpotNote"))}</span>` : "");
    }
    const p = pk === "ppl" ? d.people[i] : d.people.find((x) => x.npc === i && x.k !== "folk");
    const n = pk === "ppl" ? d.npc[p.npc] || { n: personName(p), at: p.at.find((a) => el?.closest?.("#lbPts") && a[0] === lbMap()) || p.at[0] } : d.npc[i];
    const qs = (n.q || []).map((id) => d.quests[id]).filter(Boolean).map((q) => `${q.t} · ${logName(q.log, lang)}`);
    const ms = (n.m || []).map((id) => d.missions[id]).filter(Boolean).map((m) => (m.num ? `${m.num}: ${m.t}` : `${logName(m.log, lang)}: ${m.t}`));
    return `<b>${esc(n.n)}</b>${n.at?.[3] ? `<span class="tip-kind">${esc(n.at[3])}</span>` : ""}`
      + (p ? personLines(d, p) : "")
      + (qs.length ? `<span class="tip-h"><span class="pt-ico pt-q"></span>${esc(tr("quests", { n: qs.length }))}</span>${capList(qs, 8, WORDS).map((l) => `<span class="tip-line">${esc(l)}</span>`).join("")}` : "")
      + (ms.length ? `<span class="tip-h"><span class="pt-ico pt-m"></span>${esc(tr("missions", { n: ms.length }))}</span>${capList(ms, 8, WORDS).map((l) => `<span class="tip-line">${esc(l)}</span>`).join("")}` : "");
  }

  // the details box: beside a mark or a list row, kept on screen
  const ptTip = $("ptTip");
  function showPtTip(d, pk, i, x, y, leftOf = false, el = null) {
    ptTip.innerHTML = pointDetail(d, pk, i, el);
    placePtTip(x, y, leftOf);
  }
  // the details box with given content (the monster list of the card uses it too)
  function showTipHtml(html, x, y, leftOf = false) {
    ptTip.innerHTML = html;
    placePtTip(x, y, leftOf);
  }
  function placePtTip(x, y, leftOf) {
    ptTip.hidden = false;
    const r = ptTip.getBoundingClientRect();
    const left = leftOf || x + 16 + r.width > window.innerWidth ? x - r.width - 16 : x + 16;
    const top = Math.max(8, Math.min(window.innerHeight - r.height - 8, y - 20));
    ptTip.style.transform = `translate(${Math.max(8, left)}px, ${top}px)`;
  }
  const hidePtTip = () => (ptTip.hidden = true);
  const dataFor = (el) => (el.closest("#lightbox") ? lb.data : infoCard?.data);
  function markHot(pk, i, on) {
    for (const g of document.querySelectorAll(`.pts :is(${marksOf(pk, i)})`)) g.classList.toggle("hot", on);
    if (pk === "exit" || pk === "way" || pk === "nm") for (const b of $("lbExits").children) b.classList.toggle("hot", on && b.dataset.pk === pk && Number(b.dataset.pi) === i);
    // a Voidwalker NM can be at any of the area's Voidwalker spots: they all light up
    if (pk === "nm" && (infoCard?.data?.nm?.[i]?.vw || lb.data?.nm?.[i]?.vw)) {
      for (const g of document.querySelectorAll('.pts .pt[data-pk="vw"]')) g.classList.toggle("hot", on);
    }
  }
  let hotPt = null;
  function pointAt(el, x, y) {
    const d = dataFor(el);
    if (!d) return;
    const pk = el.dataset.pk, i = Number(el.dataset.pi);
    if (hotPt) markHot(hotPt.pk, hotPt.i, false);
    hotPt = { pk, i };
    if (el.closest("#lbLists")) {
      // a row of the big map's list: its mark lights up with the box beside it, else the box is beside the list
      markHot(pk, i, true);
      const g = $("lbPts").querySelector(marksOf(pk, i));
      const r = (g || el).getBoundingClientRect(), st = $("lbStage").getBoundingClientRect();
      const seen = g && r.left >= st.left && r.right <= st.right && r.top >= st.top && r.bottom <= st.bottom;
      const row = el.getBoundingClientRect();
      showPtTip(d, pk, i, seen ? r.right : row.right, seen ? r.top + r.height / 2 : row.top);
      return;
    }
    if (el.tagName === "LI") {
      // a row of the list: show its floor, light up its marks, put the box beside the first mark (else the row)
      const p = pk === "nm" ? d.nm[i] : pk === "ppl" ? d.people[i] : d.npc[i];
      const at = pk === "npc" ? p.at : p.at?.[0];
      if (at && infoCard) card0SetFloor(at[0]);
      markHot(pk, i, true);
      // beside the info card, level with the mark when it is on the map, else with the row
      const g = $("miniPts")?.querySelector(marksOf(pk, i));
      const r = (g || el).getBoundingClientRect();
      showPtTip(d, pk, i, $("info").getBoundingClientRect().left, r.top + r.height / 2, true);
      return;
    }
    markHot(pk, i, true);
    showPtTip(d, pk, i, x, y, false, el);
  }
  const card0SetFloor = (map) => {
    const idx = infoCard.floors.findIndex((f) => f.map === map);
    if (idx >= 0) infoCard.setFloor(idx);
  };
  function leavePoint() {
    if (hotPt) markHot(hotPt.pk, hotPt.i, false);
    hotPt = null;
    hidePtTip();
  }
  document.addEventListener("pointerover", (ev) => {
    const el = ev.target.closest?.(".pts .pt, .lbx, #ptLists li[data-pk], #lbLists li[data-pk]");
    if (el) pointAt(el, ev.clientX, ev.clientY);
    else if (hotPt && ev.pointerType !== "touch") leavePoint();
  });
  document.addEventListener("pointermove", (ev) => {
    const el = ev.target.closest?.(".pts .pt, .lbx");
    if (!hotPt || ptTip.hidden || !el) return;
    showPtTip(dataFor(ev.target), hotPt.pk, hotPt.i, ev.clientX, ev.clientY, false, el);
  });
  document.addEventListener("focusin", (ev) => {
    const el = ev.target.closest?.("#ptLists li[data-pk], #lbLists li[data-pk]");
    if (el) pointAt(el, 0, 0);
  });
  // a tap on a mark (touch) shows its details; a tap elsewhere closes them
  document.addEventListener("click", (ev) => {
    const el = ev.target.closest?.(".pts .pt, .lbx");
    if (el?.dataset.pk === "exit") {
      goExit(Number(el.dataset.to), !!el.closest("#lightbox"));
      return;
    }
    if (el?.dataset.pk === "way") {
      goWay(dataFor(el), Number(el.dataset.pi), !!el.closest("#lightbox"));
      return;
    }
    if (el) pointAt(el, ev.clientX, ev.clientY);
    else if (!ev.target.closest?.("#ptLists, #lbLists, #ptTip")) leavePoint();
  });
  // to the area's other map, at the spot you come out: the big map moves there, the card shows that map
  function goWay(d, i, inLightbox) {
    const w = d?.ways[i];
    if (!w) return;
    leavePoint();
    if (inLightbox) lbGoTo(w.to[0], w.to.length > 1 ? [w.to[1], w.to[2]] : null);
    else card0SetFloor(w.to[0]);
  }
  // through an exit into the next area, its big map too when you came from the big map
  function goExit(to, inLightbox) {
    leavePoint();
    closeLightbox();
    if (!byId.has(to)) return;
    select(to);
    // from the large map, carry on in the large map of the next area, on the floor you arrive on
    if (inLightbox && gameMaps?.[to]?.length) {
      const arrive = arrivalExits(byId.get(to))[0];
      const idx = arrive ? gameMaps[to].findIndex((f) => f.map === arrive[1]) : 0;
      openLightbox(byId.get(to), Math.max(0, idx));
    }
  }

  document.addEventListener("click", (ev) => {
    const g = ev.target.closest?.("[data-goto]");
    if (!g) return;
    closeLightbox();
    select(Number(g.dataset.goto));
    $("results").hidden = true;
  });
  $("infoClose").addEventListener("click", () => select(null));

  // ---- the large area map (lightbox): wheel or pinch to zoom, drag to move, arrows for floors ----
  const lb = { zone: null, idx: 0, s: 1, x: 0, y: 0, data: null };
  // (2.54.0, user: "It is so difficult to see each monster spawn points with the name. Try to enhance it with better
  // layout") the big map's monster list: every monster of the floor shown is a numbered row beside the map (picture,
  // name, levels, spawns) and its spawn points are pins with that number in the row's colour. Pointing at a row or a
  // pin shows that monster alone (its pins, its spawn areas; the rest fades); a click keeps it, with its name on the
  // map. Replaces 2.53.0's label on the map for every monster, which hid the points.
  const lbPick = { sel: new Set(), hot: null, list: [], byRow: new Map() }; // names kept / pointed at; the floor's monsters
  let lbGoods = null; // the shop whose goods are unfolded in the list: "zone:number"
  const lbHue = (k) => Math.round((k * 137.508) % 360); // the golden angle: neighbours in the list get far-apart colours
  const lbMap = () => (gameMaps?.[lb.zone?.id] || [])[lb.idx]?.map;
  const LB_SECS = ["exit", "way", "tp", ...PEOPLE_KINDS.slice(0, 3), "npc", "folk", "mob", "nm"]; // the side list's parts, in this order (the numbers run on from mob to nm)
  const lbRows = () => $("lbLists").querySelectorAll("li[data-k]");
  function drawLbPoints() {
    const map = lbMap(), d = map != null ? lb.data : null;
    const lists = d ? mapLists(d, map, peopleExps(d.zone)) : null;
    const mobs = d && lib.ok && d.mobs?.length ? lib.floorMobs(lb.zone.id, d, map) : [];
    const has = !!lists && (mobs.length > 0 || Object.values(lists).some((l) => l.length));
    const legend = has && state.lbMobs, off = state.lbOff;
    $("lbMobsBtn").setAttribute("aria-pressed", String(state.lbMobs));
    $("lbMobsBtn").hidden = !has;
    $("lbLegend").hidden = !legend; // (before the marks are sized: the map gets the room that is left)
    // with the list open its own switches say what is marked, else the card's "Show on the map"
    if (d) {
      drawPoints($("lbPts"), d, map, legend
        ? { exit: !off.exit, way: !off.way, tp: !off.tp, nm: !off.nm, vw: state.pts.vw && !off.nm, mob: !off.mob || !off.nm, q: !off.npc, m: !off.npc, ...Object.fromEntries(PEOPLE_KINDS.map((k) => [k, !off[k]])) } : null);
    } else $("lbPts").innerHTML = "";
    lbPick.list = legend ? mobs : [];
    lbPick.byRow = new Map(lbPick.list.flatMap((m, k) => m.rows.map((r) => [r, k])));
    if (legend) drawLbLists(d, lists);
    for (const g of $("lbPts").querySelectorAll('.pt[data-pk="mob"]')) {
      const m = lbPick.list[lbPick.byRow.get(Number(g.dataset.pi))];
      if (legend && off[m?.nm ? "nm" : "mob"]) g.remove();
    }
    for (const g of $("lbPts").querySelectorAll('.pt[data-pk="mob"]')) {
      const k = lbPick.byRow.get(Number(g.dataset.pi));
      if (k == null) continue;
      g.classList.add("num");
      g.dataset.k = k;
      g.style.setProperty("--hue", lbHue(k));
      const t = document.createElementNS(SVGNS, "text");
      t.setAttribute("class", "pt-num");
      t.textContent = k + 1;
      g.append(t);
    }
    // several monsters share one spot (the middle of a spawn region; ten in North Gustaberg): their pins lay on top
    // of each other. They become a small block round the spot, in number order (--ox / --oy, screen px)
    const spots = new Map();
    for (const g of $("lbPts").querySelectorAll(".pt-mob.num")) {
      const at = g.getAttribute("transform");
      if (!spots.has(at)) spots.set(at, []);
      spots.get(at).push(g);
    }
    for (const pins of spots.values()) {
      pins.sort((a, b) => Number(a.dataset.k) - Number(b.dataset.k));
      clusterOffsets(pins.length, LB_PIN_STEP).forEach(([ox, oy], i) => {
        pins[i].style.setProperty("--ox", String(ox));
        pins[i].style.setProperty("--oy", String(oy));
      });
    }
    drawLbExits(); // after the pins are set out: the names keep clear of them where they stand
    paintLbPick(true);
  }
  // the names of the areas the exits lead to, and of the area's other maps, written beside the exits as the world map does
  // (a click goes there), then the NMs' names beside their marks
  const lbExits = document.createElement("div");
  lbExits.id = "lbExits";
  lbExits.className = "lb-exits";
  $("lbMobs").before(lbExits);
  const ASIDE = 12; // px a mark stands aside from an NM's (style.css .pt.aside)
  const LBX_JOIN = 26; // picture units: exits to one area this near each other share a name
  function drawLbExits() {
    const d = lb.data, seen = [];
    lbExits.innerHTML = !d ? "" : [...$("lbPts").querySelectorAll('.pt[data-pk="exit"]')].map((g) => {
      const i = Number(g.dataset.pi), [to, , x, y, , kind] = d.exits[i];
      const area = byId.get(to);
      if (!area || seen.some((s) => s[0] === to && Math.hypot(s[1] - x, s[2] - y) < LBX_JOIN)) return "";
      seen.push([to, x, y]);
      const text = kind === "boat" ? tr("viaBoat", { a: nameOf(area) }) : kind === "airship" ? tr("viaAirship", { a: nameOf(area) }) : nameOf(area);
      return `<button type="button" class="lbx" tabindex="-1" data-pk="exit" data-pi="${i}" data-to="${to}" data-x="${x}" data-y="${y}">${esc(text)}</button>`;
    }).join("") + (!d ? "" : [...$("lbPts").querySelectorAll('.pt[data-pk="way"]')].map((g) => {
      const i = Number(g.dataset.pi), w = d.ways[i], [, x, y] = w.at, key = `${w.kind} ${w.to[0]}`;
      if (seen.some((s) => s[0] === key && Math.hypot(s[1] - x, s[2] - y) < LBX_JOIN / 2)) return "";
      seen.push([key, x, y]);
      return `<button type="button" class="lbx lbx-way" tabindex="-1" data-pk="way" data-pi="${i}" data-x="${x}" data-y="${y}">${esc(wayText(d, w))}</button>`;
    }).join(""));
    const nms = new Set([...$("lbPts").querySelectorAll('.pt[data-pk="nm"]')].map((g) => Number(g.dataset.pi))); // those marked
    lbExits.insertAdjacentHTML("beforeend", (d ? nmNames(d, lbMap()) : []).filter((n) => nms.has(n.i)).map((n) => `<button type="button" class="lbx lbx-nm" tabindex="-1" data-pk="nm" data-pi="${n.i}" data-name="${esc(plainName(n.name))}" data-x="${n.x}" data-y="${n.y}">${esc(n.name)}</button>`).join(""));
    for (const b of lbExits.children) {
      b.style.left = `${(Number(b.dataset.x) / 512) * 100}%`;
      b.style.top = `${(Number(b.dataset.y) / 512) * 100}%`;
    }
    placeLbExits();
  }
  function placeLbExits() {
    const box = $("lbPts").getBoundingClientRect(), st = $("lbStage").getBoundingClientRect();
    if (!box.width || !lbExits.children.length) return;
    const room = { x: st.left + 2, y: st.top + 2, w: st.width - 4, h: st.height - 4 };
    const spot = (el) => [box.left + (Number(el.dataset.x) / 512) * box.width, box.top + (Number(el.dataset.y) / 512) * box.height];
    const marks = [...$("lbPts").querySelectorAll(".pt:not(.pt-folk)")].map((g) => {
      const [x, y] = g.getAttribute("transform").match(/-?[\d.]+/g).map(Number);
      // a pin moved out of a block, or a mark standing aside from an NM, is where it is drawn
      const ox = (Number(g.style.getPropertyValue("--ox")) || 0) + (g.classList.contains("aside") ? (g.classList.contains("aside-l") ? -ASIDE : ASIDE) : 0);
      const oy = Number(g.style.getPropertyValue("--oy")) || 0;
      return { x: box.left + (x / 512) * box.width + ox - 7, y: box.top + (y / 512) * box.height + oy - 7, w: 14, h: 14 };
    });
    const at = placeBeside([...lbExits.children].map((b, key) => {
      const [x, y] = spot(b);
      return { key, x, y, w: b.offsetWidth, h: b.offsetHeight, optional: b.classList.contains("lbx-nm") };
    }), marks, room);
    [...lbExits.children].forEach((b, key) => {
      // an NM's name with no free side is hidden until you point at its mark or zoom in
      b.classList.toggle("crowded", !at.has(key));
      const [dx, dy] = at.get(key) || [9, -b.offsetHeight / 2];
      b.style.setProperty("--dx", `${dx}px`);
      b.style.setProperty("--dy", `${dy}px`);
    });
  }

  // the side list: a part for each kind, with its count on this map, a fold and a switch for its marks
  function drawLbLists(d, lists) {
    const floors = gameMaps[lb.zone.id];
    const place = (r) => (!r.at ? tr("noSpot") : [r.here ? "" : tr("floor", { n: floorLabel(floors, floors.findIndex((f) => f.map === r.at[0])) }), r.at[3]].filter(Boolean).join(" · "));
    const row = (pk, r, ico, name, extra = "") => `<li data-pk="${pk}" data-pi="${r.i}" tabindex="0" role="button"${r.here ? "" : ' class="elsewhere"'}>${ico}<span class="lbl-name">${esc(name)}</span><span class="lbl-meta">${extra}${esc(place(r))}</span></li>`;
    const ico = (cls) => `<span class="pt-ico ${cls}"></span>`;
    const nmAt = new Map(d.nm.map((n, i) => [plainName(n.n), i]));
    const numbered = new Set(); // the NMs that have a number: one row each
    const mob = (m, k) => {
      const i = m.nm ? nmAt.get(plainName(m.name)) : null;
      if (i != null) numbered.add(i);
      return `<li data-k="${k}" tabindex="0" role="button"${m.nm ? ' class="nm"' : ""}${i != null ? ` data-pk="nm" data-pi="${i}"` : ""}><span class="lbl-num">${k + 1}</span>${m.icon}`
        + `<span class="lbl-name">${esc(m.name)}</span>${m.badges}<span class="lbl-meta">Lv${esc(m.lv)} · ×${m.n}</span>${m.con}</li>`;
    };
    const mobRows = lbPick.list.map((m, k) => [m.nm, mob(m, k)]);
    const nmNum = mobRows.filter(([nm]) => nm), nmRest = lists.nm.filter((r) => !numbered.has(r.i));
    const here = (l) => l.filter((r) => r.here).length;
    const secs = {
      npc: ["lbNpcs", here(lists.npc), lists.npc.map((r) => {
        const n = d.npc[r.i];
        return row("npc", r, `<span class="lbl-icos">${n.q ? ico("pt-q") : ""}${n.m ? ico("pt-m") : ""}</span>`, n.n);
      })],
      tp: ["ptTp", here(lists.tp), lists.tp.map((r) => row("tp", r, ico(`pt-tp tp-${d.tp[r.i][0]}`), d.tp[r.i][1], tpUnlocked(d, r.i) ? '<span class="lbl-have">✓</span> ' : ""))],
      exit: ["ptExit", here(lists.exit), lists.exit.map((r) => {
        const to = byId.get(d.exits[r.i][0]);
        return row("exit", r, ico("pt-exit"), to ? nameOf(to) : String(d.exits[r.i][0]));
      })],
      way: ["ptWay", here(lists.way), lists.way.map((r) => row("way", r, ico("pt-way"), wayText(d, d.ways[r.i])))],
      mob: ["ptMob", mobRows.length - nmNum.length, mobRows.filter(([nm]) => !nm).map(([, h]) => h)],
      nm: ["ptNm", nmNum.length + here(nmRest), [...nmNum.map(([, h]) => h), ...nmRest.map((r) => row("nm", r, ico(d.nm[r.i].vw ? "pt-vw" : "pt-nm"), d.nm[r.i].n))]],
    };
    for (const k of PEOPLE_KINDS) {
      secs[k] = [PEOPLE_LABEL[k], here(lists[k]), lists[k].map((r) => {
        const p = d.people[r.i], sells = p.s?.length, open = sells && lbGoods === `${d.zone}:${r.i}`;
        const role = p.r && p.r !== "shop" ? roleText(p, L()) : "";
        return row("ppl", r, peopleIcon(k), personName(p), role ? `<span class="lbl-role">${esc(role)}</span> ` : "")
          .replace("<li ", `<li ${sells ? `aria-expanded="${!!open}" ` : ""}`) + (open ? `<li class="lbl-goods">${goodsHtml(goods(p, d.goods, L()))}</li>` : "");
      })];
    }
    const box = $("lbLists"), top = box.dataset.zone === String(lb.zone.id) ? box.scrollTop : 0;
    box.dataset.zone = lb.zone.id;
    box.innerHTML = LB_SECS.filter((s) => secs[s][2].length).map((s) => {
      const [title, n, rows] = secs[s], open = !state.lbFold[s];
      return `<section class="lbl-sec"><div class="lbl-head"><button type="button" class="lbl-fold" data-fold="${s}" aria-expanded="${open}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>${esc(tr(title))} <span class="count">${n}</span></button>`
        + `<label class="lbl-show" title="${esc(tr("lbShowTip"))}"><input type="checkbox" data-lbshow="${s}"${state.lbOff[s] ? "" : " checked"}> ${esc(tr("lbShow"))}</label></div><ol${open ? "" : " hidden"}>${rows.join("")}</ol></section>`;
    }).join("");
    box.scrollTop = top;
    for (const li of lbRows()) li.style.setProperty("--hue", lbHue(Number(li.dataset.k)));
  }
  $("lbLists").addEventListener("click", (ev) => {
    const fold = ev.target.closest("[data-fold]");
    if (fold) {
      const s = fold.dataset.fold, open = fold.getAttribute("aria-expanded") !== "true";
      state.lbFold = { ...state.lbFold, [s]: !open };
      fold.setAttribute("aria-expanded", String(open));
      fold.closest("section").querySelector("ol").hidden = !open;
      saveSettings();
      return;
    }
    const li = ev.target.closest("li[data-pk]:not([data-k])");
    if (li) goLbRow(li);
  });
  $("lbLists").addEventListener("change", (ev) => {
    const s = ev.target.dataset.lbshow;
    if (!s) return;
    state.lbOff = { ...state.lbOff, [s]: !ev.target.checked };
    saveSettings();
    drawLbPoints();
    $("lbLists").querySelector(`[data-lbshow="${s}"]`)?.focus({ preventScroll: true });
  });
  // a row clicked: an exit or a way to another map takes you to the next area (as its mark does), the rest move the map to their spot
  function goLbRow(li) {
    const pk = li.dataset.pk, i = Number(li.dataset.pi), d = lb.data;
    if (pk === "exit") {
      goExit(d.exits[i][0], true);
      return;
    }
    if (pk === "way" && d.ways[i].at[0] === lbMap()) { // of another map: go to the spot itself first
      goWay(d, i, true);
      return;
    }
    const lists = mapLists(d, lbMap(), peopleExps(d.zone));
    const at = lists[pk === "ppl" ? d.people[i].k : pk].find((r) => r.i === i)?.at;
    if (!at) return;
    leavePoint();
    if (pk === "ppl" && d.people[i].s) {
      // a shop: everything it sells unfolds under its row (a second click folds it)
      const key = `${d.zone}:${i}`;
      lbGoods = lbGoods === key ? null : key;
      drawLbLists(d, lists);
      paintLbPick();
      $("lbLists").querySelector(`li[data-pk="ppl"][data-pi="${i}"]`)?.focus({ preventScroll: true });
      leavePoint();
      if (!lbGoods) return;
    }
    lbGoTo(at[0], [at[1], at[2]]);
  }
  // the big map on a floor, zoomed in on a spot of its picture
  function lbGoTo(map, at) { // at null: the whole of that map
    const idx = gameMaps[lb.zone.id].findIndex((f) => f.map === map);
    if (idx >= 0 && idx !== lb.idx) openLightbox(lb.zone, idx);
    lbImg.decode().catch(() => {}).then(() => {
      if (lbMap() !== map || !at) return;
      const w = $("lbFrame").offsetWidth, h = $("lbFrame").offsetHeight, st = $("lbStage").getBoundingClientRect();
      lb.s = Math.max(lb.s, 2.2);
      const keep = (v, size, room) => { // no empty space beside the picture
        const m = Math.max(0, (size * lb.s - room) / 2);
        return Math.min(m, Math.max(-m, v));
      };
      lb.x = keep((0.5 - at[0] / 512) * w * lb.s, w, st.width);
      lb.y = keep((0.5 - at[1] / 512) * h * lb.s, h, st.height);
      lbApply();
    });
  }

  // ---- where you are: a tag on that map's button (the card's and the big map's), and in words on the big map ----
  function paintWhere() {
    const w = live?.where?.() || null;
    for (const [box, zone, floors] of [[$("infoBody").querySelector(".floors"), infoCard?.z.id, infoCard?.floors], [$("lbFloors"), lb.zone?.id, gameMaps?.[lb.zone?.id]]]) {
      if (!box || !floors) continue;
      for (const b of box.querySelectorAll("[data-floor]")) {
        const on = !!w && w.zone === zone && floors[Number(b.dataset.floor)]?.map === w.map;
        const text = on ? tr(w.away ? "lastTag" : "youTag") : "";
        let tag = b.querySelector(".you");
        if ((tag?.textContent || "") === text) continue;
        tag?.remove();
        if (!text) continue;
        tag = document.createElement("span");
        tag.className = `you${w.away ? " away" : ""}`;
        tag.textContent = text;
        b.append(tag);
      }
    }
    const me = $("lbMe");
    const area = w && byId.get(w.zone);
    me.hidden = !lb.zone || !area;
    if (me.hidden) return;
    const floors = gameMaps?.[w.zone] || [], idx = floors.findIndex((f) => f.map === w.map);
    const here = w.zone === lb.zone.id;
    me.textContent = tr(here ? (w.away ? "youLastHere" : "youHere") : w.away ? "youLastIn" : "youIn", {
      a: nameOf(area), m: idx >= 0 && floors.length > 1 ? `: ${tr("floor", { n: floorLabel(floors, idx) })}` : "", g: w.grid ? ` (${w.grid})` : "", t: w.ago,
    });
    me.classList.toggle("away", w.away);
    me.disabled = idx < 0;
  }
  $("lbMe").addEventListener("click", () => {
    const w = live?.where?.();
    const idx = (gameMaps?.[w?.zone] || []).findIndex((f) => f.map === w.map);
    if (idx < 0) return;
    if (w.zone !== lb.zone.id) {
      select(w.zone, { fly: false });
      openLightbox(byId.get(w.zone), idx);
    }
    if (w.c) lbGoTo(w.map, w.c);
    live.pingMe?.();
  });

  // the monsters shown alone: those kept and the one pointed at (of this floor)
  function paintLbPick(labels = false) {
    const svg = $("lbPts");
    const map = lbMap();
    const here = new Map(lbPick.list.map((m, k) => [m.name, k]));
    const kept = [...lbPick.sel].filter((n) => here.has(n)).map((n) => here.get(n));
    const ks = new Set(kept);
    if (lbPick.hot != null && here.has(lbPick.hot)) ks.add(here.get(lbPick.hot));
    svg.classList.toggle("lb-focus", ks.size > 0);
    for (const g of svg.querySelectorAll(".pt-mob.num")) g.classList.toggle("on", ks.has(Number(g.dataset.k)));
    for (const li of lbRows()) {
      const k = Number(li.dataset.k);
      li.classList.toggle("on", ks.has(k));
      li.classList.toggle("sel", kept.includes(k));
      li.setAttribute("aria-pressed", String(kept.includes(k)));
    }
    $("lbLegendClear").hidden = !kept.length;
    // an NM whose monster is kept has that name on the map already; while monsters are picked the others' names fade
    const named = new Set(kept.map((k) => plainName(lbPick.list[k].name)));
    for (const b of lbExits.querySelectorAll(".lbx-nm")) b.classList.toggle("dup", named.has(b.dataset.name));
    lbExits.classList.toggle("lb-focus", ks.size > 0);
    // their spawn areas, in their colour, under the marks
    let areas = svg.querySelector(".lbm-areas");
    if (!areas) {
      areas = document.createElementNS(SVGNS, "g");
      areas.setAttribute("class", "lbm-areas");
    }
    svg.prepend(areas);
    areas.innerHTML = [...ks].flatMap((k) => lbPick.list[k].rows.flatMap((r) => (lb.data?.mobs?.[r]?.a || []).filter((a) => a[0] === map)
      .map((a) => `<polygon data-k="${k}" points="${a[1].join(" ")}"/>`))).join("");
    for (const el of areas.children) el.style.setProperty("--hue", lbHue(Number(el.dataset.k)));
    if (!labels) return;
    // a name on the map for each monster kept: on its middle spawn point
    const box = $("lbMobs");
    box.innerHTML = kept.map((k) => {
      const m = lbPick.list[k];
      return `<span class="lbm${m.nm ? " nm" : ""}" data-i="${k}" data-x="${m.x}" data-y="${m.y}" data-prio="${m.n + (m.nm ? 1000 : 0)}"><span class="lbl-num">${k + 1}</span>${m.icon}`
        + `<span class="lbm-name">${esc(m.name)}</span> <b>Lv${esc(m.lv)}</b><span class="lbm-n">×${m.n}</span></span>`;
    }).join("");
    for (const el of box.children) {
      el.style.left = `${(Number(el.dataset.x) / 512) * 100}%`;
      el.style.top = `${(Number(el.dataset.y) / 512) * 100}%`;
      el.style.setProperty("--hue", lbHue(Number(el.dataset.i)));
    }
    spreadLbMobs();
  }
  function spreadLbMobs() {
    const els = [...$("lbMobs").children];
    for (const el of els) {
      el.style.setProperty("--dx", "0px");
      el.style.setProperty("--dy", "0px");
    }
    const items = els.map((el) => {
      const r = el.getBoundingClientRect();
      return { key: el.dataset.i, x: r.left, y: r.top, w: r.width, h: r.height, prio: Number(el.dataset.prio) };
    });
    const moves = spreadNear(items, 2, 6);
    const svg = $("lbPts");
    const u = 512 / (svg.getBoundingClientRect().width || 512); // picture units per screen px
    let lines = svg.querySelector(".lbm-lines");
    if (!lines) {
      lines = document.createElementNS(SVGNS, "g");
      lines.setAttribute("class", "lbm-lines");
    }
    svg.append(lines);
    let html = "";
    els.forEach((el, k) => {
      const [dx, dy] = moves.get(el.dataset.i) || [0, 0];
      el.style.setProperty("--dx", `${dx}px`);
      el.style.setProperty("--dy", `${dy}px`);
      if (dx !== 0 || dy !== 0) {
        const x = Number(el.dataset.x), y = Number(el.dataset.y);
        html += `<line x1="${x}" y1="${y}" x2="${x + dx * u}" y2="${y + (dy - LBM_LIFT - items[k].h / 2) * u}"/>`;
      }
    });
    lines.innerHTML = html;
  }
  const LB_PIN_STEP = 17; // px between the pins of one spot (a pin is 16.5 px across, style.css)
  const LBM_LIFT = 13; // px a name stands above its point (clear of the pin; the same in style.css .lbm)
  function setLbHot(name, scroll = false) {
    if (lbPick.hot === name) return;
    lbPick.hot = name;
    paintLbPick();
    if (scroll && name != null) $("lbLists").querySelector("li.on:not(.sel)")?.scrollIntoView({ block: "nearest" });
  }
  function toggleLbSel(name) {
    if (name == null) return;
    if (lbPick.sel.has(name)) lbPick.sel.delete(name);
    else lbPick.sel.add(name);
    paintLbPick(true);
  }
  const lbNameAt = (target) => {
    const el = target?.closest?.("#lbLists li[data-k], #lbPts .pt-mob.num");
    return el ? { name: lbPick.list[Number(el.dataset.k)]?.name ?? null, pin: el.tagName !== "LI" } : null;
  };
  document.addEventListener("pointerover", (ev) => {
    if ($("lightbox").hidden || !lbPick.list.length) return;
    const at = lbNameAt(ev.target);
    setLbHot(at ? at.name : null, !!at?.pin);
  });
  $("lightbox").addEventListener("click", (ev) => {
    const at = lbNameAt(ev.target);
    if (at) toggleLbSel(at.name);
  });
  $("lbLists").addEventListener("keydown", (ev) => {
    if ((ev.key !== "Enter" && ev.key !== " ") || ev.target.tagName !== "LI") return;
    ev.preventDefault();
    ev.target.click();
  });
  $("lbLegendClear").addEventListener("click", () => {
    lbPick.sel.clear();
    paintLbPick(true);
  });
  $("lbMobsBtn").addEventListener("click", () => {
    state.lbMobs = !state.lbMobs;
    saveSettings();
    drawLbPoints();
  });
  window.addEventListener("resize", () => {
    if ($("lightbox").hidden) return;
    sizePoints($("lbPts"));
    spreadLbMobs();
    placeLbExits();
  });
  const lbImg = $("lbImg");
  function openLightbox(z, idx) {
    const floors = gameMaps?.[z.id] || [];
    if (!floors.length) return;
    if (lb.zone !== z) {
      // another area: the monster shown from the card (clicked in its list) starts kept in the big map's list
      const rows = lib.ok && infoCard?.z === z ? lib.rowsOf(z.id) : [];
      lbPick.sel = new Set(mobHot.sticky.map((r) => rows[r]?.name).filter(Boolean));
      lbPick.hot = null;
    }
    lb.zone = z;
    lb.idx = (idx + floors.length) % floors.length;
    lbImg.src = mapUrl(z.id, floors[lb.idx].map);
    lbImg.alt = nameOf(z);
    $("lbTitle").textContent = nameOf(z);
    $("lbFloors").innerHTML = floors.length > 1
      ? floors.map((f, i) => `<button type="button" class="floor" data-floor="${i}" aria-pressed="${i === lb.idx}">${esc(tr("floor", { n: floorLabel(floors, i) }))}</button>`).join("") : "";
    $("lightbox").hidden = false;
    document.body.classList.add("lb-open");
    lb.data = null;
    $("lbPts").innerHTML = "";
    lbExits.innerHTML = "";
    lbImg.decode().catch(() => {}).then(() => lb.zone === z && !lb.data && live?.drawArea($("lbPts"), z.id, floors[lb.idx].map));
    if (hasAreaData(z.id)) {
      // the same marks as the card's map: NMs and NPCs, exits, monsters and teleports
      loadAreaData(z.id).then((d) => {
        if (lb.zone !== z) return;
        lb.data = d;
        lbImg.decode().catch(() => {}).then(drawLbPoints); // sized once the picture is laid out
      });
    }
    drawPins();
    resetLb();
    paintWhere();
    $("lbClose").focus({ preventScroll: true });
  }
  function closeLightbox() {
    if ($("lightbox").hidden) return;
    $("lightbox").hidden = true;
    document.body.classList.remove("lb-open");
    lb.zone = null;
    leavePoint();
  }
  let lbSpreadAt = null;
  const lbApply = () => {
    $("lbFrame").style.transform = `translate(${lb.x}px, ${lb.y}px) scale(${lb.s})`;
    sizePoints($("lbPts"));
    // (2.53.0) the names on the map keep their size on screen; after a zoom they are moved off one another again
    if ($("lbFrame").style.getPropertyValue("--inv") !== String(1 / lb.s)) {
      $("lbFrame").style.setProperty("--inv", String(1 / lb.s));
      clearTimeout(lbSpreadAt);
      lbSpreadAt = setTimeout(() => {
        spreadLbMobs();
        placeLbExits();
      }, 150);
    }
  };
  function resetLb() {
    lb.s = 1;
    lb.x = 0;
    lb.y = 0;
    lbApply();
  }
  $("lbClose").addEventListener("click", closeLightbox);
  $("lbFloors").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-floor]");
    if (b) openLightbox(lb.zone, Number(b.dataset.floor));
  });
  $("lightbox").addEventListener("click", (ev) => {
    if (ev.target === $("lightbox")) closeLightbox();
  });
  const stage = $("lbStage"); // (the box round it is in the middle of the page: a click beside it closes it)
  stage.addEventListener("wheel", (ev) => {
    ev.preventDefault();
    const r = stage.getBoundingClientRect();
    const px = ev.clientX - r.left - r.width / 2, py = ev.clientY - r.top - r.height / 2;
    const k = Math.exp(-ev.deltaY * 0.0018);
    const s = Math.min(8, Math.max(1, lb.s * k));
    lb.x = px - (px - lb.x) * (s / lb.s);
    lb.y = py - (py - lb.y) * (s / lb.s);
    lb.s = s;
    if (s === 1) lb.x = lb.y = 0;
    lbApply();
  }, { passive: false });
  const lbPtr = new Map();
  stage.addEventListener("pointerdown", (ev) => {
    if (ev.button !== 0 || ev.target.closest?.(".pt, .lbx")) return; // a mark keeps its click (an exit takes you to the next area)
    stage.setPointerCapture(ev.pointerId);
    lbPtr.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
  });
  stage.addEventListener("pointermove", (ev) => {
    const prev = lbPtr.get(ev.pointerId);
    if (!prev) return;
    const cur = { x: ev.clientX, y: ev.clientY };
    if (lbPtr.size === 1) {
      lb.x += cur.x - prev.x;
      lb.y += cur.y - prev.y;
    } else if (lbPtr.size === 2) {
      const other = [...lbPtr.entries()].find(([id]) => id !== ev.pointerId)[1];
      const d0 = Math.hypot(prev.x - other.x, prev.y - other.y), d1 = Math.hypot(cur.x - other.x, cur.y - other.y);
      if (d0 > 0) lb.s = Math.min(8, Math.max(1, lb.s * (d1 / d0)));
    }
    lbPtr.set(ev.pointerId, cur);
    lbApply();
  });
  const lbEnd = (ev) => lbPtr.delete(ev.pointerId);
  stage.addEventListener("pointerup", lbEnd);
  stage.addEventListener("pointercancel", lbEnd);
  stage.addEventListener("dblclick", () => (lb.s > 1 ? resetLb() : ((lb.s = 2.5), lbApply())));
  // the large map takes the keys while it is open (before the map's own arrow keys)
  window.addEventListener("keydown", (ev) => {
    if ($("lightbox").hidden) return;
    const keys = {
      Escape: closeLightbox,
      ArrowLeft: () => openLightbox(lb.zone, lb.idx - 1),
      ArrowRight: () => openLightbox(lb.zone, lb.idx + 1),
      "0": resetLb,
    };
    if (keys[ev.key]) {
      ev.preventDefault();
      ev.stopPropagation();
      keys[ev.key]();
    } else if (["ArrowUp", "ArrowDown", "+", "=", "-"].includes(ev.key)) {
      ev.stopPropagation();
    }
  }, true);

  // ---- search ----
  const search = $("search"), results = $("results");
  let active = 0;
  function renderResults() {
    const q = search.value.trim();
    state.query = q;
    renderList();
    if (!q) {
      results.hidden = true;
      return;
    }
    const found = filterZones(zones, { query: q }).slice(0, 12);
    active = Math.min(active, Math.max(0, found.length - 1));
    results.innerHTML = found.length
      ? found.map((z, i) => `<li role="option" aria-selected="${i === active}" data-goto="${z.id}" data-exp="${z.exp}"><span class="sw"></span><span class="nm">${esc(z.name)}</span><span class="meta">${z.aka?.[0] ? `${esc(z.aka[0])} &middot; ` : ""}${esc(expName(z.exp, L(), true))} &middot; ${esc(kindName(z.kind, WORDS))}</span></li>`).join("")
      : `<li class="none">${esc(tr("noArea", { q }))}</li>`;
    results.hidden = false;
  }
  search.addEventListener("input", () => {
    active = 0;
    renderResults();
  });
  search.addEventListener("keydown", (ev) => {
    const items = [...results.querySelectorAll("[data-goto]")];
    if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
      ev.preventDefault();
      if (!items.length) return;
      active = (active + (ev.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
      items.forEach((li, i) => li.setAttribute("aria-selected", String(i === active)));
    } else if (ev.key === "Enter" && items[active]) {
      select(Number(items[active].dataset.goto));
      results.hidden = true;
    } else if (ev.key === "Escape") {
      search.value = "";
      renderResults();
      mapEl.focus();
    }
  });
  search.addEventListener("focus", () => search.value && renderResults());
  document.addEventListener("pointerdown", (ev) => {
    if (!ev.target.closest(".search")) results.hidden = true;
  });

  // ---- the list of all areas, grouped like the map is coloured; both languages' names ----
  // (2.55.0) state.meZone: your area while you are in the game (live-ui.js meZone), marked in the list
  function renderList() {
    const meZ = state.meZone != null ? byId.get(state.meZone) : null;
    $("listMe").hidden = !meZ;
    if (meZ) {
      $("listMe").textContent = tr("listMe", { a: nameOf(meZ) });
      $("listMe").title = tr("listMeTip");
    }
    const list = filterZones(zones, { exps: state.exps, query: state.query });
    $("listCount").textContent = String(list.length);
    if (!$("listBox").open) return;
    const groups = groupZones(list, state.group, groupOrder(state.group, zones));
    const byExp = state.group === "exp";
    const folded = new Set(state.collapsed[state.group] || []);
    let html = "";
    for (const [k, zs] of groups) {
      if (!state.query) zs.sort(byKindThenName(nameOf, state.lang));
      const head = byExp ? `data-exp="${k}"` : `data-gc="${groupColor(state.group, k, regionPalette)}"`;
      const open = !!state.query || !folded.has(k); // a search shows every match, folded or not
      const hasMe = !!meZ && zs.includes(meZ);
      // (2.55.0) the chevron folds; the name lights the group's areas on the map when pointed at and shows them all on a click
      html += `<h3 ${head}${hasMe ? ' class="has-me"' : ""}><button type="button" class="grp grp-fold" data-grp="${esc(k)}" aria-expanded="${open}" title="${esc(tr(open ? "collapseAll" : "expandAll"))}"><span class="chev" aria-hidden="true"></span></button>`
        + `<button type="button" class="grp grp-show" data-grp-show="${esc(k)}" title="${esc(tr("listGrpHint"))}"><span class="sw"></span><span class="grp-nm">${groupHtml(k)}</span> <span class="count">${zs.length}</span>${hasMe ? `<span class="me-dot" title="${esc(tr("listMeTag"))}"></span>` : ""}</button></h3><ul${open ? "" : " hidden"}>`;
      html += zs.map((z) => {
        const sub = otherName(z, names, L());
        const meta = [gameMaps?.[z.id] ? '<span class="has-map" aria-hidden="true">▦</span>' : "", state.group === "kind" ? "" : esc(kindName(z.kind, WORDS))].filter(Boolean).join(" ");
        const me = z === meZ;
        const cls = [me ? "me" : "", z.id === state.selected ? "sel" : ""].filter(Boolean).join(" ");
        return `<li${byExp ? "" : ` data-exp="${z.exp}"`}${cls ? ` class="${cls}"` : ""}><button class="link-btn" data-goto="${z.id}">${byExp ? "" : `<span class="dot" title="${esc(expName(z.exp, L()))}"></span>`}<span class="nm">${esc(nameOf(z))}</span>${sub ? `<span class="sub" lang="${L() === "ja" ? "en" : "ja"}">${esc(sub)}</span>` : ""}</button><span class="kind">${me ? `<span class="me-tag">${esc(tr("listMeTag"))}</span>` : ""}${meta}</span></li>`;
      }).join("");
      html += "</ul>";
    }
    $("list").innerHTML = html || `<p class="empty">${esc(tr("noMatch"))}</p>`;
    paint($("list"));
  }
  $("listBox").addEventListener("toggle", () => {
    renderList();
    showListSel();
  });

  // (2.56.0, user: "click on area will jump to area in the list") the selected area's row is marked; while the Areas
  // page shows, its group unfolds and the row is scrolled into view when it is out of sight
  function markListSel() {
    for (const li of $("list").querySelectorAll("li.sel")) li.classList.remove("sel");
    const b = state.selected != null ? $("list").querySelector(`[data-goto="${state.selected}"]`) : null;
    b?.closest("li").classList.add("sel");
    return b?.closest("li") || null;
  }
  function showListSel() {
    const row = markListSel();
    if (!row || state.ptab !== "areas" || !$("listBox").open) return;
    const grp = row.closest("ul")?.previousElementSibling?.querySelector("[data-grp]");
    if (grp?.getAttribute("aria-expanded") === "false") setFolded([grp.dataset.grp], false);
    const box = $("panelBody").getBoundingClientRect(), r = row.getBoundingClientRect();
    if (r.top < box.top + 40 || r.bottom > box.bottom - 8) row.scrollIntoView({ block: "center", behavior: "smooth" });
  }

  // fold a group of the list away, or all of them; remembered per grouping
  function setFolded(keys, fold) {
    const set = new Set(state.collapsed[state.group] || []);
    for (const k of keys) {
      if (fold) set.add(k);
      else set.delete(k);
      const b = $("list").querySelector(`[data-grp="${CSS.escape(k)}"]`);
      if (!b) continue;
      b.setAttribute("aria-expanded", String(!fold));
      b.title = tr(fold ? "expandAll" : "collapseAll");
      b.closest("h3").nextElementSibling.hidden = fold;
    }
    state.collapsed = { ...state.collapsed, [state.group]: [...set] };
    saveSettings();
  }
  $("list").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-grp]");
    if (b) setFolded([b.dataset.grp], b.getAttribute("aria-expanded") === "true");
    const show = ev.target.closest("[data-grp-show]");
    if (show) flyToGroup(groupMembers(show.dataset.grpShow, true));
  });
  // (2.55.0) pointing at a group's name in the list (or a group in the Map page's legend) lights its areas on the map
  const grpTarget = (ev) => ev.target.closest?.("#list [data-grp-show], #legend [data-leg]");
  const grpKeyOf = (b) => b && (b.dataset.grpShow ?? b.dataset.leg);
  for (const type of ["pointerover", "focusin"]) {
    document.addEventListener(type, (ev) => {
      if (ev.pointerType === "touch") return;
      const b = grpTarget(ev);
      const k = grpKeyOf(b);
      if (k === hotGroup) return;
      setHotGroup(k == null ? null : k, b?.closest("#list") != null);
    });
  }
  const allGroups = () => groupOrder(state.group, zones);
  $("expandAll").addEventListener("click", () => setFolded(allGroups(), false));
  // (2.55.0) "You are here: ...": unfold your area's group and bring its row into view
  $("listMe").addEventListener("click", () => {
    const meZ = byId.get(state.meZone);
    if (!meZ) return;
    if (!$("listBox").open) $("listBox").open = true; // (renders the list now, not at its toggle event)
    const key = [...groupZones([meZ], state.group, groupOrder(state.group, zones)).keys()][0];
    if (key != null && (state.collapsed[state.group] || []).includes(key)) setFolded([key], false);
    else renderList();
    const row = $("list").querySelector("li.me");
    if (!row) return; // filtered out by the search or the expansions
    row.scrollIntoView({ block: "center", behavior: "smooth" });
    row.classList.remove("flash");
    void row.offsetWidth;
    row.classList.add("flash");
  });
  $("collapseAll").addEventListener("click", () => setFolded(allGroups(), true));

  // ---- minimap ----
  const mini = $("minimap"), mctx = mini.getContext("2d");
  const overview = new Image();
  overview.src = `tiles/overview.${info.format}`;
  overview.onload = () => drawMinimap();
  function drawMinimap() {
    if (!mini.clientWidth) return; // hidden on phones
    const W = mini.width, H = mini.height, k = W / info.width;
    mctx.clearRect(0, 0, W, H);
    if (overview.complete && overview.naturalWidth) mctx.drawImage(overview, 0, 0, W, H);
    mctx.globalAlpha = 0.55;
    for (const z of zones) {
      if (!z.shape || !state.exps.has(z.exp)) continue;
      mctx.fillStyle = colorOf(z);
      mctx.beginPath();
      for (const ring of z.shape) ring.forEach(([x, y], i) => (i ? mctx.lineTo(x * k, y * k) : mctx.moveTo(x * k, y * k)));
      mctx.fill();
    }
    mctx.globalAlpha = 1;
    if (state.hover?.at) {
      mctx.beginPath();
      mctx.arc(state.hover.at[0] * k, state.hover.at[1] * k, 5, 0, Math.PI * 2);
      mctx.fillStyle = "#fff";
      mctx.fill();
      mctx.lineWidth = 2;
      mctx.strokeStyle = "#111";
      mctx.stroke();
    }
    const v = viewer.view, scr = viewer.screen;
    const a = screenToWorld(v, 0, 0), b = screenToWorld(v, scr.w, scr.h);
    mctx.strokeStyle = "#fff";
    mctx.lineWidth = 2;
    mctx.strokeRect(a.x * k, a.y * k, (b.x - a.x) * k, (b.y - a.y) * k);
    mctx.strokeStyle = "rgba(0,0,0,.6)";
    mctx.lineWidth = 1;
    mctx.strokeRect(a.x * k - 1.5, a.y * k - 1.5, (b.x - a.x) * k + 3, (b.y - a.y) * k + 3);
  }
  let miniDrag = false;
  const miniJump = (ev) => {
    const r = mini.getBoundingClientRect();
    const wx = ((ev.clientX - r.left) / r.width) * info.width, wy = ((ev.clientY - r.top) / r.height) * info.height;
    viewer.setView(centreOn(wx, wy, viewer.view.s, viewer.screen));
  };
  mini.addEventListener("pointerdown", (ev) => {
    miniDrag = true;
    mini.setPointerCapture(ev.pointerId);
    miniJump(ev);
  });
  mini.addEventListener("pointermove", (ev) => miniDrag && miniJump(ev));
  mini.addEventListener("pointerup", () => (miniDrag = false));

  // ---- zoom buttons and keys ----
  $("zoomIn").addEventListener("click", () => viewer.zoomBy(1.6));
  $("zoomOut").addEventListener("click", () => viewer.zoomBy(1 / 1.6));
  $("zoomFit").addEventListener("click", () => viewer.flyTo(homeView()));
  viewer.onHome = () => viewer.flyTo(homeView());
  document.addEventListener("keydown", (ev) => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(ev.target.tagName);
    if (ev.key === "/" && !typing) {
      ev.preventDefault();
      search.focus();
      search.select();
    } else if (ev.key === "Escape" && state.picking) {
      setPicking(false);
    } else if (ev.key === "Escape" && !typing && lib.ok && lib.nmOpen()) {
      lib.closeNm();
    } else if (ev.key === "Escape" && !typing) {
      select(null);
    }
  });

  // Where the open panel ends on a wide screen (0 on phones or when it is folded away).
  function panelEdge() {
    return viewer.screen.w > 720 && !$("panel").classList.contains("collapsed") ? $("panel").getBoundingClientRect().right : 0;
  }

  // The whole world, fitted into the space the open panel leaves free.
  function homeView() {
    const scr = viewer.screen;
    const left = panelEdge();
    const v = fitView(viewer.world, { w: scr.w - left, h: scr.h }, 0.98);
    return { ...v, x: v.x + left };
  }

  // ---- address bar ----
  function writeHash() {
    const v = viewer.view, scr = viewer.screen;
    const c = screenToWorld(v, scr.w / 2, scr.h / 2);
    const start = timelineIndex(state.exps) === START_STEP; // the default is left out; anything else (all too) is written
    const h = formatHash({ cx: c.x, cy: c.y, s: v.s, area: state.selected, route: state.route?.from === state.selected ? state.route?.to : null, exps: start ? null : EXP_KEYS.filter((k) => state.exps.has(k)) });
    if (h !== location.hash) history.replaceState(null, "", h);
  }

  // ---- start ----
  const saved = loadSettings();
  lib = setupMonsters({
    raw: mobsData, pics: picsData, wiki: wikiData?.nms, fams: famsData, zones, byId, viewer, mapEl, els, state, tr, esc, saved, paint, nameOf, layerOn, select, focusPlace, loadPoints, regionLabel: (r) => regionName(r, names, state.lang),
    flyToBox, saveSettings, setGroup: setGroupSaved, refreshGroup, lastGroup: () => lastGroup, hotMobs,
    redrawPoints: () => {
      drawMiniPoints();
      if (lb.zone && lb.data) drawLbPoints();
    },
    ptTip: showTipHtml, hidePtTip,
    // (1.22.0) the live layer's words on a big NM's tooltip and its pinned card
    kpLiveTip: (p) => live?.kpTip?.(p) || "",
    nmOpened: (p, place) => live?.nmOpened?.(p, place),
    popTip: (i) => live?.popTip?.(i) ?? "",
    onRanked: () => live?.campsChanged?.(),
    showPanelTab: (tab) => setPanelTab(tab),
  });
  // (2.82.0) the Items page: its monsters are the library's, so only with it
  items = lib.ok ? setupItems({ state, byId, zones, lib, esc, tr, nameOf, select, showPanelTab: (tab) => setPanelTab(tab) }) : null;
  document.querySelector('#ptabs [data-ptab="items"]').hidden = !items;
  // the Monsters page only when there is a monster library
  document.querySelector('#ptabs [data-ptab="mon"]').hidden = monBoxes().every((b) => b.hidden);
  setPanelTab(saved.ptab || (monitored ? "live" : "map"), { save: false });
  state.lang = startLang(readShared(), saved.lang, navigator.languages || [navigator.language], framed);
  if (saved.opacity != null && saved.opacity !== "") $("opacity").value = saved.opacity;
  applyStrength();
  for (const [id, key] of [["showShapes", "shapes"], ["showCities", "cities"], ["showDungeons", "dungeons"], ["showOther", "other"]]) {
    if (typeof saved[key] === "boolean") $(id).checked = saved[key];
    mapEl.classList.toggle(layerToggles[id], !$(id).checked);
  }
  if (typeof saved.regions === "boolean") $("showRegions").checked = saved.regions;
  setPanel(saved.panel ?? window.innerWidth > 720);
  setPanelWidth(saved.panelW ?? PANEL_WIDTH);
  setInfoWidth(saved.infoW ?? INFO_WIDTH);
  if (saved.pts && typeof saved.pts === "object") for (const k of POINT_KINDS) if (typeof saved.pts[k] === "boolean") state.pts[k] = saved.pts[k];
  if (saved.pts && typeof saved.pts === "object") for (const k of TP_KINDS) if (typeof saved.pts[`tp_${k}`] === "boolean") state.pts[`tp_${k}`] = saved.pts[`tp_${k}`];
  if (saved.pts && saved.pts.exit === undefined) state.pts.exit = true; // exits came in 1.5.0
  if (saved.collapsed && typeof saved.collapsed === "object") {
    for (const m of GROUP_MODES) if (Array.isArray(saved.collapsed[m])) state.collapsed[m] = saved.collapsed[m].map(String);
  }
  state.links = saved.links ?? true;
  $("showLinks").checked = state.links;
  state.gates = saved.gates ?? true;
  state.lbMobs = saved.lbMobs ?? true; // (2.53.0) the big map's side list (2.54.0; labels before)
  state.lbOff = { ...saved.lbOff }; // its parts not marked on the map, and those folded
  state.lbFold = { ...saved.lbFold };
  $("showGates").checked = state.gates;
  $("showGates").disabled = !state.links;
  state.names = NAME_MODES.includes(saved.names) ? saved.names : "main";
  for (const b of document.querySelectorAll("[data-names]")) b.setAttribute("aria-pressed", String(b.dataset.names === state.names));
  setGroup(saved.group);

  const h = parseHash(location.hash);
  if (h.exps) state.exps = new Set(h.exps.filter((k) => EXP_BY_KEY[k]));
  applyLanguage();
  if (h.s) viewer.setView(centreOn(h.cx, h.cy, h.s, viewer.screen));
  else viewer.setView(startView(viewer.screen, panelEdge()), { silent: true });
  if (h.area != null && byId.has(h.area)) select(h.area, { fly: !h.s });
  if (h.area != null && h.route != null && byId.has(h.area) && byId.has(h.route)) setRoute(h.area, h.route, { fly: !h.s });
  drawMinimap();

  trip = setupTrip({
    viewer, mapEl, byId, graph, keys: mobsData?.keys, exits: exitsData, tr, esc, nameOf, extOf, spotAt, flyToBox, look, nmsHereText, openNms,
    shown: () => state.exps,
    floorName: (zone, map) => {
      const floors = gameMaps?.[zone] || [], i = floors.findIndex((f) => f.map === map);
      return floors.length > 1 && i >= 0 ? tr("floor", { n: floors[i].label ?? String(i + 1) }) : "";
    },
    showPin: (p) => {
      tripPin = p;
      drawPins();
    },
    clearAreaRoute: () => {
      if (state.route) clearRoute();
    },
    closeInfo: () => {
      if (state.selected != null) select(null);
    },
  });

  // the live layers, when the World monitor serves the page (else nothing is asked for)
  setupLive({
    viewer, mapEl, byId, zones, state, tr, esc, nameOf, extOf, select, flyToBox, flyToZone, hashArea: h.area, L,
    card: () => infoCard, lib: () => lib, first: firstLive, travel: (info) => trip.update(info),
    unlocks: (marks) => { // (monitor 2.100.0) the teleports your character has unlocked: their marks change their look
      if (JSON.stringify(marks) === JSON.stringify(state.unlocks || {})) return;
      state.unlocks = marks;
      lib?.paintUnlocks?.();
      drawMiniPoints();
      if (lb.zone && lb.data) drawLbPoints();
    },
    meZone: (id) => { // your area, or null when you are not in the game
      if (state.meZone === id) return;
      state.meZone = id;
      renderList();
    },
    // the Live and Travels pages, shown since the start, get their contents
    liveTabs: () => {
      for (const id of ["liveBox", "travelBox"]) $(id).removeAttribute("data-wait");
    },
    route: (from, to) => findRoute(graph, from, to), setRoute,
    // a world point in the middle of the free map (between the panel and the info card), at once and at this zoom
    centreAt: (wx, wy) => {
      const scr = viewer.screen, s = viewer.view.s;
      const left = panelEdge();
      const right = scr.w > 720 && !$("info").hidden ? $("info").getBoundingClientRect().left : scr.w;
      viewer.setView({ s, x: (left + right) / 2 - wx * s, y: scr.h / 2 - wy * s });
    },
    meMoved: paintWhere,
    // the area maps shown now: the info card's floor, and the large map's
    areaTargets: () => [
      infoCard && infoCard.floors[infoCard.shown] ? { svg: $("miniPts"), zone: infoCard.z.id, map: infoCard.floors[infoCard.shown].map } : null,
      lb.zone && gameMaps?.[lb.zone.id]?.[lb.idx] ? { svg: $("lbPts"), zone: lb.zone.id, map: gameMaps[lb.zone.id][lb.idx].map } : null,
    ].filter(Boolean),
  }).then((api) => {
    live = api;
    paintWhere();
    // the live layer has had its first look (which opens your area): now a spot from the World monitor can show
    if (framed) window.parent.postMessage({ wmReady: true }, location.origin);
    if (api || !monitored) return;
    // no live data after all (an older monitor, or it stopped): back to the map's pages
    for (const b of liveTabBtns) b.hidden = true;
    if (state.ptab === "live" || state.ptab === "travel") setPanelTab("map", { save: false });
  }).catch((err) => console.error(err));
}

main().catch((err) => {
  console.error(err);
  document.body.insertAdjacentHTML("beforeend", `<p class="noscript">The map could not load: ${esc(err.message)}</p>`);
});
