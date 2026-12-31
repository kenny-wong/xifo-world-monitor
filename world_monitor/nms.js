// The "NMs" tab: every notorious monster, by region and area (a list, nm-areas.js, or the world map with a bubble per
// region), on the game's own map of each area (pictures read from your FFXI client by world_monitor_maps.py) and in a
// table beside it; the picked NM's card with its drops, your checklist, and the NM log. One row on top: search, the
// filters behind a button, the checklist and small numbers that filter too. Its layout: nms.css.
// A shared file (core_files.json). What differs between the programs is in nms-own.js: what each knows about an NM's
// state (a column, the marks on the maps, the number buttons, lines on the card), which chances and rules it shows, and the words.
// /api/nms (every NM, asked once), /api/nms/events (the NM log), /api/nms/checklist, /api/nms/area (spawn areas on an
// area's maps), /api/map (a map picture). Plain DOM and SVG.
import { POS, WORLD_POS, EAST_POS, EAST_SKETCH, SHORT, NATION_TITLE, isCapital, isEast, landClass, nameAt, landOf, landsSvg, nationLegend, shieldPath, sheetFor, sheetButton, bindSheetButtons, regionOf as gameRegionOf, agoText, youMarkAway } from './areas.js';
import { attachZoom, homeView, pictureTransform, project, zoomText } from './map-zoom.js';
import { areaEn, areaJa, dual, dualText, lang, order, regionJa, regionLabel } from './lang.js';
import { $, esc, fmt } from './me-format.js';
import { areaGroups, areaListHtml, isOpen, zoneCounts } from './nm-areas.js';
import { markHeads, nextSort, savedSort, sortRows } from './nm-sort.js';
import { clock, levelText } from './nm-text.js';
import * as own from './nms-own.js'; // (it uses this file's helpers too, inside its functions only)
import { KEYS } from './site.js';

const SVG = 'http://www.w3.org/2000/svg';
const STORE = `${KEYS}nms:v1`;

export const KIND_LABEL = {
  king: 'Land King', timed: 'Timed', condition: 'Timed, with a condition', lottery: 'Lottery', forcepop: 'Force pop',
  linked: 'Linked', quest: 'Quest', system: 'System', other: 'Scripted', voidwalker: 'Voidwalker', battlefield: 'Battlefield',
  instance: 'Instance', unused: 'Never spawns',
};
export const KIND_HELP = {
  king: 'A Land King (Fafnir, Behemoth, Adamantoise and their kings)',
  timed: 'Comes back on its own timer after it is defeated',
  condition: 'Its own timer, but only at a time of day, in a weather or moon phase',
  lottery: 'A placeholder monster in its spot may roll it when defeated, unless its cooldown runs',
  forcepop: 'Called at a ??? or an NPC, usually with an item or key item',
  linked: 'Another monster or the area itself spawns it',
  quest: 'Appears during a quest or mission',
  system: 'Conquest Garrison, Besieged or a treasure Mimic',
  other: 'Spawned by a script that was not traced',
  voidwalker: "Sensed with an Abyssite from Assai Nybaem (Ru'Lude Gardens): /heal in its area, then follow it",
  battlefield: 'Inside a battlefield (BCNM / KSNM / ENM)',
  instance: 'Inside instanced content (Dynamis, Limbus, Assault, Nyzul...)',
  unused: own.UNUSED_HELP,
};

// areas the game puts in no region get a bubble of their own (Dynamis, Promyvion, the Tu'Lia areas, ships)
const EXTRA_POS = { Dynamis: [336, 214], Promyvion: [318, 40], 'Sea routes': [150, 222], Other: [292, 222] };

// ------------------------------------------------------------------ small helpers (DOM-free, tested)
export function nmRegion(zone, name) {
  const r = gameRegionOf(zone);
  if (r !== 'Other') return r;
  const n = name || '';
  if (n.startsWith('Dynamis')) return 'Dynamis';
  if (n.startsWith('Promyvion') || n.startsWith('Spire of')) return 'Promyvion';
  if (/^(Al'Taieu|Grand Palace of Hu'Xzoi|The Garden of Ru'Hmet)/.test(n)) return "Tu'Lia";
  if (/^(Ship bound|Silver Sea route|Open sea route|Manaclipper|Phanauet)/.test(n)) return 'Sea routes';
  return 'Other';
}

// a region's areas by name, except that an inner area goes right after the dungeon it is entered from (zone.after,
// from the reference data), when both are in the same region: Beadeaux, Qulun Dome, then Pashhow Marshlands. Each area
// sorts by the names on its way in.
export function areaOrder(ids, zoneOf, nameOf, regionOf) {
  const parentOf = (z) => {
    const p = zoneOf(z)?.after;
    return p != null && p !== z && regionOf(p) === regionOf(z) ? p : null;
  };
  const path = (z) => {
    const names = [];
    const seen = new Set();
    for (let c = z; c != null && !seen.has(c); c = parentOf(c)) { seen.add(c); names.unshift(nameOf(c)); }
    return names;
  };
  const paths = new Map(ids.map((z) => [z, path(z)]));
  return ids.slice().sort((a, b) => {
    const pa = paths.get(a);
    const pb = paths.get(b);
    for (let k = 0; k < Math.min(pa.length, pb.length); k += 1) {
      const c = pa[k].localeCompare(pb[k]);
      if (c) return c;
    }
    return pa.length - pb.length;
  });
}

// Vana'diel time as the game counts it: from this Earth second, 25 times as fast (a game hour is 144 s). Earth unix
// seconds -> { h, m, text: "07:45" }. DOM-free (tested).
const VANA_EPOCH = 1009810800;
export function vanaClock(now) {
  const mins = Math.floor((now - VANA_EPOCH) * 25 / 60);
  const h = Math.floor(mins / 60) % 24;
  const m = mins % 60;
  return { h, m, text: `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}` };
}

// What a region's bubble on the world map says (its number of NMs, or what nms-own.js has for it), and the font size
// that fits it inside a bubble of radius r (base, or smaller for a small bubble). DOM-free (tested).
export function bubbleText(text, r, base) {
  const fit = (2 * r - 3) / (text.length * 0.6); // (a bold digit is about 0.6 of the font size wide)
  return { text, font: Math.min(base, Math.max(5, Math.round(fit * 10) / 10)) };
}

// One event of /api/nms/events as the log shows it: { cls, label, text }; nm: its row in the list, pop: what brought it
// (nms-own.js popsOf). The kinds only one program knows: nms-own.js eventText. DOM-free (tested).
export function eventView(ev, nm = null, pop = null) {
  if (ev.e === 'death') {
    const by = ev.by ? `by ${ev.by}` : 'killer unknown';
    return { cls: 'ev-death', label: 'Killed', text: ev.who && ev.who !== 'you' ? `${by} (${own.WHO[ev.who] || ev.who})` : by };
  }
  if (ev.e === 'slain') return { cls: 'ev-slain', label: 'You died', text: `${ev.player || 'your character'} was defeated by it` };
  return own.eventText(ev, nm, pop);
}

// Adds new events to the kept list (oldest first, at most `max`), skipping ones already kept. Returns the keys of
// the new ones, so the log can flash them once.
export const eventKey = (ev) => [ev.t, ev.e, ev.i, ev.zone, ev.name, ev.ph, ev.by, ev.roll, ev.item, ev.to, ev.player].join('|');
export function mergeEvents(list, fresh, max = 300) {
  const have = new Set(list.map(eventKey));
  const added = [];
  for (const ev of fresh || []) {
    const k = eventKey(ev);
    if (have.has(k)) continue;
    have.add(k);
    list.push(ev);
    added.push(k);
  }
  list.sort((a, b) => a.t - b.t);
  if (list.length > max) list.splice(0, list.length - max);
  return added;
}

// Labels of the area map's NM marks. A name sits right of its dot unless it would cover another name or dot, or run
// off the map; then it moves to the nearest free spot around the dot (rings of 12 directions, further out each time)
// and a line points from the name back to its dot. marks: [{x, y, text, big}] in map pixels. Returns, in the same
// order, {tx, ty, anchor, line: [x1, y1, x2, y2] or null}. avoid: more boxes {x, y, w, h} to keep clear
// of. DOM-free (tested).
export function placeLabels(marks, size = 512, charW = 6.6, lineH = 13, avoid = []) {
  const placed = [...avoid];
  const dots = marks.map((m) => ({ x: m.x - 6, y: m.y - 6, w: 12, h: 12 }));
  const overlaps = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
  const free = (box, own) => box.x >= 2 && box.y >= 2 && box.x + box.w <= size - 2 && box.y + box.h <= size - 2
    && !placed.some((b) => overlaps(box, b)) && !dots.some((d, k) => k !== own && overlaps(box, d));
  return marks.map((m, own) => {
    const w = m.text.length * charW * (m.big ? 1.2 : 1) + 4;
    const h = lineH * (m.big ? 1.2 : 1);
    const at = (left, top) => ({ x: left, y: top, w, h });
    let box = at(m.x + 8, m.y - h / 2 - 1);
    let anchor = 'start';
    let moved = false;
    if (!free(box, own)) {
      search: for (const r of [24, 40, 58, 80, 104]) {
        for (let k = 0; k < 12; k += 1) {
          const a = (k * Math.PI) / 6;
          const cx = m.x + r * Math.cos(a);
          const cy = m.y + r * Math.sin(a);
          const side = Math.cos(a) > 0.3 ? 'start' : Math.cos(a) < -0.3 ? 'end' : 'middle';
          const left = side === 'start' ? cx : side === 'end' ? cx - w : cx - w / 2;
          const b = at(left, cy - h / 2);
          if (free(b, own)) { box = b; anchor = side; moved = true; break search; }
        }
      }
    }
    placed.push(box);
    const tx = anchor === 'start' ? box.x + 2 : anchor === 'end' ? box.x + box.w - 2 : box.x + box.w / 2;
    const ty = box.y + h - 3;
    let line = null;
    if (moved) { // from the dot's edge to the nearest point of the name's box
      const nx = Math.max(box.x, Math.min(m.x, box.x + box.w));
      const ny = Math.max(box.y, Math.min(m.y, box.y + box.h));
      const d = Math.hypot(nx - m.x, ny - m.y) || 1;
      line = [m.x + ((nx - m.x) * 6) / d, m.y + ((ny - m.y) * 6) / d, nx, ny].map((v) => Math.round(v * 10) / 10);
    }
    return { tx: Math.round(tx * 10) / 10, ty: Math.round(ty * 10) / 10, anchor, line };
  });
}

// ------------------------------------------------------------------ the NM checklist (DOM-free, tested)
// An entry is {kills, drops: [item slug], first, last} (world_monitor_nms.py clean_entry); none = not beaten.
export const isBeaten = (entry) => (entry?.kills || 0) > 0;
// it killed your character and you have never beaten it: a red cross after its name. DOM-free (tested)
export const isLost = (entry, died) => !isBeaten(entry) && (died || 0) > 0;
// after an NM's name: how many times you beat it (a green tick and the count) and how many times it killed you (a red
// cross and the count), each only when not 0. DOM-free (tested)
export function tallyHtml(entry, died) {
  const kills = entry?.kills || 0;
  const deaths = died || 0;
  const times = (k) => (k === 1 ? 'once' : `${k} times`);
  const parts = [];
  if (kills > 0) parts.push(`<span class="t-kill" title="You beat it ${times(kills)}">&#10003;${kills}</span>`);
  if (deaths > 0) parts.push(`<span class="t-died" title="It killed you ${times(deaths)}">&#10007;${deaths}</span>`);
  return parts.length ? ` <span class="tally">${parts.join('')}</span>` : '';
}

// What to send for a checklist action on an NM: {kills, drops}. toggle: beaten <-> not beaten (unticking clears the
// kills and drops), more / less: one kill more or fewer (never under 1 while beaten), drop: tick or untick an item
// (a drop got means it was beaten).
export function nextEntry(entry, action, slug) {
  const kills = entry?.kills || 0;
  const drops = [...(entry?.drops || [])];
  switch (action) {
    case 'toggle': return kills > 0 ? { kills: 0, drops: [] } : { kills: 1, drops };
    case 'more': return { kills: kills + 1, drops };
    case 'less': return { kills: Math.max(1, kills - 1), drops };
    case 'drop': {
      const at = drops.indexOf(slug);
      if (at >= 0) drops.splice(at, 1); else drops.push(slug);
      return { kills: Math.max(1, kills), drops };
    }
    default: return { kills, drops };
  }
}

// how many of the NMs in a list are beaten
export const beatenCount = (list, done) => list.filter((n) => isBeaten(done?.[n.key])).length;

// the checklist line on an NM's card
export function doneText(entry) {
  if (!isBeaten(entry)) return 'Not beaten yet';
  const times = entry.kills === 1 ? 'once' : `${entry.kills} times`;
  const when = entry.first && entry.last && entry.first !== entry.last ? `first ${entry.first}, last ${entry.last}` : (entry.first ? `on ${entry.first}` : '');
  return `Beaten ${times}${when ? `, ${when}` : ''}`;
}

// does an NM pass the filters (f.done: 'all', 'todo' or 'beaten', with the checklist)
export function keepNm(nm, f, done) {
  if (f.exps && !f.exps.has(nm.exp)) return false;
  if (!f.kinds.has(nm.kind)) return false;
  if (f.done === 'todo' && isBeaten(done?.[nm.key])) return false;
  if (f.done === 'beaten' && !isBeaten(done?.[nm.key])) return false;
  if (f.q) {
    const q = f.q.toLowerCase();
    if (!nm.name.toLowerCase().includes(q) && !(nm.species || '').replace(/_/g, ' ').includes(q)) return false;
  }
  return true;
}

// The kept sizes of the panels, checked: { key: share of the board }. list / map: the left panel's width with the list or
// the world map in it, right: the right list's, table: the table's beside the area map (all of the board's width), under:
// the map's height while the table is under it (of the board's height). DOM-free (tested).
export function savedSizes(o) {
  return Object.fromEntries(['list', 'map', 'right', 'table', 'under'].map((k) => [k, o?.[k]]).filter(([, v]) => Number.isFinite(v) && v > 0 && v < 1));
}

// ------------------------------------------------------------------ state
const saved = (() => {
  try { return JSON.parse(localStorage.getItem(STORE) || '{}'); } catch { return {}; }
})();
// (a link may name an area and an NM: #tab=nms&nmzone=100&nm=Jaggedy-Eared Jack)
const linked = new URLSearchParams(location.hash.slice(1));

export const S = {
  cat: null, loading: false,
  sheet: null, // the world map shown: 'main' (Vana'diel), 'east' (Aht Urhgan), null: where you are
  region: saved.region || "San d'Oria",
  zone: linked.get('nmzone') ? Number(linked.get('nmzone')) : (saved.zone ?? null),
  linkedNm: linked.get('nm') || null,
  map: 0,
  sel: null,
  q: '',
  kinds: new Set(saved.kinds || []),
  exps: new Set(saved.exps || []), // expansion ids shown (at first: those that are on)
  areas: {}, // zone -> /api/nms/area answer
  checklist: {}, // NM key -> entry (/api/nms/checklist, kept by the program)
  deaths: {}, // NM key -> how many times it killed your character (/api/nms/checklist, from the NM log)
  historyStamp: null, // the kill / drop history's stamp (/api/nms/events): a change reads the checklist again
  done: ['all', 'todo', 'beaten'].includes(saved.done) ? saved.done : 'all',
  // each table's sorted column, null: its own order (nm-sort.js)
  sort: Object.fromEntries(own.SORTS.map((table) => [table, savedSort(saved.sort?.[table])])),
  lists: null, // HP, behaviour and drops for the wide lists (askLists)
  now: null, // the number button that is on (nms-own.js numbers), for this visit only
  side: saved.side === 'map' ? 'map' : 'list', // the left panel: the list of areas or the world map
  sizes: savedSizes(saved.sizes), // the panels' sizes you dragged, as shares of the board (boardSizes)
  flipped: new Set(), // regions of that list you opened or closed by hand (nm-areas.js isOpen)
  checkError: '',
  events: [], // the NM log, oldest first (/api/nms/events)
  newEvents: new Set(), // keys of events that came since the last drawing (they flash once)
  logKind: Object.hasOwn(own.LOG_KINDS, saved.logKind) ? saved.logKind : 'all',
  clockOff: 0, // the monitor's clock minus this browser's, in seconds
  players: [], // you (/api/world, from app.js): zone and, when placed, map, c and grid
  ...own.ownState(saved),
};

// where you are: app.js hands over /api/world's players at each refresh, each with its zone and, when the game's maps
// place it, "map" (the floor), "c" ([px, py] on the 512 picture) and "grid" ("G-8")
export function setNmPlayers(list) {
  S.players = Array.isArray(list) ? list : [];
  openYourArea();
}

// the first time the page knows the NM list and where you are, the NMs tab opens your area on your floor (as the You
// button does), unless a link named an area or you picked one already on this visit
async function openYourArea() {
  if (S.youOpened || !S.cat || !S.players.length) return;
  S.youOpened = true;
  if (linked.get('nmzone') || S.picked) return;
  const p = S.players[0];
  if (S.cat.maps_ok) await area(p.zone).catch(() => null);
  if (S.picked) return;
  pickZone(p.zone);
  S.picked = false; // (this one was not your pick)
  if (p.map != null && p.map !== S.map) {
    S.map = p.map;
    drawAll();
  }
}

// The players standing on map `map` of area `zone` with a spot to draw. DOM-free (tested).
export function playersOn(players, zone, map) {
  return (players || []).filter((p) => p.zone === zone && p.map === map && Array.isArray(p.c));
}

// What the "You" button says: "You: <area> G-8", or "<name>: ..." when more than one player is on. DOM-free (tested).
export function youText(p, many, area, now) {
  if (p.seen != null) return `Last seen: ${area}${p.grid ? ` ${p.grid}` : ''}, ${agoText(p.seen, now)}`;
  return `${many ? p.name : 'You'}: ${area}${p.grid ? ` ${p.grid}` : ''}`;
}

export function store() {
  try {
    localStorage.setItem(STORE, JSON.stringify({ region: S.region, zone: S.zone, kinds: [...S.kinds], exps: [...S.exps], done: S.done, logKind: S.logKind, ...own.ownSaved(), sort: S.sort, side: S.side, sizes: S.sizes }));
  } catch { /* storage blocked: keep it for this visit only */ }
  window.dispatchEvent(new Event('wm-nm-filters')); // (the World map's "NMs here" counts with them: atlas-link.js)
}

export const zoneName = (z) => S.cat?.zones[String(z)]?.name || areaEn(z); // (an area without NMs: the game client's name)
export const zoneHtml = (z) => dual(zoneName(z), areaJa(z)); // both languages, the chosen one first
export const regionOf = (z) => nmRegion(z, S.cat?.zones[String(z)]?.name);
// the filters a new browser starts with: the releases that are on, and every way to spawn out in the world
const usualExps = () => new Set(S.cat.expansions.filter((e) => e.on).map((e) => e.id));
const usualKinds = () => new Set(S.cat.open_world);

export const entryOf = (n) => S.checklist[n.key] || null;
export const lostTo = (n) => isLost(entryOf(n), S.deaths[n.key]);
// the mark of what you did with an NM: beaten (green), one that killed you and you never beat (red), else none
export const markOf = (n) => (isBeaten(entryOf(n)) ? 'beaten' : lostTo(n) ? 'lost' : '');
// class names in one text: the empty ones left out, each once
const names = (...list) => [...new Set(list.filter(Boolean).flatMap((c) => c.split(' ')))].join(' ');
export const nameCell = (n, under = '', span = 1) => `<td class="nm-name"${span > 1 ? ` colspan="${span}"` : ''}>${esc(n.name)}${tallyHtml(entryOf(n), S.deaths[n.key])}${under}</td>`;
export const doneBox = (n) => `<input type="checkbox" class="done-box" data-key="${esc(n.key)}"${isBeaten(entryOf(n)) ? ' checked' : ''} `
  + `aria-label="${esc(n.name)} beaten" title="${isBeaten(entryOf(n)) ? 'Beaten: untick to clear it (kills and drops)' : 'Tick when you have beaten it'}">`;

// what each sortable column sorts an NM by; more: what only that table knows (where: its grid squares, the area's
// table; the rest is nms-own.js's)
export function sortValue(n, key, more = {}) {
  switch (key) {
    case 'done': return isBeaten(entryOf(n)) ? 1 : 0;
    case 'name': return n.name;
    case 'lvl': return n.lvl?.[0] != null ? [n.lvl[0], n.lvl[1]] : null;
    case 'area': return order(zoneName(n.zone), areaJa(n.zone))[0]; // (the name shown first)
    case 'how': return KIND_LABEL[n.kind];
    case 'fam': return famText(n);
    case 'job': return jobText(n);
    case 'hp': return S.lists?.nms[n.i]?.hp;
    case 'acts': return actsText(S.lists?.nms[n.i]?.behave);
    case 'loot': return S.lists?.items[S.lists.nms[n.i]?.drops?.[0]?.[0]]?.name;
    case 'ph': return phText(n, true);
    case 'where': return more.where?.join(', ');
    default: return own.sortValue(n, key, more);
  }
}

// ------------------------------------------------------------------ the columns only a wide list has
// Which of them a list shows goes by its own width (nms.css); S.lists: HP, behaviour and drops (/api/nms/lists)
const ACTS = { aggressive: 'Aggressive', links: 'Links', true_detection: 'True sight and sound' };
const actsText = (list) => (list || []).map((b) => ACTS[b] || b).join(', ');
const famText = (n) => (n.species ? n.species[0].toUpperCase() + n.species.slice(1).replace(/_/g, ' ') : '');
const jobText = (n) => [...new Set(n.jobs || [])].map((j) => j.toUpperCase()).join(' / ');

export const INFO_HEADS = '<th data-sort="fam" class="x-fam">Family</th><th data-sort="job" class="x-job" title="Main job / support job">Job</th>'
  + '<th data-sort="hp" class="x-hp num" title="Empty: the game works it out from its level and family">HP</th><th data-sort="acts" class="x-acts">Behaviour</th>';
export const LOOT_HEADS = '<th data-sort="how" class="x-how">How it spawns</th><th data-sort="loot" class="x-loot" '
  + 'title="Equipment and Rare items first, the rarest of them first; other drops are grey">Drops</th>';

export function infoCells(n) {
  const d = S.lists?.nms[n.i];
  const acts = actsText(d?.behave);
  return `<td class="x-fam">${esc(famText(n))}</td><td class="x-job">${esc(jobText(n))}</td>`
    + `<td class="x-hp num">${d?.hp ? fmt(d.hp) : ''}</td><td class="x-acts" title="${esc(acts)}">${esc(acts)}</td>`;
}
export function lootCells(n) {
  const kind = KIND_LABEL[n.kind];
  const how = own.howText(n).replace(new RegExp(`^${kind}: `, 'i'), ''); // (the kind is said once)
  const drops = (S.lists?.nms[n.i]?.drops || []).map((dr) => {
    const it = S.lists.items[dr[0]];
    const key = `${n.i}:${dr[0]}`; // (the same item has another chance from another NM)
    CARD_ITEMS[key] ||= { ...it, ...own.listChance(dr) };
    return `<span class="lt${it.key ? '' : ' muted'}" data-item="${esc(key)}">${itemIcon(it)}${esc(it.name)}</span>`;
  });
  return `<td class="x-how" title="${esc(how)}"><div><span class="muted">${esc(kind)}${how ? ':' : ''}</span> ${esc(how)}</div></td>`
    + `<td class="x-loot"><div>${drops.join(' ')}</div></td>`;
}

// saves one NM's checklist entry: shown at once, put back if the save fails
async function markNm(key, action, slug) {
  const before = S.checklist[key];
  const body = nextEntry(before, action, slug);
  if (body.kills > 0) S.checklist[key] = { ...before, ...body };
  else delete S.checklist[key];
  drawAll();
  try {
    const res = await fetch('/api/nms/checklist', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-World-Monitor': 'checklist' },
      body: JSON.stringify({ key, ...body }),
    });
    const out = await res.json();
    if (!res.ok) throw new Error(out.error || `HTTP ${res.status}`);
    if (out.entry) S.checklist[key] = out.entry; else delete S.checklist[key];
    S.checkError = '';
  } catch (e) {
    if (before) S.checklist[key] = before; else delete S.checklist[key];
    S.checkError = `Checklist not saved: ${e.message}`;
  }
  drawAll();
}

export async function area(zone) {
  if (!S.areas[zone]) {
    const res = await fetch(`/api/nms/area?zone=${zone}`);
    S.areas[zone] = await res.json();
  }
  return S.areas[zone];
}

// ------------------------------------------------------------------ the row on top
// puts html into el when it changed; the button you were on keeps the keyboard's focus
function fill(el, html) {
  if (el.dataset.drawn === html) return;
  const at = el.contains(document.activeElement) ? Object.entries(document.activeElement.dataset)[0] : null;
  el.innerHTML = html;
  el.dataset.drawn = html;
  if (at) [...el.querySelectorAll('button')].find((b) => b.dataset[at[0]] === at[1])?.focus({ preventScroll: true });
}

// The number buttons (nms-own.js numbers): how many NMs are up, seen lately ...; a click shows only those, a second one
// all of them again. list: the NMs the filters and the checklist show.
function drawNumbers(list) {
  fill($('#nm-nums'), own.numbers(list).map(({ key, label, n, title }) =>
    `<button type="button" class="nm-num c-${key}${S.now === key ? ' on' : ''}" data-now="${key}" aria-pressed="${S.now === key}" title="${esc(title)}. ${S.now === key ? 'Click to show all again' : 'Click to show only these'}">`
    + `<b>${fmt(n)}</b> <span>${esc(label)}</span></button>`).join(''));
}

// the checklist's buttons, with their numbers; list: the NMs the filters show
function drawDone(list) {
  const beaten = beatenCount(list, S.checklist);
  const kills = list.reduce((sum, n) => sum + (entryOf(n)?.kills || 0), 0);
  const parts = { all: ['All', list.length, 'Every NM of your filters'], todo: ['To do', list.length - beaten, 'The ones you have not beaten yet'],
    beaten: ['Beaten', beaten, `The ones on your checklist, beaten ${fmt(kills)} time${kills === 1 ? '' : 's'} in all`] };
  fill($('#nm-done'), Object.entries(parts).map(([k, [label, n, title]]) =>
    `<button type="button" data-done="${k}" class="${S.done === k ? 'on' : ''}" aria-pressed="${S.done === k}" title="${title}">${label} <span class="muted">${fmt(n)}</span></button>`).join(''));
  const msg = $('#nm-check-msg');
  msg.textContent = S.checkError;
  msg.hidden = !S.checkError;
}

// What the Filters button says: how many releases and ways to spawn are on; marked when that is not the usual choice, so
// hidden filters never hide NMs without a word. list: the NMs the filters show.
function drawFilters(list) {
  const exps = S.cat.expansions.filter((e) => S.exps.has(e.id)).length;
  const kinds = S.cat.kinds.filter((k) => S.kinds.has(k)).length;
  const same = (a, b) => a.size === b.size && [...a].every((x) => b.has(x));
  const usual = same(S.exps, usualExps()) && same(S.kinds, usualKinds());
  const none = !exps || !kinds;
  const b = $('#nm-filter');
  b.classList.toggle('changed', !usual);
  b.classList.toggle('none', none);
  b.title = `Which releases and which ways to spawn are shown${usual ? '' : '. Not the usual choice'}`;
  $('#nm-filter-sum').innerHTML = `${exps}/${S.cat.expansions.length}<span class="long"> releases</span> &middot; ${kinds}/${S.cat.kinds.length}<span class="long"> ways to spawn</span>`;
  $('#nm-pop-sum').innerHTML = none ? '<b class="s-soon">Nothing is picked, so no NM is shown.</b>' : `${fmt(list.length)} NMs shown`;
  $('#nm-usual').disabled = usual;
}

// opens or closes the filters; toButton: the keyboard's focus goes back to the button
function showFilters(open, toButton = false) {
  $('#nm-pop').hidden = !open;
  $('#nm-filter').setAttribute('aria-expanded', String(open));
  if (toButton) $('#nm-filter').focus();
}

function drawKinds() {
  const counts = {};
  for (const n of S.cat.nms) if (S.exps.has(n.exp)) counts[n.kind] = (counts[n.kind] || 0) + 1;
  fill($('#nm-kinds'), S.cat.kinds.map((k) =>
    `<button type="button" data-kind="${k}" class="${S.kinds.has(k) ? 'on' : ''}" aria-pressed="${S.kinds.has(k)}" title="${esc(KIND_HELP[k])}">${esc(KIND_LABEL[k])} <span class="muted">${fmt(counts[k] || 0)}</span></button>`).join(''));
}

// ------------------------------------------------------------------ expansions: the game's own Japanese logos
const expOf = (id) => S.cat.expansions.find((e) => e.id === id);
// When an NM came: a version update checked for this NM (n.added) over its expansion's release date.
export function addedWhen(n, exp) {
  if (n.added) return { date: n.added.date, update: n.added.update, source: n.added.source };
  return exp ? { date: exp.date, update: null, source: null } : null;
}
const expLogo = (e, cls) => (e.logo
  ? `<img class="${cls}" src="/api/logo?exp=${e.id}&lang=${lang()}" alt="${esc(order(e.en, e.ja)[0])}" title="${esc(dualText(e.en, e.ja))}">`
  : `<span class="${cls} exp-text" title="${esc(dualText(e.en, e.ja))}">${esc(order(e.en, e.ja)[0])}</span>`);

function drawExps() {
  const counts = {};
  for (const n of S.cat.nms) if (S.kinds.has(n.kind)) counts[n.exp] = (counts[n.exp] || 0) + 1;
  fill($('#nm-exps'), S.cat.expansions.map((e) => {
    const off = own.expOff(e); // (a release that is switched off: words for its title and its count)
    return `<button type="button" data-exp="${e.id}" class="exp-chip${S.exps.has(e.id) ? ' on' : ''}" aria-pressed="${S.exps.has(e.id)}" title="${esc(dualText(e.en, e.ja))}, ${esc(e.date)}${off.title}">`
      + `${expLogo(e, 'exp-logo')}<span class="exp-count">${fmt(counts[e.id] || 0)}${off.html}</span></button>`;
  }).join(''));
}

// ------------------------------------------------------------------ the world: a bubble per region

function drawWorld(list) {
  const byRegion = {};
  for (const n of list) {
    const r = regionOf(n.zone);
    const t = byRegion[r] || (byRegion[r] = { nms: 0 });
    t.nms += 1;
  }
  const live = own.worldMarks(list); // (what this program draws on each bubble besides, or null)
  // two maps: Vana'diel, and Aht Urhgan's (east of Mindartia, the game's Near East map)
  // behind the button at its east edge; S.sheet is the one picked (null: the one where you are)
  const youRegions = new Set(S.players.map((p) => regionOf(p.zone)));
  const east = sheetFor(S.sheet, youRegions) === 'east';
  const real = (east ? S.cat.east_file : S.cat.world_file) != null;
  const size = real ? 512 : 360;
  const most = Math.max(1, ...Object.values(byRegion).map((t) => t.nms));
  const svg = document.createElementNS(SVG, 'svg');
  svg.setAttribute('viewBox', real ? '0 0 512 512' : '0 0 360 244');
  svg.setAttribute('class', `mapsvg nm-worldsvg${real ? ' real' : ''}${east ? ' east' : ''}`);
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', east ? 'NMs by region of Aht Urhgan' : "NMs by region of Vana'diel");
  let html = real
    ? `<image href="${mapUrl(east ? S.cat.east_file : S.cat.world_file, false)}" x="0" y="0" width="512" height="512"/>`
    : '<rect x="0" y="0" width="360" height="244" class="w-sea"/>'
      + (east ? '<text x="356" y="236" class="w-note" text-anchor="end">Aht Urhgan (Near East), sketch</text>' : '');
  const k = real ? 1.35 : 1; // (bubbles and words a little larger on the bigger map)
  // each nation's lands tinted in its colour, and its regions' bubbles in it (areas.js)
  if (!east) html += landsSvg(real ? WORLD_POS : POS, real ? 34 : 22);
  const legend = $('#nm-nations');
  if (!legend.childElementCount) legend.innerHTML = nationLegend();
  legend.classList.toggle('real-map', real);
  const places = east ? Object.entries(real ? EAST_POS : EAST_SKETCH)
    : real ? Object.entries(WORLD_POS).filter(([r]) => !EXTRA_POS[r] || byRegion[r]) : Object.entries(POS);
  if (!real && !east) for (const [region, at] of Object.entries(EXTRA_POS)) if (byRegion[region]) places.push([region, at]);
  places.sort((a, b) => isCapital(b[0]) - isCapital(a[0])); // (cities first, under the other bubbles)
  let names = ''; // the names, drawn after every mark so that no bubble or crest hides one
  let rings = ''; // the picked region's ring and your region's, drawn over every bubble
  for (const [region, [x, y]] of places) {
    const t = byRegion[region] || { nms: 0 };
    // a nation's city is a crest in its colour, named after its nation
    const capital = isCapital(region);
    const r = Math.max(capital ? 7 : 0, t.nms ? 4 + 10 * Math.sqrt(t.nms / most) : 2.5) * k;
    const sel = region === S.region ? ' sel' : '';
    const land = landOf(region);
    const more = live?.region(region, { x, y, r, k }) || {};
    html += `<g class="w-region ${landClass(region)}${capital ? ' capital' : ''}${sel}${t.nms ? '' : ' empty'}" data-region="${esc(region)}" tabindex="0" role="button" aria-label="${esc(region)}: ${t.nms} NMs${more.aria ?? ''}">`
      + `<title>${esc(dualText(region, regionJa(region)))}${land ? ` (${esc(NATION_TITLE[land])})` : ''}: ${t.nms} NMs${more.title ?? ''}</title>`
      + (capital ? `<path d="${shieldPath(x, y - 0.12 * r, r)}" class="w-bubble"/>` : `<circle cx="${x}" cy="${y}" r="${r.toFixed(1)}" class="w-bubble"/>`)
      + (more.ring ?? '');
    if (t.nms) {
      const bt = bubbleText(more.count ?? String(t.nms), r, real ? 9.5 : 7);
      html += `<text x="${x}" y="${(y + (capital ? 0.25 * r : 0) + bt.font * 0.35).toFixed(1)}" class="w-count" style="font-size: ${bt.font}px">${bt.text}</text>`;
    }
    html += more.over ?? '';
    // (names near the edges are anchored inwards, so they are never cut off)
    const edge = x < size * 0.14 ? 'start' : x > size * 0.86 ? 'end' : 'middle';
    const [tx, ty, anchor] = (real && nameAt(region, x, y, r, k))
      || [edge === 'start' ? Math.max(2, x - r) : edge === 'end' ? Math.min(size - 2, x + r) : x, y + r * (capital ? 1.1 : 1) + 8 * k, edge];
    const label = real ? regionLabel(region, SHORT[region]) : region;
    names += `<text x="${tx.toFixed(1)}" y="${ty.toFixed(1)}" class="w-name${capital ? ' w-nation' : ''}${sel}" text-anchor="${anchor}">${esc(label)}</text>`;
    html += '</g>';
    // the region the small maps below belong to: a bold ring round its bubble; and where you are: a gold dashed ring
    // further out with "you" over it
    const out = r + (capital ? 0.25 * r : 0);
    if (sel) {
      const rs = (out + 5 * k).toFixed(1);
      rings += `<circle cx="${x}" cy="${y}" r="${rs}" class="w-sel-halo"/><circle cx="${x}" cy="${y}" r="${rs}" class="w-sel-ring"/>`;
    }
    if (youRegions.has(region)) {
      // (a gold tag at the ring's upper right: region names sit under the bubbles)
      const ry = out + 9 * k;
      const away = S.players[0]?.seen != null; // logged out: "LAST", the ring still
      const w = (away ? 27 : 22) * k;
      const h = 10 * k;
      const tx = x + ry * 0.72;
      const ty = y - ry * 0.72;
      rings += `<g class="${away ? 'w-away' : ''}"><circle cx="${x}" cy="${y}" r="${ry.toFixed(1)}" class="w-you-halo"/><circle cx="${x}" cy="${y}" r="${ry.toFixed(1)}" class="w-you"/>`
        + `<rect x="${(tx - w / 2).toFixed(1)}" y="${(ty - h / 2).toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}" rx="${(h / 2).toFixed(1)}" class="w-you-pill"/>`
        + `<text x="${tx.toFixed(1)}" y="${(ty + h * 0.3).toFixed(1)}" class="w-you-tag" style="font-size: ${(7 * k).toFixed(1)}px">${away ? 'LAST' : 'YOU'}</text>${away ? '<title>Where you were when you logged out</title>' : ''}</g>`;
    }
  }
  html += `<g class="w-rings" aria-hidden="true">${rings}</g><g class="w-names" aria-hidden="true">${names}</g>`;
  // the button to the other map, with its NMs: Aht Urhgan's on the main map, the rest on its
  const there = Object.entries(byRegion).filter(([r]) => isEast(r) !== east);
  const thereNms = there.reduce((n, [, t]) => n + t.nms, 0);
  html += sheetButton(east ? 'main' : 'east', { real, w: size, h: real ? 512 : 244,
    note: thereNms ? `${fmt(thereNms)} NMs${live?.note(there.map(([r]) => r)) ?? ''}` : '',
    you: there.some(([r]) => youRegions.has(r)) });
  svg.innerHTML = html;
  bindSheetButtons(svg, (to) => { S.sheet = to; drawAll(); });
  $('#nm-worldmap').replaceChildren(svg);
  live?.drawn(svg);
}

function drawLog() {
  const el = $('#nm-log');
  if (!el) return;
  const counts = { ...Object.fromEntries(Object.keys(own.LOG_KINDS).map((k) => [k, 0])), all: S.events.length };
  for (const ev of S.events) counts[ev.e] = (counts[ev.e] || 0) + 1;
  $('#nm-log-kinds').innerHTML = Object.entries(own.LOG_KINDS).map(([k, label]) =>
    `<button data-log="${k}" class="${S.logKind === k ? 'on' : ''}" aria-pressed="${S.logKind === k}">${label} <span class="muted">${fmt(counts[k])}</span></button>`).join('');
  const keep = (ev) => S.logKind === 'all' || ev.e === S.logKind;
  const pops = own.popsOf(S.events);
  const list = S.events.filter(keep).slice(-150).reverse();
  if (!list.length) {
    el.innerHTML = `<li class="nm-log-empty">${esc(own.logEmpty(S.events.length > 0))}</li>`;
    return;
  }
  const now = Date.now() / 1000 + S.clockOff;
  el.innerHTML = list.map((ev) => {
    const v = eventView(ev, ev.i != null ? S.cat?.nms[ev.i] : null, pops?.get(ev));
    const fresh = S.newEvents.has(eventKey(ev));
    const when = new Date(ev.t * 1000);
    const name = ev.i != null
      ? `<button class="ev-nm" data-zone="${ev.zone}" data-i="${ev.i}" title="Show ${esc(ev.name)} on its map">${esc(ev.name)}</button>`
      : `<span class="ev-nm">${esc(ev.name)}</span>`;
    return `<li class="ev ${v.cls}${fresh ? ' fresh' : ''}">`
      + `<time datetime="${when.toISOString()}" title="${esc(when.toLocaleString())}">${esc(when.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' }))}</time>`
      + `<span class="ev-badge">${v.label}</span>${name}<span class="ev-area">${zoneHtml(ev.zone)}</span>`
      + `<span class="ev-text">${esc(v.text)}</span><span class="ev-ago">${clock(Math.max(0, now - ev.t))} ago</span></li>`;
  }).join('');
  S.newEvents.clear();
}

// ------------------------------------------------------------------ the region: one card per area, with its map
// the dots of an area's small map, but for an NM whose own mark stands elsewhere (nms-own.js moved)
function dotsSvg(a, list, size) {
  const m = a.maps.find((mm) => mm.map === (a.maps[0]?.map ?? 0));
  if (!m) return '';
  const keep = new Set(list.map((n) => n.i));
  let html = '';
  for (const sp of a.spawns) {
    if (sp.map !== m.map || !keep.has(sp.i) || own.moved(sp.i)) continue;
    html += `<circle cx="${sp.c[0]}" cy="${sp.c[1]}" r="${size}" class="${names('dot', own.spotClass(S.cat.nms[sp.i]))}"/>`;
  }
  return html;
}

// The left panel: the list of areas (nm-areas.js) or the world map with the picked region's area maps; while a name is
// searched for, the NMs found in the place of the list or of those maps.
async function drawSide(list) {
  const map = S.side === 'map';
  const q = S.q.trim();
  fill($('#nm-side'), [['list', 'List', 'The areas by region'], ['map', 'Map', "The world map, and each area's own map"]].map(([k, label, title]) =>
    `<button type="button" data-side="${k}" class="${S.side === k ? 'on' : ''}" aria-pressed="${S.side === k}" title="${title}">${label}</button>`).join(''));
  $('#nm-side-title').textContent = q ? 'Found' : 'Areas';
  $('#nm-side-count').textContent = fmt(q ? list.length : new Set(list.map((n) => n.zone)).size);
  for (const id of ['#nm-worldmap', '#nm-nations']) $(id).hidden = !map;
  $('#nm-region-title').hidden = !map || !!q;
  if (map) drawWorld(list);
  if (q) drawFound(list);
  else if (map) await drawRegion(list);
  else drawList(list);
}

const NOTHING = '<p class="empty">No NM fits what you picked.<br><button type="button" class="nm-btn" data-act="all">Show all</button></p>';

function drawFound(list) {
  const el = $('#nm-areas');
  el.className = 'nm-found';
  const found = sortRows(list, S.sort.found, sortValue); // (sorted before the cut at 300)
  const rows = found.slice(0, 300).map((n) => `<tr data-zone="${n.zone}" data-i="${n.i}" class="${names(n.i === S.sel && 'sel', markOf(n))}">`
    + `<td class="done">${doneBox(n)}</td>${nameCell(n, `<small title="${esc(dualText(zoneName(n.zone), areaJa(n.zone)))}">${esc(shortName(n.zone))}${own.stateNote(n)}</small>`, 2)}`
    + `<td class="num">${levelText(n.lvl)}</td>${infoCells(n)}${lootCells(n)}</tr>`).join('');
  fill(el, list.length ? '<table class="grid"><thead><tr><th class="done" data-sort="done" title="Beaten (tick to mark)">&#10003;</th>'
    + '<th data-sort="name">NM</th><th data-sort="area">Area</th><th class="num" data-sort="lvl">Lv</th>'
    + `${INFO_HEADS}${LOOT_HEADS}</tr></thead>`
    + `<tbody>${rows}</tbody></table>${list.length > 300 ? '<p class="empty">Only the first 300 are shown.</p>' : ''}` : NOTHING);
  markHeads(el, S.sort.found);
}

const shortName = (z) => order(zoneName(z), areaJa(z))[0]; // (narrow places: the chosen language only)
const upCount = (list) => own.upCount(list);

function drawList(list) {
  const el = $('#nm-areas');
  el.className = 'nm-arealist';
  const groups = areaGroups(list, { regionOf, landOf, upCount,
    inOrder: (ids) => areaOrder(ids, (z) => S.cat.zones[String(z)], zoneName, regionOf) });
  fill(el, areaListHtml(groups, {
    open: (region) => isOpen(region, S.region, S.flipped, !!S.now),
    zone: S.zone,
    you: new Map(S.players.map((p) => [p.zone, p.seen != null ? 'last' : true])),
    regionName: (r) => order(r, regionJa(r))[0],
    regionTitle: (r) => dualText(r, regionJa(r)),
    zoneName: shortName,
    zoneTitle: (z) => dualText(zoneName(z), areaJa(z)),
    landClass,
    beaten: (nms) => beatenCount(nms, S.checklist),
  }) || NOTHING);
  if (S.listed === S.zone) return;
  S.listed = S.zone; // another area was picked: its row into view, by the list's own scrolling only
  const row = el.querySelector('.nl-zone.sel');
  if (!row) return;
  const box = el.closest('.scroll');
  const [a, b] = [row.getBoundingClientRect(), box.getBoundingClientRect()];
  if (a.top < b.top || a.bottom > b.bottom) box.scrollTop += a.top - b.top - (b.height - a.height) / 2;
}

// the picked region's areas, each with its small map
async function drawRegion(list) {
  const el = $('#nm-areas');
  $('#nm-region-title').innerHTML = dual(S.region, regionJa(S.region));
  el.className = 'nm-cards';
  const zones = {};
  for (const n of list) if (regionOf(n.zone) === S.region) (zones[n.zone] = zones[n.zone] || []).push(n);
  const ids = areaOrder(Object.keys(zones).map(Number), (z) => S.cat.zones[String(z)], zoneName, regionOf);
  if (!ids.length) { fill(el, NOTHING); return; }
  // (every area's spawn data first, so the cards are drawn once, pictures and all: no flicker at each refresh)
  if (S.cat.maps_ok) await Promise.all(ids.filter((z) => S.cat.zones[String(z)]?.maps).map((z) => area(z).catch(() => null)));
  const html = ids.map((z) => {
    const beaten = beatenCount(zones[z], S.checklist);
    const a = S.areas[z];
    const m = a?.maps?.[0];
    // you are in this area: "you" on its card, and a gold mark on its small map when you are on that floor
    const you = S.players.some((p) => p.zone === z);
    const youDots = m ? playersOn(S.players, z, m.map).map((p) => `<circle cx="${p.c[0]}" cy="${p.c[1]}" r="16" class="you-dot${p.seen ? ' away' : ''}"/>`).join('') : '';
    const away = you && S.players[0].seen != null; // logged out: the area you were in last
    const thumb = S.cat.maps_ok && m
      ? `<img src="${mapUrl(m.file, true)}" alt="" loading="lazy"><svg viewBox="0 0 512 512" aria-hidden="true">${dotsSvg(a, zones[z], 9)}${youDots}</svg>`
      : '<span class="muted">no map</span>';
    return `<button type="button" class="nm-card${z === S.zone ? ' sel' : ''}${you ? ' you-here' : ''}" data-zone="${z}" title="${esc(dualText(zoneName(z), areaJa(z)))}">
      <div class="nm-thumb">${thumb}</div>
      <span class="nm-card-name">${you ? (away ? '<span class="you away" title="You were here when you logged out">you</span> ' : '<span class="you" title="You are here">you</span> ') : ''}${esc(shortName(z))}</span>
      <span class="nm-card-note">${zones[z].length} NM${zones[z].length === 1 ? '' : 's'}${upCount(zones[z]) ? `, <b class="s-up">${fmt(upCount(zones[z]))} up</b>` : ''}</span>
      ${beaten ? `<span class="nm-card-done${beaten === zones[z].length ? ' all' : ''}">&#10003; ${beaten}/${zones[z].length} beaten</span>` : ''}</button>`;
  }).join('');
  fill(el, html); // (unchanged cards are left alone, pictures and all)
  own.cardsDrawn(el, zones);
}

// ------------------------------------------------------------------ the area: its map and its NMs
// the area map's zoom (map-zoom.js), back to the whole map when another picture is shown; mapPaint draws
// the marks again for the current view
const VIEW = { file: null, ...homeView() };
const PAINTED = homeView(); // the view the marks were last drawn for
let mapPaint = null;
let paintAsked = false;
let sliding = false;
// while a drag goes on, the picture and the drawn marks only slide (no names placed again at every move,
// which made them jump about); the drag's end draws them again
function setView(v, moving = false) {
  Object.assign(VIEW, v);
  sliding = moving && VIEW.z === PAINTED.z;
  if (paintAsked) return;
  paintAsked = true;
  requestAnimationFrame(() => {
    paintAsked = false;
    const box = $('#nm-map .nm-mapbox');
    if (sliding && box) {
      box.querySelector('img').style.transform = pictureTransform(VIEW);
      box.querySelector('svg').style.transform = `translate(${((VIEW.x - PAINTED.x) / 512) * 100}%, ${((VIEW.y - PAINTED.y) / 512) * 100}%)`;
    } else {
      mapPaint?.();
    }
  });
}

// a map picture's address: the one the game shows (an HD pack's when one has it), small for the cards; map_v changes
// with the packs, so the browser does not keep showing an older picture
export const mapUrl = (file, small, v = S.cat?.map_v) => `/api/map?file=${file}${small ? '&size=512' : ''}&v=${encodeURIComponent(v ?? 'game')}`;

async function drawArea(list) {
  const z = S.zone;
  if (z == null) {
    $('#nm-area-title').textContent = 'Pick an area';
    $('#nm-to-map').hidden = true;
    $('#nm-map').innerHTML = '<p class="empty">Pick an area (or an NM found by name) to see its map and NMs.</p>';
    $('#nm-floors').innerHTML = '';
    $('#nm-table tbody').innerHTML = '';
    $('#nm-count').textContent = '';
    drawDetail();
    return;
  }
  // an NM picked from the NM log or by name is shown even when the filters hide it
  const picked = S.sel != null ? S.cat.nms[S.sel] : null;
  const keepPicked = picked && picked.zone === z && !list.includes(picked) ? [picked] : [];
  const here = list.filter((n) => n.zone === z).concat(keepPicked).sort((a, b) => own.rank(a) - own.rank(b) || (a.lvl?.[0] ?? 999) - (b.lvl?.[0] ?? 999) || a.name.localeCompare(b.name));
  $('#nm-to-map').hidden = false;
  $('#nm-area-title').innerHTML = zoneHtml(z);
  $('#nm-count').textContent = `${here.length}`;
  const a = S.cat.maps_ok ? await area(z) : { maps: [], spawns: [] };
  if (a.zone !== z && S.cat.maps_ok) return;
  if (!a.maps.some((m) => m.map === S.map)) S.map = a.maps[0]?.map ?? 0;
  $('#nm-floors').innerHTML = a.maps.length > 1
    ? a.maps.map((m, k) => `<button type="button" data-map="${m.map}" class="${m.map === S.map ? 'on' : ''}">Map ${esc(m.label ?? String(k + 1))}`
      + `${S.players.some((p) => p.zone === z && p.map === m.map) ? (S.players[0].seen ? ' <span class="you away" title="You were on this map when you logged out">last seen</span>' : ' <span class="you" title="You are on this map">you</span>') : ''}</button>`).join('') : '';

  const spawnsOf = {};
  for (const sp of a.spawns) (spawnsOf[sp.i] = spawnsOf[sp.i] || []).push(sp);

  // the table
  const gridsOf = (i) => [...new Set((spawnsOf[i] || []).map((sp) => sp.grid).filter(Boolean))];
  const rows = sortRows(here, S.sort.area, (n, key) => sortValue(n, key, { where: gridsOf(n.i) }));
  markHeads($('#nm-table'), S.sort.area);
  // (a column nobody here has anything for is left out)
  const has = { ph: (n) => n.ph?.length, hp: (n) => S.lists?.nms[n.i]?.hp, acts: (n) => S.lists?.nms[n.i]?.behave, loot: (n) => S.lists?.nms[n.i]?.drops };
  for (const [k, of] of Object.entries(has)) $('#nm-table').classList.toggle(`no-${k}`, !here.some(of));
  $('#nm-table tbody').innerHTML = rows.map((n) => {
    const where = gridsOf(n.i);
    const ph = phText(n, true); // (in a column of its own where there is room, else under the name: nms.css)
    return `<tr data-i="${n.i}" class="${names(n.i === S.sel && 'sel', markOf(n))}"><td class="done">${doneBox(n)}</td>`
      + `${nameCell(n, ph ? `<small class="ph-under" title="${esc(phText(n))}">placeholder: ${esc(ph)}</small>` : '')}<td class="num">${levelText(n.lvl)}</td>${infoCells(n)}`
      + `<td class="ph" title="${esc(phText(n))}">${esc(ph)}</td>${own.stateCell(n)}`
      + `<td class="where" title="${esc(where.join(', '))}">${esc(where.slice(0, 2).join(', '))}${where.length > 2 ? '...' : ''}</td><td class="how" title="${esc(KIND_HELP[n.kind])}">${esc(KIND_LABEL[n.kind])}</td>${lootCells(n)}</tr>`;
  }).join('') || `<tr class="none"><td colspan="${$('#nm-table').querySelectorAll('thead th').length}" class="empty">${S.cat.nms.some((n) => n.zone === z)
    ? 'No NM here fits what you picked.<br><button type="button" class="nm-btn" data-act="here">Show all NMs here</button>' : 'This area has no NMs.'}</td></tr>`;

  // the map
  const m = a.maps.find((mm) => mm.map === S.map);
  if (!m) {
    $('#nm-map').innerHTML = `<p class="empty">${S.cat.maps_ok ? 'The game has no map of this area.' : own.NO_MAPS}</p>`;
  } else {
    const keep = new Set(here.map((n) => n.i));
    const shown = a.spawns.filter((sp) => sp.map === m.map && keep.has(sp.i));
    // (the selected NM's name is placed first, so it keeps the best spot)
    shown.sort((p, q) => (q.i === S.sel) - (p.i === S.sel));
    const labelOf = (i) => `${isBeaten(entryOf(S.cat.nms[i])) ? '✓ ' : ''}${lostTo(S.cat.nms[i]) ? '✗ ' : ''}${S.cat.nms[i].name}`;
    const yous = playersOn(S.players, z, m.map);
    const youName = (p) => (p.seen ? `Last seen ${agoText(p.seen)}` : S.players.length > 1 ? p.name : 'You');
    // where each NM's dot and name stand ([{ sp, c, live }]), and the marks besides them (more(P): [{ x, y, text, draw }],
    // named in one go with the NMs, so that no name covers another)
    const { spots, more } = own.areaMarks(shown, here, spawnsOf, m);
    if (VIEW.file !== m.file) Object.assign(VIEW, homeView(), { file: m.file });
    // the marks are drawn at their places in the zoomed view (map-zoom.js), at their usual size on screen,
    // and drawn again each time the view changes
    const paint = () => {
      const P = (c) => project(VIEW, c);
      const youBoxes = yous.map((p) => { const [x, y] = P(p.c); return { x: x - 12, y: y - 26, w: Math.max(24, youName(p).length * 7.5 + 4), h: 38 }; });
      const extra = more(P);
      const labels = placeLabels(spots.map(({ sp, c }) => { const [x, y] = P(c); return { x, y, text: labelOf(sp.i), big: sp.i === S.sel }; })
        .concat(extra.map((e) => ({ x: e.x, y: e.y, text: e.text }))), 512, 6.6, 13, youBoxes);
      let shapes = '';
      let marks = '';
      // the spawn areas stay where they are; each NM's dot and name stand at its spot
      for (const sp of shown) {
        if (!sp.poly) continue;
        shapes += `<polygon points="${sp.poly.map((pt) => P(pt).join(',')).join(' ')}" class="${names('area', own.spotClass(S.cat.nms[sp.i]), sp.i === S.sel && 'sel')}" data-i="${sp.i}"/>`;
      }
      spots.forEach(({ sp, c, live }, k) => {
        const n = S.cat.nms[sp.i];
        const sel = sp.i === S.sel;
        const lb = labels[k];
        const [cx, cy] = P(c);
        marks += `<g class="${names('mark', own.spotClass(n), sel && 'sel', markOf(n), live && 'live')}" data-i="${sp.i}">`
          + (lb.line ? `<line x1="${lb.line[0]}" y1="${lb.line[1]}" x2="${lb.line[2]}" y2="${lb.line[3]}" class="leader"/>` : '')
          + (live ? `<circle cx="${cx}" cy="${cy}" r="${sel ? 10.5 : 8.5}" class="here"/>` : '')
          + `<circle cx="${cx}" cy="${cy}" r="${sel ? 7 : 5}" class="dot"/>`
          + `<text x="${lb.tx}" y="${lb.ty}" text-anchor="${lb.anchor}" class="label">${esc(labelOf(sp.i))}</text>`
          + (live ? `<title>${esc(live)}</title>` : '') + '</g>';
      });
      const under = extra.map((e, k) => e.draw(labels[spots.length + k])).join(''); // (under the NMs' marks)
      // you: a gold dot with a pulsing ring and your name, on top of everything (clicks go through to the NMs)
      for (const p of yous) {
        const [x, y] = P(p.c);
        if (p.seen) { marks += youMarkAway(x, y, p); continue; } // logged out: where you were last
        marks += `<g class="you-mark"><circle cx="${x}" cy="${y}" r="12" class="you-pulse"/><circle cx="${x}" cy="${y}" r="6.5" class="you-dot"/>`
          + `<text x="${x}" y="${y - 12}" class="you-label">${esc(youName(p))}</text>`
          + `<title>${esc(p.name)} is here${p.grid ? ` (${p.grid})` : ''}</title></g>`;
      }
      const box = $('#nm-map .nm-mapbox');
      if (!box) return;
      const svg = box.querySelector('svg');
      svg.innerHTML = shapes + under + marks;
      svg.style.transform = '';
      Object.assign(PAINTED, { z: VIEW.z, x: VIEW.x, y: VIEW.y });
      box.querySelector('img').style.transform = pictureTransform(VIEW);
      box.classList.toggle('zoomed', VIEW.z > 1);
      box.querySelector('.nm-zoom-level').textContent = zoomText(VIEW);
    };
    const img = $('#nm-map img');
    if (!img || img.dataset.file !== String(m.file) || img.dataset.v !== String(S.cat.map_v)) {
      // the small picture first (the area's card already loaded it), then the full one (from an HD map pack,
      // 2048 x 2048 with Remapster) when it has come
      $('#nm-map').innerHTML = `<div class="nm-mapbox" title="Scroll to zoom, drag to move, double-click for the whole map">`
        + `<img src="${mapUrl(m.file, true)}" data-file="${m.file}" data-v="${esc(S.cat.map_v)}" alt="Map of ${esc(zoneName(z))}">`
        + '<svg viewBox="0 0 512 512" role="img" aria-label="NM spawn areas"></svg>'
        + '<div class="nm-zoombar"><button type="button" data-zoom="out" title="Zoom out" aria-label="Zoom out">&minus;</button>'
        + '<span class="nm-zoom-level"></span><button type="button" data-zoom="in" title="Zoom in" aria-label="Zoom in">+</button>'
        + '<button type="button" data-zoom="reset" title="The whole map">Reset</button></div></div>';
      const full = new Image();
      const file = String(m.file);
      full.onload = () => {
        const shown = $('#nm-map img');
        if (shown && shown.dataset.file === file) shown.src = full.src;
      };
      full.src = mapUrl(m.file, false);
    }
    mapPaint = paint;
    paint();
  }
  drawDetail(spawnsOf);
}

// an NM's card: photo, HP, behaviour, drops (key drops marked) and steal, besides how and when it spawns. The details
// and the photo are asked for once per NM (/api/nms/detail, /api/nms/photo) and kept.
const DETAILS = {};
const PHOTOS = {};
let lastSpawnsOf = {};

export function rateText(r) {
  if (r >= 10) return `${Math.round(r)}%`;
  if (r >= 1) return `${Math.round(r * 10) / 10}%`;
  return `${Math.round(r * 100) / 100}%`;
}

const KIND_ITEM = { weapon: 'Weapon', equip: 'Armour', item: 'Item' };

// items on the open card, by slug, and in the lists, by NM and slug, for the hover details
const CARD_ITEMS = {};

const itemIcon = (it, cls = 'iicon') => (it.icon && it.id ? `<img class="${cls}" src="/api/item/icon?id=${it.id}" alt="" loading="lazy">` : '');

// a lottery NM's placeholders: "Damselfly (Lv 21-22)"; with short = names only (the list's column)
export function phText(n, short = false) {
  return (n.ph || []).map((p) => (short || !p.lvl ? p.name : `${p.name} (Lv ${levelText(p.lvl)})`)).join(', ');
}

// an item or set rolled more than once a kill (it.rolls): each roll's chance; "100% + 10%" when they differ
export function ratesText(list) {
  return list.every((r) => r === list[0]) ? rateText(list[0]) : list.map(rateText).join(' + ');
}
// each roll's chance (one, but for the above); of: which chance to read
export const rollsOf = (it, of) => (it.rolls?.length > 1 ? it.rolls.map(of) : [of(it)]);

export function thText(it) {
  return (it.th || []).map((r, k) => `TH${k + 1} ${it.rolls?.length > 1 ? ratesText(it.rolls.map((x) => x.th[k])) : rateText(r)}`).join(', ');
}

// what an item is used for (world_monitor_nms.py uses_of): one line each, the same NPC in many areas on one line
// ("Traded to Relic in 16 areas"); a pop names the NM as a link that opens its card
export function usesLines(uses, link = esc) { // link: how a name to look up is written (the item box: a wiki link)
  const out = [];
  const trades = new Map();
  for (const u of uses || []) {
    if (u.k === 'trade') {
      // one NPC in many areas shares a line only when its trades read the same
      const sum = tradeSummary(u);
      const key = `${u.name}\n${sum}`;
      if (!trades.has(key)) { trades.set(key, []); out.push({ trade: u.name, key, use: u }); }
      trades.get(key).push(u.area);
      continue;
    }
    out.push(u);
  }
  const sumHtml = (u) => { const h = tradeSummaryHtml(u); return h ? `<span class="iuse-sum">${h}</span>` : ''; };
  return out.map((u) => {
    if (u.trade) {
      const areas = trades.get(u.key);
      const where = areas.length > 1 ? `<span title="${esc(areas.join(', '))}">in ${areas.length} areas</span>` : `(${esc(areas[0])})`;
      return `<span class="iuse-k">Trade</span> ${u.trade === '???' ? 'at a ???' : `to ${link(u.trade)}`} ${where}${sumHtml(u.use)}`;
    }
    if (u.k === 'pop') {
      const nm = u.i != null ? `<a href="#" class="iuse-nm" data-goto-zone="${u.zone}" data-goto-i="${u.i}">${esc(u.nm)}</a>` : link(u.nm);
      return `<span class="iuse-k iuse-pop">Pops</span> ${nm} at ${esc(u.npc)}${u.area ? ` (${esc(u.area)})` : ''}`;
    }
    const label = { battle: 'Opens', quest: 'Quest', mission: 'Mission' }[u.k] || esc(u.k);
    return `<span class="iuse-k">${label}</span> ${link(u.name)}${u.area ? ` (${esc(u.area)})` : ''}${sumHtml(u)}`;
  });
}

// one line from a use's summary (world_monitor_nms.py _trade_summary): the quest, what goes with the item, what it
// gives. Names in the chosen language. "" when the script shows none. tradeSummary is the plain text; tradeSummaryHtml
// makes each item a highlighted link: pointing at it shows its hover box (gear, the client's text), clicking opens its
// BG-Wiki page.
function summaryOf(u, which, item, text) {
  const nm = (x) => order(x.name, x.ja, which)[0];
  const gil = (n) => Number(n).toLocaleString('en');
  const gives = [...(u.get || []).map((x) => item(x, nm, 'iuse-get')), ...(u.ki || []).map((k) => text(`${k} (key item)`))];
  if (u.gil) gives.push(text(`${Array.isArray(u.gil) ? u.gil.map(gil).join('-') : gil(u.gil)} gil`));
  const parts = [];
  if (u.with?.length) parts.push(`${text('with')} ${u.with.map((x) => item(x, nm, 'iuse-with')).join(' + ')}`);
  if (gives.length) parts.push(`${text('gives')} ${gives.join(', ')}`);
  const quest = u.quest ? text(`Quest ${nm(u.quest)}`) : '';
  if (!parts.length) return quest;
  const body = parts.join(', ');
  return quest ? `${quest}: ${body}` : body[0].toUpperCase() + body.slice(1);
}

export function tradeSummary(u, which = lang()) {
  return summaryOf(u, which, (x, nm) => nm(x), (t) => t);
}

export function tradeSummaryHtml(u, which = lang()) {
  const link = (x, nm, cls) => {
    if (!x.slug) return esc(nm(x));
    CARD_ITEMS[x.slug] = x;
    return `<a class="iuse-item ${cls}" data-item="${esc(x.slug)}" href="${esc(x.link || '#')}" target="_blank" rel="noopener noreferrer">`
      + `${itemIcon(x)}${esc(nm(x))}</a>`;
  };
  return summaryOf(u, which, link, esc);
}

// where to get a pop item (world_monitor_nms.py sources_of): one line each; the fishing spots on one line ("Fishing in
// 3 areas", the areas in its title)
export function sourcesLines(sources) {
  const k = (label) => `<span class="iuse-k">${label}</span>`;
  const fish = (sources || []).filter((s) => s.k === 'fish').map((s) => s.area);
  const out = [];
  for (const s of sources || []) {
    if (s.k === 'drop') out.push(`${k('Drop')} ${esc(s.mob)}${s.area ? ` (${esc(s.area)})` : ''}, ${rateText(s.rate)}`);
    else if (s.k === 'battle') out.push(`${k('Battlefield')} ${esc(s.name)} (${esc(s.area)})`);
    else if (s.k === 'zeni') {
      out.push(`${k('Zeni')} from Sanraku (Aht Urhgan Whitegate)${s.price ? `, ${fmt(s.price[0])}-${fmt(s.price[1])} zeni` : ''}`
        + `${s.seals?.length ? `; needs ${esc(s.seals.join(' + '))}` : ''}`);
    } else if (s.k === 'craft' || s.k === 'desynth') {
      out.push(`${k(s.k === 'craft' ? 'Craft' : 'Desynth')} ${esc(s.craft)} ${s.lvl}${s.with?.length ? `: ${esc(s.with.join(', '))}` : ''}`);
    } else if (s.k === 'shop') out.push(`${k('Shop')} ${esc(s.name)} (${esc(s.area)}), ${fmt(s.price)} gil`);
    else if (s.k === 'fish' && s.area === fish[0]) {
      out.push(`${k('Fishing')} ${fish.length > 1 ? `<span title="${esc(fish.join(', '))}">in ${fish.length} areas</span>` : `in ${esc(fish[0])}`}`);
    } else if (s.k === 'box') out.push(`${k('Box')} using ${esc(s.item)}`);
    else if (s.k === 'more') out.push(`<span class="muted">and ${s.n} more monsters</span>`);
  }
  return out;
}

// the card's Pop item line: each item its ??? or NPC takes, pointing at it shows what it is and where to get it,
// clicking opens its BG-Wiki page; a key item it needs is a link too
export function popHtml(pops) {
  const lines = [];
  for (const p of pops || []) {
    const items = (p.items || []).map((it) => {
      CARD_ITEMS[it.slug] = it;
      return `<a class="ipop" data-item="${esc(it.slug)}" href="${esc(it.link)}" target="_blank" rel="noopener noreferrer">${itemIcon(it)}${esc(it.name)}</a>`;
    });
    const kis = (p.kis || []).map((ki) => `<a class="ipop" href="${esc(ki.link)}" target="_blank" rel="noopener noreferrer" title="Open its BG-Wiki page">`
      + `${esc(ki.name)}</a> <span class="muted">(key item)</span>`);
    if (items.length || kis.length) lines.push([...items, ...kis].join(', ') + (pops.length > 1 ? ` <span class="muted">at ${esc(p.npc)}</span>` : ''));
  }
  return lines.join('<br>');
}

// the uses under an item's name on the card: the first `max` lines, then "+N more" (all of them in the hover tip)
export function usesHtml(uses, max = 3) {
  const lines = usesLines(uses);
  if (!lines.length) return '';
  const more = lines.length > max ? `<div class="iuse muted">+${lines.length - max} more (point at the item)</div>` : '';
  return lines.slice(0, max).map((l) => `<div class="iuse">${l}</div>`).join('') + more;
}

// an item or set rolled more than once a kill (listed again, as King Behemoth's Abjurations): "x2" tag; the chance of
// at least one, from each roll's chance in %
export const atLeastOnce = (list) => (1 - list.reduce((p, c) => p * (1 - c / 100), 1)) * 100;
export function rollsMark(it) {
  const n = it.rolls?.length || 0;
  return n > 1 ? ` <span class="drop-rolls" title="Rolled ${n} times a kill">&times;${n}</span>` : '';
}

function itemRow(it, sub, got) {
  CARD_ITEMS[it.slug] = it;
  const badges = `<span class="ib ib-${it.kind}">${KIND_ITEM[it.kind] || 'Item'}</span>`
    + (it.lvl ? `<span class="ib ib-lv" title="Level needed to equip it">Lv ${it.lvl}</span>` : '')
    + (it.rare ? '<span class="ib ib-rare">Rare</span>' : '') + (it.ex ? '<span class="ib ib-ex">Ex</span>' : '');
  const gear = it.lvl ? `Lv ${it.lvl}${it.slot ? ` ${esc(it.slot)}` : ''}${it.jobs ? `: ${esc(it.jobs)}` : ''}` : '';
  return `<tr class="${it.key ? 'key' : ''}${sub ? ' sub' : ''}" data-item="${esc(it.slug)}">`
    + `<td class="star">${it.key ? '&#9733;' : ''}</td>`
    + `<td>${itemIcon(it)}<span class="iname">${dual(it.name, it.ja)}</span>${sub ? '' : rollsMark(it)}${gear ? `<div class="igear">${gear}</div>` : ''}${usesHtml(it.uses)}</td>`
    + `<td>${badges}</td>${own.chanceCells(it)}`
    + `<td class="got"><input type="checkbox" class="got-box" data-slug="${esc(it.slug)}"${got.has(it.slug) ? ' checked' : ''} aria-label="Got ${esc(it.name)}" title="Tick when it dropped for you"></td></tr>`;
}

// the hover details of an item: icon, names, kind, gear line, the client's own description and the chance
export function itemTipHtml(it) {
  const badges = [it.kind === 'weapon' ? 'Weapon' : it.kind === 'equip' ? 'Armour' : 'Item', it.rare ? 'Rare' : '', it.ex ? 'Ex' : '']
    .filter(Boolean).join(' &middot; ');
  const gear = it.lvl ? `Lv ${it.lvl}${it.slot ? ` &middot; ${esc(it.slot)}` : ''}${it.jobs ? `<br>${esc(it.jobs)}` : ''}` : '';
  return `<div class="itip">${itemIcon(it, 'itip-icon')}<div><b>${dual(it.name, it.ja)}</b>`
    + `<div class="itip-kind">${badges}</div></div></div>`
    + (it.desc ? `<div class="itip-desc">${esc(it.desc)}</div>` : '')
    + (gear ? `<div class="itip-gear">${gear}</div>` : '')
    + (it.sources ? `<div class="itip-uses"><div class="muted">Where to get it</div>${it.sources.length
      ? sourcesLines(it.sources).map((l) => `<div>${l}</div>`).join('') : `<div>Not in the ${own.ITEM_DATA}: see its BG-Wiki page</div>`}</div>` : '')
    + (it.uses?.length ? `<div class="itip-uses"><div class="muted">Used for</div>${usesLines(it.uses).map((l) => `<div>${l}</div>`).join('')}</div>` : '')
    + (it.link ? '<div class="itip-rate">Click it to open its BG-Wiki page</div>' : '')
    + (it.rate != null ? `<div class="itip-rate">${own.chanceLine(it)}`
      + `${it.rolls?.length > 1 ? `<br>Rolled ${it.rolls.length} times a kill, so at least one ${rateText(atLeastOnce(own.chances(it)))}` : ''}`
      + `${thText(it) ? `<br>With Treasure Hunter: ${thText(it)}` : ''}</div>` : '');
}

function showItemTip(e) {
  const row = e.target.closest('[data-item]');
  const tip = $('#tip');
  if (!row || !CARD_ITEMS[row.dataset.item]) { tip.hidden = true; return; }
  tip.innerHTML = itemTipHtml(CARD_ITEMS[row.dataset.item]);
  tip.hidden = false;
  const pad = 16;
  const x = Math.min(e.clientX + pad, window.innerWidth - tip.offsetWidth - 8);
  const y = e.clientY + pad + tip.offsetHeight > window.innerHeight ? e.clientY - tip.offsetHeight - pad : e.clientY + pad;
  tip.style.left = `${Math.max(8, x)}px`;
  tip.style.top = `${Math.max(8, y)}px`;
}

function dropsHtml(d, entry) {
  if (!d.drops.length) return `<p class="hint">No drops in the ${own.DATA}.</p>`;
  const got = new Set(entry?.drops || []);
  let rows = '';
  for (const dr of d.drops) {
    if (!dr.group) { rows += itemRow(dr, false, got); continue; }
    rows += `<tr class="grp${dr.items.some((x) => x.key) ? ' key' : ''}"><td class="star">${dr.items.some((x) => x.key) ? '&#9733;' : ''}</td>`
      + `<td colspan="2">One of these${rollsMark(dr)}</td>${own.chanceCells(dr)}<td></td></tr>`;
    rows += dr.items.slice().sort((a, b) => (b.key - a.key) || b.rate - a.rate).map((x) => itemRow(x, true, got)).join('');
  }
  return `<table class="grid drops"><thead><tr><th></th><th>Drop</th><th></th>${own.chanceHeads(d)}`
    + `<th class="got" title="Tick the drops you got">Got</th></tr></thead><tbody>${rows}</tbody></table>`
    + `<p class="hint">${own.chanceNote(d)}</p>`;
}

// an NM's kills and drops, newest first, from the NM log (kept by the program)
const WHEN = (t) => new Date(t * 1000).toLocaleString([], { year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
// the card's Your deaths line: how many times, and when the last was; '' while the history is not read yet. DOM-free
// (tested)
export function deathsText(h) {
  if (!h) return '';
  if (!h.death_count) return '<span class="muted">none yet</span>';
  const last = h.deaths?.[0];
  return `<span class="s-died">${fmt(h.death_count)} time${h.death_count === 1 ? '' : 's'}</span>${last ? ` <span class="muted">(last ${esc(WHEN(last.t))})</span>` : ''}`;
}

// your character's jobs at a kill or death: "WAR75/NIN37"; the name first when it is not `shownName` (a party
// member's kill); from the travel history (from older lines) only the main job. '' without them. DOM-free (tested)
export function jobsHtml(you, shownName = '') {
  if (!you || !you.job) return '';
  const main = `${you.job}${you.lvl ?? ''}`;
  const text = you.sub ? `${main}/${you.sub}${you.slvl || ''}` : main;
  const title = you.from === 'trail' ? 'Your level and main job then, from the travel history'
    : `${you.name || 'You'}: ${you.sub ? `main job ${main}, support job ${you.sub}${you.slvl || ''}` : `${main}, no support job`}`;
  const who = you.name && you.name !== shownName ? `${esc(you.name)} ` : '';
  return ` <span class="nm-jobs${you.from === 'trail' ? ' guess' : ''}" title="${esc(title)}">${who}${esc(text)}</span>`;
}

export function historyHtml(h, shown = 10) {
  if (!h) return '';
  const kills = (h.kills || []).slice(0, shown).map((k) => `<li class="${k.mine ? 'mine' : ''}"><time>${esc(WHEN(k.t))}</time>`
    + `<span>${k.by ? `by ${esc(k.by)}` : 'killer unknown'}${k.who && k.who !== 'you' ? ` <span class="muted">(${esc(own.WHO[k.who] || k.who)})</span>` : ''}`
    + `${jobsHtml(k.you, k.by)}</span></li>`).join('');
  const drops = (h.drops || []).slice(0, shown).map((x) => `<li class="${x.mine ? 'mine' : ''}"><time>${esc(WHEN(x.t))}</time>`
    + `<span>${x.item ? `<img class="iicon" src="/api/item/icon?id=${x.item}" alt="" loading="lazy">` : ''}${esc(x.name)}`
    + `${own.dropTo(x)}</span></li>`).join('');
  // your deaths to it: when, and which of your characters
  const deaths = (h.deaths || []).slice(0, shown).map((x) => `<li class="died"><time>${esc(WHEN(x.t))}</time><span>${esc(x.player || 'you')}${jobsHtml(x.you, x.player)}</span></li>`).join('');
  const more = (n, all) => (all > n ? `<li class="muted">and ${fmt(all - n)} more</li>` : '');
  return `<h4 class="nm-h4">History <span class="hint">${own.HISTORY_FROM}, with your job and level then; your kills and drops are marked on your checklist by themselves</span></h4>`
    + '<div class="nm-history">'
    + `<div><h5>Kills <span class="muted">${fmt(h.kill_count || 0)}${h.kill_count ? `, yours ${fmt(h.mine_count || 0)}` : ''}</span></h5>`
    + `${kills ? `<ul>${kills}${more(shown, h.kill_count || 0)}</ul>` : '<p class="hint">None seen yet.</p>'}</div>`
    + `<div><h5>Drops <span class="muted">${fmt(h.drop_count || 0)}</span></h5>`
    + `${drops ? `<ul>${drops}${more(shown, h.drop_count || 0)}</ul>` : '<p class="hint">None seen yet.</p>'}</div>`
    + `<div><h5>Your deaths <span class="muted">${fmt(h.death_count || 0)}</span></h5>`
    + `${deaths ? `<ul>${deaths}${more(shown, h.death_count || 0)}</ul>` : '<p class="hint">None seen yet.</p>'}</div>`
    + '</div>';
}

// the NM's base stats as the game works them out (family ranks, main and sub job grades, level)
export function statsHtml(st) {
  const lv = st.lvl ? (st.lvl[0] === st.lvl[1] ? `Lv ${st.lvl[0]}` : `Lv ${st.lvl[0]}-${st.lvl[1]}`) : '';
  const cells = st.names.map((name, k) => {
    const v = st.lo[k] === st.hi[k] ? `${st.lo[k]}` : `${st.lo[k]}-${st.hi[k]}`;
    return `<div class="nm-stat"><span class="nm-stat-name">${name}</span><span class="nm-stat-v">${v}</span>`
      + `${st.ranks ? `<span class="nm-stat-rank" title="The family's rank in ${name}">${esc(st.ranks[k] || '')}</span>` : ''}</div>`;
  }).join('');
  return `<h4 class="nm-h4">Stats <span class="hint">base stats at ${lv}, ${own.statsNote(st)}; the small letter is the family's rank</span></h4>`
    + `<div class="nm-stats">${cells}</div>`;
}

// a wiki without a page for the NM gets its search, and says so
function wikiLink(links, key, site) {
  const search = (links.search || []).includes(key);
  return `<a href="${esc(links[key])}" target="_blank" rel="noopener noreferrer">${site}${search ? ' search' : ''}</a>`;
}

async function loadDetail(i) {
  if (DETAILS[i] === undefined) {
    DETAILS[i] = null;
    try {
      DETAILS[i] = await (await fetch(`/api/nms/detail?i=${i}`)).json();
      PHOTOS[i] = await (await fetch(`/api/nms/photo?i=${i}`)).json();
    } catch {
      delete DETAILS[i];
      return;
    }
    if (S.sel === i) drawDetail(lastSpawnsOf);
  }
}

// the checklist bar on an NM's card: beaten or not, how many times (- / +), and how many of its drops you got
function checkBar(n, d) {
  const e = entryOf(n);
  const beaten = isBeaten(e);
  const items = d ? new Set(d.drops.flatMap((x) => (x.group ? x.items : [x]).map((it) => it.slug))).size : 0;
  return `<div class="nm-check${beaten ? ' beaten' : ''}">`
    + `<label class="check-big">${doneBox(n)} Beaten</label>`
    + (beaten ? `<span class="kills" role="group" aria-label="Times beaten"><button data-kills="less" title="One fewer"${e.kills <= 1 ? ' disabled' : ''}>&minus;</button>`
      + `<b>${fmt(e.kills)}</b><button data-kills="more" title="Beaten once more">+</button></span>` : '')
    + `<span class="done-text">${esc(doneText(e))}${items ? `; drops got: ${(e?.drops || []).length} of ${items}` : ''}`
    + ` <span class="muted" title="${own.MARKED_BY}">(marked by itself when you kill it)</span></span></div>`;
}

function drawDetail(spawnsOf = {}) {
  lastSpawnsOf = spawnsOf;
  const el = $('#nm-detail');
  const n = S.sel != null ? S.cat?.nms[S.sel] : null;
  // the picked NM's card is in the place of the right list while an NM of the shown area is picked (Back or Esc closes
  // it), so the map keeps its size
  const open = !!n && n.zone === S.zone;
  $('.nm-pick').hidden = !open;
  $('.nm-log-panel').hidden = open;
  $('#nm-pick-close').innerHTML = `&larr; ${esc(own.feedName())}`;
  if (!open) { el.innerHTML = ''; delete el.dataset.nm; return; }
  const d = DETAILS[n.i];
  if (!d) loadDetail(n.i);
  const photo = PHOTOS[n.i];
  const where = [...new Set((spawnsOf[n.i] || []).map((sp) => sp.grid).filter(Boolean))];
  const row = (k, v) => (v ? `<dt>${k}</dt><dd>${v}</dd>` : '');
  const rows = (list) => (list || []).map(([k, v]) => row(k, v)).join('');
  const mine = own.cardRows(n); // (this program's own lines: top, how, more, end: [[name, html]]; hp, note: html)
  const hp = mine.hp ? mine.hp : d?.hp ? `${fmt(d.hp)} <span class="muted">(${own.DATA})</span>`
    : (d ? '<span class="muted">worked out by the game from its level and family</span>' : '');
  const behave = d ? [...d.behave.map((b) => ACTS[b] || b),
    ...d.detects.map((x) => `detects ${x}`)] : [];
  const added = (() => {
    const e = expOf(n.exp);
    if (!e) return '';
    const when = addedWhen(n, e);
    if (when.update) {
      return `${expLogo(e, 'exp-logo small')} ${esc(when.date)} version update: ${esc(when.update)} <span class="muted">(${(n.need || e.id) === 'orig' ? 'no expansion needed' : `needs ${esc((expOf(n.need) || e).en)}`}; `
        + `<a href="${esc(when.source)}" target="_blank" rel="noopener noreferrer">source</a>)</span>`;
    }
    return `${expLogo(e, 'exp-logo small')} ${esc(order(e.en, e.ja)[0])}, ${esc(e.date)} <span class="muted">(Japan)</span>`
      + `${n.exp !== n.area_exp && expOf(n.area_exp) ? ` <span class="muted">in an area from ${esc(expOf(n.area_exp).en)}</span>` : ''}`;
  })();
  const figureKey = photo?.src || (photo === undefined ? 'wait' : d?.family_pic?.src || 'none');
  const figure = photo?.src
    ? `<figure class="nm-photo" data-key="${esc(figureKey)}"><a href="${esc(photo.page)}" target="_blank" rel="noopener noreferrer"><img src="${esc(photo.src)}" referrerpolicy="no-referrer" alt="${esc(n.name)}"></a>`
      + `<figcaption>Photo: <a href="${esc(photo.page)}" target="_blank" rel="noopener noreferrer">FFXIclopedia</a> (CC BY-SA)</figcaption></figure>`
    : photo === undefined
      ? '<figure class="nm-photo none" data-key="wait"><span>Looking for a photo...</span></figure>'
      : familyFigure(n, d?.family_pic);
  // (the photo is kept as it is while it does not change, so the refresh every few seconds never makes it flicker)
  const oldFigure = el.querySelector('.nm-photo');
  const keepFigure = oldFigure && el.dataset.nm === String(n.i) && oldFigure.dataset.key === figureKey ? oldFigure : null;
  el.dataset.nm = String(n.i);
  el.innerHTML = `<div class="nm-card-top">${keepFigure ? '<i class="ph-slot"></i>' : figure}<div class="nm-card-info">
    <h3 class="nm-dname">${esc(n.name)} <span class="kind-badge k-${n.kind}">${esc(KIND_LABEL[n.kind])}</span></h3>
    ${checkBar(n, d)}
    <dl class="nm-dl">
      ${rows(mine.top)}
      ${row('Your deaths', deathsText(d?.history))}
      ${row('Level', esc(levelText(n.lvl)))}
      ${row('HP', hp)}
      ${row('MP', d?.mp ? fmt(d.mp) : '')}
      ${row('Family', esc((n.species || '').replace(/_/g, ' ')))}
      ${row('Job', d?.jobs?.length ? `${esc(d.jobs.join(' / '))}${d.job_default ? ` <span class="muted">(not set in the ${own.DATA}: the game default)</span>` : ''}`
    : esc((n.jobs || []).map((j) => j.toUpperCase()).join(' / ')))}
      ${row('Behaviour', esc(behave.join(', ')))}
      ${row('Added', added)}
      ${row('Placeholder', esc(phText(n)))}
      ${row('Respawn', esc(n.respawn || ''))}
      ${row('Where', esc(where.join(', ')) || (n.placed ? '' : `<span class="muted">${n.kind === 'unused' ? 'nowhere: it never spawns' : 'placed by a script'}</span>`))}
      ${rows(mine.how)}
      ${row('Pop item', popHtml(d?.pops))}
      ${rows(mine.more)}
      ${row('Notes', esc((n.notes || []).join('; ')))}
      ${rows(mine.end)}
    </dl></div></div>
    ${d?.stat ? statsHtml(d.stat) : ''}
    ${mine.note ?? ''}
    <h4 class="nm-h4">Drops <span class="hint">&#9733; = key drop: equipment, a weapon or a Rare item</span></h4>
    ${d ? dropsHtml(d, entryOf(n)) : '<p class="hint">Reading...</p>'}
    ${d ? historyHtml(d.history) : ''}
    ${d?.steal?.length ? `<p class="nm-steal"><span class="muted">Steal:</span> ${d.steal.map((x) => { CARD_ITEMS[x.slug] = x; return `<span class="isteal" data-item="${esc(x.slug)}">${itemIcon(x)}${esc(x.name)}</span>`; }).join(', ')}</p>` : ''}
    ${d ? `<p class="nm-links">More: ${wikiLink(d.links, 'bgwiki', 'BG-Wiki')} &middot; ${wikiLink(d.links, 'ffxiclopedia', 'FFXIclopedia')}${d.links.google
      ? ` &middot; <a href="${esc(d.links.google)}" target="_blank" rel="noopener noreferrer">Google search</a>` : ''}</p>` : ''}`;
  if (keepFigure) { el.querySelector('.ph-slot').replaceWith(keepFigure); return; }
  el.querySelector('.nm-photo img')?.addEventListener('error', (e) => {
    const box = e.target.closest('.nm-photo');
    // the wiki's photo did not load: the family's picture instead, and no photo when that one fails too
    if (d?.family_pic && !box.classList.contains('family')) {
      box.outerHTML = familyFigure(n, d.family_pic, box.dataset.key);
      el.querySelector('.nm-photo img').addEventListener('error', (again) => noPhoto(again.target.closest('.nm-photo')));
    } else noPhoto(box);
  });
}

function noPhoto(box) {
  box.className = 'nm-photo none';
  box.innerHTML = '<span>No photo</span>';
}

// no photo of the NM: the picture of its monster family, said to be one ("family" is empty for a picture of itself)
function familyFigure(n, pic, key = pic?.src || 'none') {
  if (!pic) return `<figure class="nm-photo none" data-key="${esc(key)}"><span>No photo</span></figure>`;
  const what = pic.family ? `${esc(pic.family)} family, not this NM<br>` : 'Picture: ';
  return `<figure class="nm-photo family" data-key="${esc(key)}"><a href="${esc(pic.page)}" target="_blank" rel="noopener noreferrer"><img src="${esc(pic.src)}" alt="${esc(pic.family ? `${pic.family} family` : n.name)}"></a>`
    + `<figcaption>${what}<a href="${esc(pic.page)}" target="_blank" rel="noopener noreferrer">${esc(pic.by)}</a></figcaption></figure>`;
}

// ------------------------------------------------------------------ drawing and asking
// "You: La Theine Plateau G-8" beside the search: opens your area on your floor
function drawYou() {
  const el = $('#nm-you');
  const many = S.players.length > 1;
  el.hidden = !S.players.length;
  const html = S.players.map((p, k) => `<button class="nm-you-btn${p.seen ? ' away' : ''}" data-k="${k}" title="${p.seen ? `Show where ${esc(p.name)} was when you logged out` : `Show ${esc(p.name)}'s area and where ${many ? 'they are' : 'you are'} on its map`}">`
    + `<span class="nm-you-dot" aria-hidden="true"></span><span>${esc(youText(p, many, zoneName(p.zone)))}</span></button>`).join('');
  if (el.dataset.drawn !== html) {
    el.innerHTML = html;
    el.dataset.drawn = html;
  }
}

export async function drawAll() {
  if (!S.cat) return;
  drawYou();
  const fits = S.cat.nms.filter((n) => keepNm(n, { ...S, done: 'all' }, S.checklist)); // (the filters and the search)
  const some = S.done === 'all' ? fits : fits.filter((n) => isBeaten(entryOf(n)) === (S.done === 'beaten'));
  const list = S.now ? some.filter((n) => own.isNow(S.now, n)) : some;
  drawFilters(fits);
  drawExps();
  drawKinds();
  drawDone(fits);
  drawNumbers(some);
  drawLog();
  own.drawMore();
  await drawSide(list);
  await drawArea(list);
}

const getJson = async (url) => (await fetch(url)).json();

// the list of every NM, asked for once
let catAsked = null;
const getCat = () => {
  catAsked ||= getJson('/api/nms').catch((e) => { catAsked = null; throw e; });
  return catAsked;
};

// For the World map's "NMs here": { area: [NMs your filters show, all its NMs] } (nm-areas.js), read before this tab was
// ever opened too. The search, the checklist and the number buttons do not count: opening an area from there leaves them.
export async function nmCounts() {
  const cat = S.cat || await getCat();
  const exps = S.exps.size ? S.exps : new Set(cat.expansions.filter((e) => e.on).map((e) => e.id));
  const kinds = S.kinds.size ? S.kinds : new Set(cat.open_world);
  return zoneCounts(cat.nms, (n) => exps.has(n.exp) && kinds.has(n.kind));
}

// what only wide lists show, asked for once, after the first drawing, and not where the panels stand one under another
let listsAsked = false;
async function askLists() {
  if (listsAsked || !S.cat || !onePage()) return;
  listsAsked = true;
  try {
    const got = await getJson('/api/nms/lists');
    if (!got.nms || !got.items) return; // (a program that does not have it yet)
    S.lists = got;
    drawAll();
  } catch { listsAsked = false; }
}

export async function refreshNms() {
  const first = !S.cat && !S.loading;
  if (first) S.loading = true;
  // the NM log since the newest event kept (a second back, as two events can share a second; kept ones are skipped)
  const since = S.events.length ? S.events[S.events.length - 1].t - 1 : 0;
  // the list, the checklist, the log and what nms-own.js asks for are asked side by side: one after another, each waiting
  // for the one before, they added up on the tab's first open
  const [cat, checklist, log, more] = await Promise.allSettled([
    first ? getCat() : null,
    first ? getJson('/api/nms/checklist') : null,
    getJson(`/api/nms/events?since=${since}`),
    own.askMore(),
  ]);
  try {
    if (first) {
      S.loading = false;
      if (cat.status !== 'fulfilled') throw cat.reason;
      S.cat = cat.value;
      S.checklist = (checklist.status === 'fulfilled' && checklist.value.nms) || {};
      S.deaths = (checklist.status === 'fulfilled' && checklist.value.deaths) || {};
      if (!S.kinds.size) S.kinds = usualKinds();
      if (S.zone != null) S.region = regionOf(S.zone);
      if (S.linkedNm) S.sel = S.cat.nms.find((n) => n.zone === S.zone && n.name === S.linkedNm)?.i ?? null;
      if (!S.exps.size) S.exps = usualExps();
      openYourArea();
      if (S.asked) { openAsked(S.asked); S.asked = null; }
    }
    if (!S.cat) return;
    own.takeMore(more); // (throws when that failed)
    if (log.status === 'fulfilled') { // (the log is extra: the rest still draws without it)
      const added = mergeEvents(S.events, log.value.events);
      // new kills or drops in the history: the checklist (marked by itself) and the open NM's history
      if (log.value.history != null && log.value.history !== S.historyStamp) {
        const firstStamp = S.historyStamp == null;
        S.historyStamp = log.value.history;
        if (!firstStamp) await refreshHistory();
      }
      if (since) added.forEach((k) => S.newEvents.add(k)); // (the first load does not flash)
    }
    await own.asked(log.status === 'fulfilled' ? log.value : null);
  } catch {
    S.loading = false;
  }
  drawAll();
  askLists();
}

async function refreshHistory() {
  try {
    const c = await getJson('/api/nms/checklist');
    S.checklist = c.nms || {};
    S.deaths = c.deaths || {};
  } catch { /* (kept as it was) */ }
  for (const k of Object.keys(DETAILS)) if (Number(k) !== S.sel) delete DETAILS[k];
  if (S.sel != null && DETAILS[S.sel]) {
    try {
      DETAILS[S.sel] = await getJson(`/api/nms/detail?i=${S.sel}`);
    } catch { /* (kept as it was) */ }
  }
}

export function pickZone(z, i = null) {
  S.picked = true;
  S.zone = z;
  S.region = regionOf(z);
  if (S.now) S.flipped.delete(S.region); // (the area's region opens in the list)
  else S.flipped.clear();
  S.sel = i;
  S.map = 0;
  if (i != null && S.areas[z]) {
    const sp = S.areas[z].spawns.find((s) => s.i === i && s.map != null);
    if (sp) S.map = sp.map;
  }
  store();
  drawAll();
}

// an area (and an NM of it) named elsewhere in the page: shown whatever was searched for or picked here before
function openAsked({ zone, i }) {
  clearSearch();
  S.now = null;
  pickZone(zone, i ?? null);
}

function clearSearch() {
  S.q = '';
  $('#nm-q').value = '';
}

// The board's three columns: the areas, the picked area (its square map with the table beside it) and the right list, in
// px. boardW / boardH: the board's inner size; side: what the left panel shows; mine: the sizes you dragged (savedSizes),
// kept within what leaves every panel its least. Without one, the map is as big as the height allows while the table keeps
// its room beside it. Where that would leave less than AREA_LEAST, the table goes under the map (under). DOM-free (tested).
const AREA_CHROME = 38 + 2 + 16;      // the area panel's head, border and the map's padding
export const AREA_LEAST = 280;
const LEAST = { left: 180, right: 240, mid: 430, table: 220, map: 160 }; // (for sizes of your own)

export function boardSizes(boardW, boardH, side = 'list', mine = {}) {
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, Math.round(v)));
  const narrow = boardW < 1664; // (a window under 1700 px)
  const leftKey = side === 'map' ? 'map' : 'list';
  const room = boardW - 24 - LEAST.mid; // for the left and right panels (two gaps)
  const left = mine[leftKey] ? clamp(mine[leftKey] * boardW, LEAST.left, Math.max(LEAST.left, room - LEAST.right))
    : side === 'map' ? clamp(boardW * 0.24, 330, 560) : narrow ? 250 : 280;
  const right = clamp(mine.right ? mine.right * boardW : clamp(boardW * 0.219, 330, 640), LEAST.right, Math.max(LEAST.right, room - left));
  const inner = boardW - left - right - 24 - 18; // the area panel, without its border and the map's padding
  const tall = boardH - AREA_CHROME;
  const usual = narrow ? 370 : 430;
  const table = mine.table ? Math.max(LEAST.table, mine.table * boardW) : usual;
  const beside = Math.round(Math.min(tall, inner - Math.min(usual, table)));
  const under = beside < AREA_LEAST && inner > beside;
  let area = beside;
  if (under) area = mine.under ? clamp(mine.under * boardH, LEAST.map, Math.min(inner, tall - 120)) : clamp(Math.min(inner, tall * 0.56), 200, 900);
  else if (mine.table) area = clamp(inner - table, LEAST.map, tall);
  return { left, right, under, area, table: inner - area };
}

// the three columns side by side, not the narrow windows' panels one under another (nms.css)
const onePage = () => getComputedStyle($('.nm-board')).getPropertyValue('--one-page').trim() === '1';

function fitNmBoard() {
  const board = $('.nm-board');
  if (!board || board.closest('.view')?.hidden) return null;
  const cs = getComputedStyle(board);
  const w = board.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
  const h = board.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
  if (!onePage()) {
    board.classList.remove('under');
    return null;
  }
  const size = boardSizes(w, h, S.side, S.sizes);
  const { left, right, area, under } = size;
  board.style.setProperty('--left', `${left}px`);
  board.style.setProperty('--right', `${right}px`);
  board.style.setProperty('--am', `${area}px`);
  board.classList.toggle('under', under);
  return { ...size, w, h };
}

// The bars in the gaps between the panels: drag one (or the arrow keys on it) to share the room between the panels at its
// sides, double-click for the usual size. The sizes are kept as shares, so they fit another window too.
const GRIPS = {
  left: ['the areas', (at) => ({ key: S.side === 'map' ? 'map' : 'list', px: at.left, of: at.w, way: 1 })],
  right: ['the right list', (at) => ({ key: 'right', px: at.right, of: at.w, way: -1 })],
  map: ['the area map', (at) => (at.under ? { key: 'under', px: at.area, of: at.h, way: 1, down: true } : { key: 'table', px: at.table, of: at.w, way: -1 })],
};

function setupGrips() {
  for (const [name, [what, read]] of Object.entries(GRIPS)) {
    const el = document.createElement('div');
    el.className = `nm-grip g-${name}`;
    el.tabIndex = 0;
    el.setAttribute('role', 'separator');
    el.setAttribute('aria-label', `Size of ${what}`);
    el.title = 'Drag to change the size (or the arrow keys); double-click for the usual size';
    $(name === 'map' ? '.nm-area-body' : '.nm-board').append(el);
    // d: how far the bar goes from where g says it was, in px
    const move = (g, d) => {
      S.sizes[g.key] = Math.max(1, g.px + d * g.way) / g.of;
      return fitNmBoard();
    };
    // what it came to, once it stopped at the least of a panel, is what is kept
    const keep = (g, at) => {
      const now = at && read(at);
      if (now?.key === g.key) S.sizes[g.key] = now.px / now.of;
      S.sizes = savedSizes(S.sizes);
      store();
    };
    let drag = null;
    el.addEventListener('pointerdown', (e) => {
      const at = e.button === 0 && fitNmBoard();
      if (!at) return;
      e.preventDefault(); // (no text gets selected)
      el.setPointerCapture(e.pointerId);
      drag = { g: read(at), x: e.clientX, y: e.clientY, at: null };
      el.classList.add('dragging');
    });
    el.addEventListener('pointermove', (e) => {
      const d = drag && (drag.g.down ? e.clientY - drag.y : e.clientX - drag.x);
      if (d || drag?.at) drag.at = move(drag.g, d);
    });
    const end = () => {
      if (drag?.at) keep(drag.g, drag.at);
      drag = null;
      el.classList.remove('dragging');
    };
    el.addEventListener('pointerup', end);
    el.addEventListener('pointercancel', end);
    el.addEventListener('dblclick', () => {
      const at = fitNmBoard();
      if (!at) return;
      delete S.sizes[read(at).key];
      fitNmBoard();
      store();
    });
    el.addEventListener('keydown', (e) => {
      const at = fitNmBoard();
      const g = at && read(at);
      const d = g && { [g.down ? 'ArrowUp' : 'ArrowLeft']: -1, [g.down ? 'ArrowDown' : 'ArrowRight']: 1 }[e.key];
      if (!d) return;
      e.preventDefault();
      keep(g, move(g, d * (e.shiftKey ? 80 : 16)));
    });
  }
}

export function setupNms() {
  window.addEventListener('wm-lang', () => { if (S.cat) drawAll(); }); // EN / JA: draw again
  new ResizeObserver(fitNmBoard).observe($('.nm-board'));
  setupGrips();
  $('#nm-q').addEventListener('input', (e) => { S.q = e.target.value; drawAll(); });
  $('#nm-exps').addEventListener('click', (e) => {
    const b = e.target.closest('[data-exp]');
    if (!b) return;
    const order = S.cat.expansions.map((x) => x.id);
    if (e.shiftKey) { // the world as of this release: it and every earlier one
      S.exps = new Set(order.slice(0, order.indexOf(b.dataset.exp) + 1));
    } else if (e.ctrlKey) { S.exps.clear(); S.exps.add(b.dataset.exp); } // only this one
    else if (S.exps.has(b.dataset.exp)) S.exps.delete(b.dataset.exp);
    else S.exps.add(b.dataset.exp);
    store();
    drawAll();
  });
  // the filters: a panel over the page, closed by its button, Done, Esc or a press elsewhere
  $('#nm-filter').addEventListener('click', () => showFilters($('#nm-pop').hidden));
  $('#nm-pop-close').addEventListener('click', () => showFilters(false, true));
  document.addEventListener('pointerdown', (e) => {
    if (!$('#nm-pop').hidden && !e.target.closest('#nm-pop, #nm-filter')) showFilters(false);
  });
  $('#nm-usual').addEventListener('click', () => {
    S.exps = usualExps();
    S.kinds = usualKinds();
    store();
    drawAll();
  });
  $('#nm-nums').addEventListener('click', (e) => {
    const b = e.target.closest('[data-now]');
    if (!b) return;
    S.now = S.now === b.dataset.now ? null : b.dataset.now;
    S.flipped.clear();
    drawAll();
  });
  $('#nm-side').addEventListener('click', (e) => {
    const b = e.target.closest('[data-side]');
    if (!b || b.dataset.side === S.side) return;
    S.side = b.dataset.side;
    store();
    fitNmBoard();
    drawAll();
  });
  // nothing fits: "Show all" puts the usual filters back; "Show all NMs here" adds what this area's NMs need to yours
  const showAll = (here) => {
    clearSearch();
    S.now = null;
    S.done = 'all';
    const there = S.cat.nms.filter((n) => n.zone === S.zone);
    const spawns = there.filter((n) => n.kind !== 'unused');
    if (here) for (const n of spawns.length ? spawns : there) { S.exps.add(n.exp); S.kinds.add(n.kind); }
    else { S.exps = usualExps(); S.kinds = usualKinds(); }
    store();
    drawAll();
  };
  $('.nm-board').addEventListener('click', (e) => {
    const act = e.target.closest('[data-act]')?.dataset.act;
    if (act === 'all' || act === 'here') showAll(act === 'here');
  });
  $('#nm-to-map').addEventListener('click', () => window.dispatchEvent(new CustomEvent('wm-map-spot', { detail: { zone: S.zone } })));
  $('#nm-done').addEventListener('click', (e) => {
    const b = e.target.closest('[data-done]');
    if (!b) return;
    S.done = b.dataset.done;
    store();
    drawAll();
  });
  // the checklist: tick boxes in the lists and on the card, kills - / +, drops got
  const checklistClick = (e) => {
    const box = e.target.closest('.done-box');
    if (box) { e.stopPropagation(); markNm(box.dataset.key, 'toggle'); return true; }
    if (!e.target.closest('#nm-detail')) return false;
    const n = S.cat?.nms[S.sel];
    if (!n) return false;
    const k = e.target.closest('[data-kills]');
    if (k) { markNm(n.key, k.dataset.kills); return true; }
    const got = e.target.closest('.got-box');
    if (got) { markNm(n.key, 'drop', got.dataset.slug); return true; }
    return false;
  };
  $('#nm-detail').addEventListener('click', checklistClick);
  // a drop that pops another NM: its name opens that NM's card
  $('#nm-detail').addEventListener('click', (e) => {
    const a = e.target.closest('[data-goto-i]');
    if (!a) return;
    e.preventDefault();
    $('#tip').hidden = true;
    pickZone(Number(a.dataset.gotoZone), Number(a.dataset.gotoI));
  });
  // an NM named in the item box of the Character page: its card, once the list is here
  // (or an area alone, from the World map)
  window.addEventListener('wm-open-nm', (e) => { if (S.cat) openAsked(e.detail); else S.asked = e.detail; });
  // closing the picked NM's card
  const closePick = () => { S.sel = null; drawAll(); };
  $('#nm-pick-close').addEventListener('click', closePick);
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape' || $('.view-nms').hidden) return;
    if (!$('#nm-pop').hidden) showFilters(false, $('#nm-pop').contains(document.activeElement));
    else if (S.sel != null && !$('.nm-pick').hidden) closePick();
  });
  // an item's details while the mouse is on it (drops and steal)
  for (const el of [$('#nm-detail'), $('.nm-list'), $('#nm-areas'), $('#nm-uplist')]) {
    el?.addEventListener('mousemove', showItemTip);
    el?.addEventListener('mouseleave', () => { $('#tip').hidden = true; });
  }
  $('#nm-kinds').addEventListener('click', (e) => {
    const b = e.target.closest('[data-kind]');
    if (!b) return;
    if (e.shiftKey || e.ctrlKey) { S.kinds.clear(); S.kinds.add(b.dataset.kind); } // only this kind
    else if (S.kinds.has(b.dataset.kind)) S.kinds.delete(b.dataset.kind);
    else S.kinds.add(b.dataset.kind);
    store();
    drawAll();
  });
  // a column header sorts its table: click, or Enter / space on it (the focus stays on the header)
  const sortBy = (root, table) => {
    const act = async (e) => {
      const th = e.target.closest('th[data-sort]');
      if (!th || (e.type === 'keydown' && e.key !== 'Enter' && e.key !== ' ')) return;
      e.preventDefault();
      const key = th.dataset.sort;
      S.sort[table] = nextSort(S.sort[table], key);
      store();
      await drawAll();
      if (e.type === 'keydown') root.querySelector(`th[data-sort="${key}"]`)?.focus();
    };
    root.addEventListener('click', act);
    root.addEventListener('keydown', act);
  };
  sortBy($('#nm-table'), 'area');
  sortBy($('#nm-areas'), 'found');
  const pickRegion = (e) => {
    const g = e.target.closest('[data-region]');
    if (!g || (e.type === 'keydown' && e.key !== 'Enter' && e.key !== ' ')) return;
    e.preventDefault();
    S.region = g.dataset.region;
    S.flipped.clear();
    clearSearch();
    store();
    drawAll();
  };
  $('#nm-worldmap').addEventListener('click', pickRegion);
  $('#nm-worldmap').addEventListener('keydown', pickRegion);
  $('#nm-areas').addEventListener('click', async (e) => {
    if (checklistClick(e)) return;
    const r = e.target.closest('[data-list-region]')?.dataset.listRegion;
    if (r) { // a region of the list: opened or closed (one at a time, but with a number button on)
      if (S.now || r === S.region) S.flipped.has(r) ? S.flipped.delete(r) : S.flipped.add(r);
      else {
        S.region = r;
        S.flipped.clear();
        store();
      }
      drawAll();
      return;
    }
    const t = e.target.closest('[data-zone]');
    if (!t) return;
    const z = Number(t.dataset.zone);
    const i = t.dataset.i != null ? Number(t.dataset.i) : null;
    if (i != null && S.cat.maps_ok) await area(z);
    pickZone(z, i);
  });
  $('#nm-you').addEventListener('click', async (e) => {
    const b = e.target.closest('[data-k]');
    const p = b && S.players[Number(b.dataset.k)];
    if (!p || !S.cat) return;
    clearSearch();
    if (S.cat.maps_ok) await area(p.zone).catch(() => null);
    pickZone(p.zone);
    if (p.map != null && p.map !== S.map) {
      S.map = p.map;
      drawAll();
    }
  });
  $('#nm-floors').addEventListener('click', (e) => {
    const b = e.target.closest('[data-map]');
    if (!b) return;
    S.map = Number(b.dataset.map);
    drawAll();
  });
  const select = (e) => {
    if (checklistClick(e)) return;
    const t = e.target.closest('[data-i]');
    if (!t) return;
    const i = Number(t.dataset.i);
    S.sel = S.sel === i ? null : i;
    const sp = S.areas[S.zone]?.spawns.find((s) => s.i === i && s.map != null);
    if (S.sel != null && sp && sp.map !== S.map) S.map = sp.map;
    drawAll().then(() => { // (one panel under another: the card is further down)
      if (S.sel === i && !onePage()) $('.nm-pick').scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  };
  attachZoom($('#nm-map'), () => VIEW, setView);
  $('#nm-map').addEventListener('click', select);
  $('#nm-table tbody').addEventListener('click', select);
  // the NM log: which kinds of event to show, and an NM's name opens it on its map
  $('#nm-log-kinds').addEventListener('click', (e) => {
    const b = e.target.closest('[data-log]');
    if (!b) return;
    S.logKind = b.dataset.log;
    store();
    drawLog();
  });
  $('#nm-log').addEventListener('click', async (e) => {
    const b = e.target.closest('button.ev-nm');
    if (!b) return;
    const z = Number(b.dataset.zone);
    if (S.cat.maps_ok) await area(z);
    pickZone(z, Number(b.dataset.i));
  });
  own.setup({ checklistClick, sortBy });
  setInterval(tickVanaClock, 1000);
  tickVanaClock();
}

// the game clock beside the live line, from the monitor's clock (S.clockOff: its offset from this browser's)
function tickVanaClock() {
  const el = $('#nm-vclock');
  if (!el || el.closest('.view')?.hidden) return;
  el.textContent = `Vana'diel ${vanaClock(Date.now() / 1000 + (S.clockOff || 0)).text}`;
}
