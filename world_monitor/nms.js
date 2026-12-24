// "NMs" tab of the World monitor page: every notorious monster of the server on a sketch of Vana'diel (a bubble per
// region), on the game's own map of each area (pictures read from your FFXI client by world_monitor_maps.py), and in
// a list with level, family, how it spawns and its times under your RULES. While the server runs, its state now:
// up (HP and where), the respawn countdown, a lottery NM's cooldown; while it is off, the timers nm_timers.lua saved.
// /api/nms (every NM, asked once), /api/nms/live (states, every 5 s while the tab is open), /api/nms/events (the NM
// log: spawns, kills, despawns, placeholder rolls, from the server's log/nm_events.jsonl), /api/nms/area (spawn
// areas on an area's maps), /api/map (a map picture). Plain DOM and SVG.
import { POS, WORLD_POS, EAST_POS, EAST_SKETCH, SHORT, NATION_TITLE, isCapital, isEast, landClass, nameAt, landOf, landsSvg, nationLegend, shieldPath, sheetFor, sheetButton, bindSheetButtons, regionOf as gameRegionOf, agoText, youMarkAway } from './areas.js';
import { featureMissing } from './monitor-state.js';
import { attachZoom, homeView, pictureTransform, project, zoomText } from './map-zoom.js';
import { areaJa, dual, dualText, lang, order, regionJa, regionLabel } from './lang.js';
import { markHeads, nextSort, savedSort, sortRows } from './nm-sort.js';
import { stateRank } from './nm-state.js';

const $ = (sel) => document.querySelector(sel);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = (n) => Number(n || 0).toLocaleString();
const SVG = 'http://www.w3.org/2000/svg';
const STORE = 'xifo:wm:nms:v1';

export const KIND_LABEL = {
  king: 'Land King', timed: 'Timed', condition: 'Timed, with a condition', lottery: 'Lottery', forcepop: 'Force pop',
  linked: 'Linked', quest: 'Quest', system: 'System', other: 'Scripted', voidwalker: 'Voidwalker', battlefield: 'Battlefield',
  instance: 'Instance', unused: 'Never spawns',
};
const KIND_HELP = {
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
  unused: 'In the zone data, but the server never makes it: it has no spot there, or nothing spawns it',
};
const STATE_LABEL = { up: 'Up', respawn: 'Respawn', cooldown: 'Cooldown', ready: 'Can pop', waiting: 'Waiting', down: 'Not up', unknown: '' };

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

// (2.63.0, user 2026-12-13: "the Qulun Dome map should go after Beadeaux") a region's areas by name, except that an inner area
// goes right after the dungeon it is entered from (zone.after, from the server's inner_areas), when both are in the
// same region: Beadeaux, Qulun Dome, then Pashhow Marshlands. Each area sorts by the names on its way in.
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

export function clock(s) {
  s = Math.max(0, Math.round(s || 0));
  if (s < 60) return `${s} s`;
  if (s < 3600) return `${Math.floor(s / 60)} min`;
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (h >= 48) return `${Math.round(h / 24)} d`;
  return m ? `${h} h ${m} min` : `${h} h`;
}

export function levelText(lvl) {
  if (!lvl || lvl[0] == null) return '';
  return lvl[0] === lvl[1] ? String(lvl[0]) : `${lvl[0]}-${lvl[1]}`;
}

// (2.67.0, user 2026-12-13: "add the game clock") Vana'diel time as the map server counts it: from this Earth second, 25
// times as fast (a game hour is 144 s). Earth unix seconds -> { h, m, text: "07:45" }. DOM-free (tested).
const VANA_EPOCH = 1009810800;
export function vanaClock(now) {
  const mins = Math.floor((now - VANA_EPOCH) * 25 / 60);
  const h = Math.floor(mins / 60) % 24;
  const m = mins % 60;
  return { h, m, text: `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}` };
}
const hh = (h) => `${String(h).padStart(2, '0')}:00`;

// the words of an NM's state, and its colour class
export function stateText(st, kind) {
  if (!st) return { text: kind === 'lottery' || kind === 'timed' || kind === 'king' || kind === 'condition' ? 'no data' : '', cls: 's-none' };
  const paused = st.paused ? ' (paused)' : '';
  // (2.67.0) inside its game hours: until when
  const until = st.closes != null && st.hours ? `, until ${hh(st.hours[1])} (${clock(st.closes)})` : '';
  switch (st.s) {
    case 'up': return { text: st.hpp != null ? `Up, ${st.hpp}% HP${st.count > 1 ? ` (${st.count})` : ''}` : 'Up at the last save', cls: 's-up' };
    case 'respawn': return { text: st.left <= 0 ? `Due now${until}` : `In ${clock(st.left)}${paused}`, cls: st.left < 3600 ? 's-soon' : 's-wait' };
    case 'cooldown': return { text: `Cooldown ${clock(st.left)}${paused}`, cls: 's-wait' };
    case 'ready': return { text: `Can pop now${until}`, cls: 's-ready' };
    case 'hours': return { text: `Out of its hours: from ${hh(st.hours[0])} Vana'diel, in ${clock(st.left)}`, cls: 's-wait' };
    case 'waiting': return { text: 'Waiting its turn', cls: 's-wait' };
    case 'down': return { text: 'Not up', cls: 's-none' };
    default: return { text: '', cls: 's-none' };
  }
}

// What a region's bubble on the world map says: "4/45" when some of its NMs are up now, else just "45"; and the font
// size that fits it inside a bubble of radius r (base, or smaller for a small bubble). DOM-free (tested).
export function bubbleText(up, nms, r, base) {
  const text = up ? `${up}/${nms}` : String(nms);
  const fit = (2 * r - 3) / (text.length * 0.6); // (a bold digit is about 0.6 of the font size wide)
  return { text, font: Math.min(base, Math.max(5, Math.round(fit * 10) / 10)) };
}

// ------------------------------------------------------------------ the NM log (2026-12-03), DOM-free (tested)
// One event of /api/nms/events (the server's log/nm_events.jsonl) as the log shows it: { cls, label, text }.
const WHO = { you: 'you', bot: 'a bot', squad: 'your squad', pet: 'a pet', mob: 'a monster' };

// (2026-12-03, kenny-wong: "also show how the NM spawned in the NM history") how a spawn came about, in a few words:
// the placeholder roll that brought it (pop: the 'ph' event just before it), else what its kind says (nm: its catalogue
// row, with the words of How for an NM a script calls). '' when not known.
export function spawnHow(nm, pop) {
  if (pop) return `${pop.ph || 'its placeholder'} was killed and rolled it`;
  if (!nm) return '';
  if (nm.has_how) return firstSentence(nm.yours);
  const fixed = {
    king: 'its spawn window opened',
    timed: 'its respawn timer ran out',
    condition: 'its timer ran out and its conditions were met',
    lottery: 'won its spawn lottery',
    voidwalker: 'sensed with an Abyssite',
    system: nm.yours || '',
  }[nm.kind];
  if (fixed != null) return fixed;
  if (nm.kind === 'forcepop') {
    // (2026-12-08) "trade Glowstone to its ???" -> "called at its ??? with Glowstone"
    const m = /^trade (.+) to (.+?)( \(key item.*)?$/.exec(nm.yours || '');
    if (m) return `called at ${m[2]} with ${m[1]}`;
    // (2.65.0) "examine its ??? with the key item X" -> "called at its ??? with the key item X"; a written sentence
    // (tools/nm_how.json, "Examine the ??? on the quest ...") gives its first sentence
    const e = /^examine (.+)$/.exec(nm.yours || '');
    if (e) return `called at ${e[1]}`;
    if (/^[A-Z]/.test(nm.yours || '')) return firstSentence(nm.yours);
    return nm.yours ? `called ${nm.yours}` : 'called at its ???';
  }
  return firstSentence(nm.yours);
}

function firstSentence(text) {
  const words = (text || '').split(/(?<=\.)\s/)[0];
  return words.length > 120 ? `${words.slice(0, 117)}...` : words;
}

// The spawn each placeholder roll that popped an NM led to: Map(spawn event -> its 'ph' pop event), for the log. A pop
// counts for the NM's next spawn within 20 minutes. events: oldest first.
export function popsBySpawn(events) {
  const lastPop = new Map();
  const out = new Map();
  for (const ev of events) {
    if (ev.i == null) continue;
    if (ev.e === 'ph' && ev.roll === 'pop') lastPop.set(ev.i, ev);
    else if (ev.e === 'spawn') {
      const pop = lastPop.get(ev.i);
      if (pop && ev.t - pop.t <= 1200) out.set(ev, pop);
      lastPop.delete(ev.i);
    }
  }
  return out;
}

export function eventView(ev, nm = null, pop = null) {
  if (ev.e === 'spawn') {
    const how = spawnHow(nm, pop);
    return { cls: 'ev-spawn', label: 'Spawned', text: [ev.lvl ? `level ${ev.lvl}` : '', how].filter(Boolean).join(': ') };
  }
  if (ev.e === 'death') {
    const by = ev.by ? `by ${ev.by}` : 'killer unknown';
    return { cls: 'ev-death', label: 'Killed', text: ev.who && ev.who !== 'you' ? `${by} (${WHO[ev.who] || ev.who})` : by };
  }
  if (ev.e === 'despawn') {
    // (2026-12-03) why it left, when the server could tell: the night ended (a night-only NM), nobody fought it for
    // its idle despawn time, or its weather ended; and how long it was up
    const up = ev.up ? ` after ${clock(ev.up)} up` : '';
    const why = {
      dawn: 'left at dawn (night-only NM)',
      idle: `left after ${clock(ev.idle)} with nobody fighting it`,
      weather: 'left when its weather ended',
    }[ev.why];
    return { cls: 'ev-despawn', label: 'Despawned', text: why || `gone without a kill${up}` };
  }
  if (ev.e === 'slain') {
    // (2026-12-06, user: "also show I die from this NM history") your character died to it
    return { cls: 'ev-slain', label: 'You died', text: `${ev.player || 'your character'} was defeated by it` };
  }
  if (ev.e === 'drop') {
    // (2026-12-05) one item the kill put in a treasure pool
    const to = ev.to ? ` to ${ev.to}${ev.mine === 0 ? ' (a bot)' : ''}` : '';
    return { cls: 'ev-drop', label: 'Drop', text: `${ev.item || 'an item'}${to}` };
  }
  const ph = ev.ph || 'its placeholder';
  const roll = {
    pop: [`${ph} killed: ${ev.name} will spawn`, 'ev-pop'],
    miss: [`${ph} killed: no luck this time`, 'ev-ph'],
    cooldown: [`${ph} killed: ${ev.name} is still cooling down`, 'ev-ph'],
    up: [`${ph} killed: ${ev.name} is up already`, 'ev-ph'],
  }[ev.roll] || [`${ph} killed`, 'ev-ph'];
  return { cls: roll[1], label: 'Placeholder', text: roll[0] };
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

// How many NMs came up (+) or went down (-) in each region since the last drawing of the world map: { region: n }.
export function worldDeltas(prev, cur) {
  const out = {};
  if (!prev) return out;
  for (const [region, t] of Object.entries(cur)) {
    const before = prev[region];
    if (before && before.up !== t.up) out[region] = t.up - before.up;
  }
  return out;
}

// Seconds before the map server writes the live NM file again (it writes every `every` s from `time`), or null when
// there is no fresh file to count from.
export function nextUpdateIn(live, now) {
  if (!live?.ok || !live.time) return null;
  const every = live.every || 10;
  if (now - live.time > every + 20) return null;
  return Math.max(0, live.time + every - now);
}

// (2026-12-06, user: "if the NM is spawned and we know its real-time location, move the green dot there; if it is
// ready to pop or the rest, keep the rough location") where the area map's NM marks stand: an up NM whose place the
// server sends has one mark, at that place (its first spawn area's entry stands for it; its other spawn dots are left
// out), every other NM one per spawn area. shown: [{i, c}] in drawing order, live: {NM index: [px, py]}. Returns
// [{sp, c, live}] (live: true at a live place). DOM-free (tested)
export function markSpots(shown, live) {
  const out = [];
  const seen = new Set();
  for (const sp of shown) {
    const at = live[sp.i];
    if (!at) {
      out.push({ sp, c: sp.c, live: false });
    } else if (!seen.has(sp.i)) {
      seen.add(sp.i);
      out.push({ sp, c: at, live: true });
    }
  }
  return out;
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
// (2026-12-06, user: "show red X on NM name once died and not win ever") it killed your character and you have
// never beaten it: a red cross after its name. DOM-free (tested)
export const isLost = (entry, died) => !isBeaten(entry) && (died || 0) > 0;
// (2026-12-06, user: "add kill times and die times on the NM column") after an NM's name: how many times you beat it
// (a green tick and the count) and how many times it killed you (a red cross and the count), each only when not 0.
// DOM-free (tested)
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

// (2.19.0, user 2026-12-04) every NM up now, whatever the filters, for the "Up now" list: sorted by region, area and
// name. regionOfZone(zone) and zoneNameOf(zone) name its place; keep(nm) says whether the filters show it (when not,
// the row says so). DOM-free (tested).
export function upNow(nms, states, keep, regionOfZone, zoneNameOf) {
  return (nms || []).filter((n) => states?.[n.i]?.s === 'up')
    .map((n) => ({ nm: n, st: states[n.i], region: regionOfZone(n.zone), area: zoneNameOf(n.zone), hidden: !keep(n) }))
    .sort((a, b) => a.region.localeCompare(b.region) || a.area.localeCompare(b.area) || a.nm.name.localeCompare(b.nm.name));
}

// When NM `i` came up, from the NM log (oldest first): the time of its last spawn with no kill or despawn after it,
// else null (it came up before the log's start). DOM-free (tested).
export function upSince(events, i) {
  for (let k = (events || []).length - 1; k >= 0; k -= 1) {
    const ev = events[k];
    if (ev.i !== i) continue;
    if (ev.e === 'spawn') return ev.t;
    if (ev.e === 'death' || ev.e === 'despawn') return null;
  }
  return null;
}

// does an NM pass the filters (f.done: 'all', 'todo' or 'beaten', with the checklist)
export function keepNm(nm, f, states, done) {
  if (f.exps && !f.exps.has(nm.exp)) return false;
  if (!f.kinds.has(nm.kind)) return false;
  if (f.upOnly && (states?.[nm.i]?.s !== 'up')) return false;
  if (f.done === 'todo' && isBeaten(done?.[nm.key])) return false;
  if (f.done === 'beaten' && !isBeaten(done?.[nm.key])) return false;
  if (f.q) {
    const q = f.q.toLowerCase();
    if (!nm.name.toLowerCase().includes(q) && !(nm.species || '').replace(/_/g, ' ').includes(q)) return false;
  }
  return true;
}

// ------------------------------------------------------------------ state
const saved = (() => {
  try { return JSON.parse(localStorage.getItem(STORE) || '{}'); } catch { return {}; }
})();
// (a link may name an area and an NM: #tab=nms&nmzone=100&nm=Jaggedy-Eared Jack)
const linked = new URLSearchParams(location.hash.slice(1));
const S = {
  cat: null, live: null, loading: false,
  sheet: null, // (2.25.0) the world map shown: 'main' (Vana'diel), 'east' (Aht Urhgan), null: where you are
  region: saved.region || "San d'Oria",
  zone: linked.get('nmzone') ? Number(linked.get('nmzone')) : (saved.zone ?? null),
  linkedNm: linked.get('nm') || null,
  map: 0,
  sel: null,
  q: '',
  kinds: new Set(saved.kinds || []),
  exps: new Set(saved.exps || []), // expansion ids shown (at first: those on your server)
  upOnly: false,
  areas: {}, // zone -> /api/nms/area answer
  checklist: {}, // NM key -> entry (/api/nms/checklist, kept in <kit>/nm_checklist.json)
  deaths: {}, // (2026-12-06) NM key -> how many times it killed your character (/api/nms/checklist, from the NM log)
  historyStamp: null, // (2026-12-05) the kill / drop history's stamp (/api/nms/events): a change reads the checklist again
  done: ['all', 'todo', 'beaten'].includes(saved.done) ? saved.done : 'all',
  // (2.85.0) each table's sorted column, null: its own order (nm-sort.js)
  sort: { area: savedSort(saved.sort?.area), up: savedSort(saved.sort?.up), found: savedSort(saved.sort?.found) },
  split: saved.split > 0 && saved.split < 1 ? saved.split : null, // (2.86.0) the bottom list's share of the board's height
  checkError: '',
  events: [], // the NM log, oldest first (/api/nms/events)
  eventsReason: null, // why there is no log, when there is none
  newEvents: new Set(), // keys of events that came since the last drawing (they flash once)
  logKind: ['all', 'spawn', 'death', 'drop', 'despawn', 'ph', 'slain'].includes(saved.logKind) ? saved.logKind : 'all',
  feed: saved.feed === 'log' ? 'log' : 'up', // (2.19.0) the right column's lower panel: the Up now list or the NM log
  prevWorld: null, // each region's NM counts at the last drawing of the world map (for the +1 / -1 animation)
  worldSig: '', // the filters at that drawing: a change of filters is not animated
  anims: {}, // region -> { d: +n / -n, start: performance.now() } while its animation runs
  animSig: '',
  clockOff: 0, // the monitor's clock minus this browser's, in seconds
  lastForce: 0, // when the countdown last asked for fresh data
  players: [], // (2.15.0) the real players logged in, with their floor and spot (/api/world, from app.js)
};

// (2.15.0, user 2026-12-04) where you are: app.js hands over /api/world's players at each refresh, each with its zone
// and, when the game's maps place it, "map" (the floor), "c" ([px, py] on the 512 picture) and "grid" ("G-8")
export function setNmPlayers(list) {
  S.players = Array.isArray(list) ? list : [];
  openYourArea();
}

// (2.21.0, user: "by default show the mini map of where user in") the first time the page knows the NM list and where
// you are, the NMs tab opens your area on your floor (as the You button does), unless a link named an area or you
// picked one already on this visit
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
  if (p.seen != null) return `Last seen: ${area}${p.grid ? ` ${p.grid}` : ''}, ${agoText(p.seen, now)}`; // (2.83.0)
  return `${many ? p.name : 'You'}: ${area}${p.grid ? ` ${p.grid}` : ''}`;
}

function store() {
  try {
    localStorage.setItem(STORE, JSON.stringify({ region: S.region, zone: S.zone, kinds: [...S.kinds], exps: [...S.exps], done: S.done, logKind: S.logKind, feed: S.feed, sort: S.sort, split: S.split }));
  } catch { /* storage blocked: keep it for this visit only */ }
}

const zoneName = (z) => S.cat?.zones[String(z)]?.name || `Area ${z}`;
const zoneHtml = (z) => dual(zoneName(z), areaJa(z)); // (2.10.0) both languages, the chosen one first
const regionOf = (z) => nmRegion(z, S.cat?.zones[String(z)]?.name);
const shown = () => (S.cat ? S.cat.nms.filter((n) => keepNm(n, S, S.live?.states, S.checklist)) : []);
const stateOf = (i) => S.live?.states?.[i] || null;
const entryOf = (n) => S.checklist[n.key] || null;
const lostTo = (n) => isLost(entryOf(n), S.deaths[n.key]);
const nameCell = (n) => `<td class="nm-name">${esc(n.name)}${tallyHtml(entryOf(n), S.deaths[n.key])}</td>`;
const doneBox = (n) => `<input type="checkbox" class="done-box" data-key="${esc(n.key)}"${isBeaten(entryOf(n)) ? ' checked' : ''} `
  + `aria-label="${esc(n.name)} beaten" title="${isBeaten(entryOf(n)) ? 'Beaten: untick to clear it (kills and drops)' : 'Tick when you have beaten it'}">`;

// (2.85.0) what each sortable column sorts an NM by; where: its grid squares (the area's table only), upFor: seconds
// it has been up (the Up now list only)
function sortValue(n, key, { where, upFor } = {}) {
  switch (key) {
    case 'done': return isBeaten(entryOf(n)) ? 1 : 0;
    case 'name': return n.name;
    case 'lvl': return n.lvl?.[0] != null ? [n.lvl[0], n.lvl[1]] : null;
    case 'area': return order(zoneName(n.zone), areaJa(n.zone))[0]; // (the name shown first)
    case 'how': return KIND_LABEL[n.kind];
    case 'ph': return phText(n, true);
    case 'added': return Date.parse(addedWhen(n, expOf(n.exp))?.date);
    case 'now': return stateRank(stateOf(n.i));
    case 'where': return where?.join(', ');
    case 'era': return n.retail;
    case 'yours': return n.yours !== n.retail ? n.yours : null; // ("same" goes last)
    case 'upfor': return upFor;
    default: return null;
  }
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

async function area(zone) {
  if (!S.areas[zone]) {
    const res = await fetch(`/api/nms/area?zone=${zone}`);
    S.areas[zone] = await res.json();
  }
  return S.areas[zone];
}

// ------------------------------------------------------------------ tiles and the live line
function drawTiles(list) {
  const c = { up: 0, soon: 0, ready: 0, cool: 0 };
  for (const n of list) {
    const st = stateOf(n.i);
    if (!st) continue;
    if (st.s === 'up') c.up += 1;
    else if (st.s === 'respawn' && st.left < 3600) c.soon += 1;
    else if (st.s === 'ready') c.ready += 1;
    else if (st.s === 'cooldown') c.cool += 1;
  }
  const areas = new Set(list.map((n) => n.zone)).size;
  // (2.19.0, user 2026-12-04: "make the summary number box bigger") full-size tiles with an icon, like the Bots tab's;
  // the Up now tile opens the Up now list (every NM up, the filters' hidden ones too)
  const tile = (icon, label, value, note, act) => `<div class="tile has-icon${act ? ' t-act' : ''}"${act ? ` data-act="${act}" role="button" tabindex="0" title="Show the list of every NM up now"` : ''}>`
    + `<svg class="t-icon ic-${icon}" viewBox="0 0 24 24" aria-hidden="true">${NM_TILE_ICONS[icon]}</svg>`
    + `<span class="t-label">${label}</span><span class="t-value">${value}</span><span class="t-note">${note}</span></div>`;
  const beaten = beatenCount(list, S.checklist);
  const upAll = S.live?.counts?.up ?? c.up;
  const upHidden = Math.max(0, upAll - c.up);
  $('#nm-tiles').innerHTML = [
    tile('shown', 'NMs shown', fmt(list.length), `in ${fmt(areas)} areas`),
    tile('beaten', 'Beaten', `${fmt(beaten)}<span class="t-of"> / ${fmt(list.length)}</span>`, S.done === 'all' ? 'your checklist' : `showing ${S.done === 'todo' ? 'to do' : 'beaten'} only`),
    tile('up', 'Up now', `${fmt(c.up)}${upHidden ? `<span class="t-of"> +${fmt(upHidden)}</span>` : ''}`,
      upHidden ? `${fmt(upHidden)} more outside your filters: see the list` : 'spawned on your server: see the list', 'up'),
    tile('soon', 'Within an hour', fmt(c.soon), 'their respawn timer ends'),
    tile('ready', 'Lottery: can pop', fmt(c.ready), 'no cooldown: kill the placeholder'),
    tile('cool', 'Lottery: cooling', fmt(c.cool), 'a placeholder cannot roll them yet'),
  ].join('');
}

// (2.19.0) the NMs tiles' icons (24 x 24 line drawings, tinted per tile in style.css: .t-icon.ic-<key>)
const NM_TILE_ICONS = {
  shown: '<path d="M12 3l8 4.5-8 4.5-8-4.5z"/><path d="M4 12l8 4.5 8-4.5M4 16.5L12 21l8-4.5"/>',
  beaten: '<circle cx="12" cy="12" r="8.5"/><path d="M8 12.3l2.7 2.7L16.2 9.5"/>',
  up: '<path d="M12 20V5M6 11l6-6 6 6"/>',
  soon: '<circle cx="12" cy="13" r="7.5"/><path d="M12 9v4l2.8 2M9.5 2.5h5"/>',
  ready: '<rect x="4" y="4" width="16" height="16" rx="3"/><circle cx="9" cy="9" r="1.1"/><circle cx="15" cy="15" r="1.1"/><circle cx="15" cy="9" r="1.1"/><circle cx="9" cy="15" r="1.1"/>',
  cool: '<path d="M7 3h10M7 21h10M8 3v2.5c0 2 4 4.5 4 6.5s-4 4.5-4 6.5V21M16 3v2.5c0 2-4 4.5-4 6.5s4 4.5 4 6.5V21"/>',
};

function drawLive() {
  const el = $('#nm-live');
  const l = S.live;
  if (!l) { el.textContent = 'Reading...'; el.className = 'nm-live off'; return; }
  if (l.live?.ok && !l.live.stale) {
    el.textContent = `NM timers: live from the game (${clock(l.live.age)} ago)`;
    el.title = 'The map server writes the state of every NM every 10 s while this tab is open, from its memory.';
    el.className = 'nm-live on';
  } else if (l.server_up === false) {
    const mode = l.mode === 2 ? 'real time: they keep running' : l.mode === 1 ? 'paused until the next start' : 'off: fresh timers at every start';
    el.textContent = l.db_error ? 'NM timers: none (server stopped, game database not answering)' : `NM timers: saved (server stopped; ${mode})`;
    el.title = l.db_error || '';
    el.className = 'nm-live off';
  } else if (featureMissing(l.features?.nm_status)) {
    el.textContent = 'NM timers: saved only (no live NM state from this server)';
    el.title = featureMissing(l.features.nm_status);
    el.className = 'nm-live off';
  } else {
    el.textContent = l.live?.ok ? `NM timers: ${clock(l.live.age)} old, waiting for the map server` : 'NM timers: waiting for the map server (up to 10 s)';
    el.title = '';
    el.className = 'nm-live warn';
  }
}

const DONE_LABEL = { all: 'All', todo: 'To do', beaten: 'Beaten' };
function drawDone() {
  $('#nm-done').innerHTML = Object.entries(DONE_LABEL).map(([k, label]) =>
    `<button data-done="${k}" class="${S.done === k ? 'on' : ''}" aria-pressed="${S.done === k}">${label}</button>`).join('');
  const msg = $('#nm-check-msg');
  msg.textContent = S.checkError;
  msg.hidden = !S.checkError;
}

function drawKinds() {
  const counts = {};
  for (const n of S.cat.nms) if (S.exps.has(n.exp)) counts[n.kind] = (counts[n.kind] || 0) + 1;
  $('#nm-kinds').innerHTML = S.cat.kinds.map((k) =>
    `<button data-kind="${k}" class="${S.kinds.has(k) ? 'on' : ''}" title="${esc(KIND_HELP[k])}">${esc(KIND_LABEL[k])} <span class="muted">${fmt(counts[k] || 0)}</span></button>`).join('');
}

// ------------------------------------------------------------------ expansions: the game's own Japanese logos
const expOf = (id) => S.cat.expansions.find((e) => e.id === id);
// When an NM came: a version update checked for this NM (n.added) over its expansion's release date.
export function addedWhen(n, exp) {
  if (n.added) return { date: n.added.date, update: n.added.update, source: n.added.source };
  return exp ? { date: exp.date, update: null, source: null } : null;
}
const addedCell = (n) => {
  const e = expOf(n.exp);
  return e ? `${expLogo(e, 'exp-logo tiny')}<span class="exp-when">${esc(addedWhen(n, e).date)}</span>` : '';
};
const expLogo = (e, cls) => (e.logo
  ? `<img class="${cls}" src="/api/logo?exp=${e.id}&lang=${lang()}" alt="${esc(order(e.en, e.ja)[0])}" title="${esc(dualText(e.en, e.ja))}">`
  : `<span class="${cls} exp-text" title="${esc(dualText(e.en, e.ja))}">${esc(order(e.en, e.ja)[0])}</span>`);

function drawExps() {
  const counts = {};
  for (const n of S.cat.nms) if (S.kinds.has(n.kind)) counts[n.exp] = (counts[n.exp] || 0) + 1;
  $('#nm-exps').innerHTML = S.cat.expansions.map((e) =>
    `<button data-exp="${e.id}" class="exp-chip${S.exps.has(e.id) ? ' on' : ''}" aria-pressed="${S.exps.has(e.id)}" title="${esc(dualText(e.en, e.ja))}, ${esc(e.date)}${e.on ? '' : ' (not on your server)'}">`
    + `${expLogo(e, 'exp-logo')}<span class="exp-name">${esc(order(e.en, e.ja)[0])} <span class="exp-date">${esc(e.date)}</span></span>`
    + `<span class="exp-count">${fmt(counts[e.id] || 0)} NMs${e.on ? '' : ' <b class="exp-off" title="This release is switched off on your server">off</b>'}</span></button>`).join('');
}

// ------------------------------------------------------------------ the world: a bubble per region

function drawWorld(list) {
  const byRegion = {};
  for (const n of list) {
    const r = regionOf(n.zone);
    const t = byRegion[r] || (byRegion[r] = { nms: 0, up: 0 });
    t.nms += 1;
    if (stateOf(n.i)?.s === 'up') t.up += 1;
  }
  // (2026-12-03) a region whose NMs came up or went down since the last drawing gets a pulse, a floating +1 / -1 and
  // its count rolling to the new number. Only the game's changes: a change of filters redraws without them.
  const sig = JSON.stringify([[...S.exps].sort(), [...S.kinds].sort(), S.q, S.upOnly, S.done]);
  const deltas = sig === S.worldSig ? worldDeltas(S.prevWorld, byRegion) : {};
  S.worldSig = sig;
  S.prevWorld = byRegion;
  // (the page redraws often: each animation is kept with its start, drawn again on every redraw from where it was,
  // until it ends; a filter change ends them all)
  const t0 = performance.now();
  if (sig !== S.animSig) S.anims = {};
  S.animSig = sig;
  for (const [region, d] of Object.entries(deltas)) S.anims[region] = { d, start: t0 };
  for (const [region, a] of Object.entries(S.anims)) if (t0 - a.start > ANIM_MS) delete S.anims[region];
  // (2.25.0, user 2026-12-05) two maps: Vana'diel, and Aht Urhgan's (east of Mindartia, the game's Near East map)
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
  // (2.12.0, user 2026-12-04) each nation's lands tinted in its colour, and its regions' bubbles in it (areas.js)
  if (!east) html += landsSvg(real ? WORLD_POS : POS, real ? 34 : 22);
  const legend = $('#nm-nations');
  if (!legend.childElementCount) legend.innerHTML = nationLegend();
  legend.classList.toggle('real-map', real);
  const places = east ? Object.entries(real ? EAST_POS : EAST_SKETCH)
    : real ? Object.entries(WORLD_POS).filter(([r]) => !EXTRA_POS[r] || byRegion[r]) : Object.entries(POS);
  if (!real && !east) for (const [region, at] of Object.entries(EXTRA_POS)) if (byRegion[region]) places.push([region, at]);
  places.sort((a, b) => isCapital(b[0]) - isCapital(a[0])); // (cities first, under the other bubbles)
  let names = ''; // (2.12.0) the names, drawn after every mark so that no bubble or crest hides one
  let rings = ''; // (2.15.0) the picked region's ring and your region's, drawn over every bubble
  for (const [region, [x, y]] of places) {
    const t = byRegion[region] || { nms: 0, up: 0 };
    // (2.12.0) a nation's city is a crest in its colour, named after its nation
    const capital = isCapital(region);
    const r = Math.max(capital ? 7 : 0, t.nms ? 4 + 10 * Math.sqrt(t.nms / most) : 2.5) * k;
    const sel = region === S.region ? ' sel' : '';
    const land = landOf(region);
    html += `<g class="w-region ${landClass(region)}${capital ? ' capital' : ''}${sel}${t.nms ? '' : ' empty'}" data-region="${esc(region)}" tabindex="0" role="button" aria-label="${esc(region)}: ${t.nms} NMs, ${t.up} up">`
      + `<title>${esc(dualText(region, regionJa(region)))}${land ? ` (${esc(NATION_TITLE[land])})` : ''}: ${t.nms} NMs${t.up ? `, ${t.up} up now` : ''}</title>`
      + (capital ? `<path d="${shieldPath(x, y - 0.12 * r, r)}" class="w-bubble"/>` : `<circle cx="${x}" cy="${y}" r="${r.toFixed(1)}" class="w-bubble"/>`);
    if (t.up) {
      const rr = r + 2.2 * k;
      // (all or nearly all up: a whole ring. An arc whose two ends almost meet has no settled centre, and the
      // browser drew it off to one side, as with "up now only" where every NM shown is up)
      // (2.12.0) drawn twice, a light halo under the green, so it stands apart from Windurst's colour
      let ring;
      if (t.up / t.nms > 0.98) ring = (cls) => `<circle cx="${x}" cy="${y}" r="${rr.toFixed(1)}" class="${cls}"/>`;
      else {
        const a = (t.up / t.nms) * 2 * Math.PI;
        const x2 = x + rr * Math.sin(a);
        const y2 = y - rr * Math.cos(a);
        ring = (cls) => `<path d="M ${x} ${(y - rr).toFixed(1)} A ${rr.toFixed(1)} ${rr.toFixed(1)} 0 ${a > Math.PI ? 1 : 0} 1 ${x2.toFixed(1)} ${y2.toFixed(1)}" class="${cls}"/>`;
      }
      html += ring('w-up-halo') + ring('w-up');
    }
    if (t.nms) {
      const bt = bubbleText(t.up, t.nms, r, real ? 9.5 : 7);
      html += `<text x="${x}" y="${(y + (capital ? 0.25 * r : 0) + bt.font * 0.35).toFixed(1)}" class="w-count" style="font-size: ${bt.font}px">${bt.text}</text>`;
    }
    const anim = S.anims[region];
    if (anim) {
      const way = anim.d > 0 ? 'plus' : 'minus';
      const late = `style="animation-delay: -${Math.round(t0 - anim.start)}ms"`;
      html += `<circle cx="${x}" cy="${y}" r="${r.toFixed(1)}" class="w-pulse ${way}" ${late}/>`
        + `<text x="${x}" y="${(y - r - 3 * k).toFixed(1)}" class="w-delta ${way}" ${late}>${anim.d > 0 ? '+' : '−'}${Math.abs(anim.d)}</text>`;
    }
    // (names near the edges are anchored inwards, so they are never cut off)
    const edge = x < size * 0.14 ? 'start' : x > size * 0.86 ? 'end' : 'middle';
    const [tx, ty, anchor] = (real && nameAt(region, x, y, r, k))
      || [edge === 'start' ? Math.max(2, x - r) : edge === 'end' ? Math.min(size - 2, x + r) : x, y + r * (capital ? 1.1 : 1) + 8 * k, edge];
    const label = real ? regionLabel(region, SHORT[region]) : region;
    names += `<text x="${tx.toFixed(1)}" y="${ty.toFixed(1)}" class="w-name${capital ? ' w-nation' : ''}${sel}" text-anchor="${anchor}">${esc(label)}</text>`;
    html += '</g>';
    // (2.15.0, user 2026-12-04) the region the small maps below belong to: a bold ring round its bubble, outside the
    // up ring; and where you are: a gold dashed ring further out with "you" over it
    const out = r + (capital ? 0.25 * r : 0);
    if (sel) {
      const rs = (out + 5 * k).toFixed(1);
      rings += `<circle cx="${x}" cy="${y}" r="${rs}" class="w-sel-halo"/><circle cx="${x}" cy="${y}" r="${rs}" class="w-sel-ring"/>`;
    }
    if (youRegions.has(region)) {
      // (a gold tag at the ring's upper right: region names sit under the bubbles)
      const ry = out + 9 * k;
      const away = S.players[0]?.seen != null; // (2.83.0) logged out: "LAST", the ring still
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
  // the button to the other map, with its NMs (and how many are up): Aht Urhgan's on the main map, the rest on its
  const there = Object.entries(byRegion).filter(([r]) => isEast(r) !== east);
  const thereNms = there.reduce((n, [, t]) => n + t.nms, 0);
  const thereUp = there.reduce((n, [, t]) => n + t.up, 0);
  html += sheetButton(east ? 'main' : 'east', { real, w: size, h: real ? 512 : 244,
    note: thereNms ? `${fmt(thereNms)} NMs${thereUp ? `, ${fmt(thereUp)} up` : ''}` : '',
    you: there.some(([r]) => youRegions.has(r)) });
  svg.innerHTML = html;
  bindSheetButtons(svg, (to) => { S.sheet = to; drawAll(); });
  $('#nm-worldmap').replaceChildren(svg);
  // the changed counts roll from the old number to the new one (not when the user asked for less motion)
  if (!Object.keys(deltas).length || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return;
  const start = performance.now();
  const rolls = Object.entries(deltas).map(([region, d]) => {
    const g = [...svg.querySelectorAll('.w-region')].find((el) => el.dataset.region === region);
    const t = byRegion[region];
    return { el: g?.querySelector('.w-count'), from: t.up - d, to: t.up, nms: t.nms };
  }).filter((x) => x.el);
  const step = (now) => {
    const p = Math.min(1, (now - start) / 900);
    const ease = 1 - (1 - p) ** 3;
    for (const x of rolls) {
      const up = Math.round(x.from + (x.to - x.from) * ease);
      x.el.textContent = up ? `${up}/${x.nms}` : String(x.nms);
    }
    if (p < 1 && svg.isConnected) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

const ANIM_MS = 3200; // how long a region's +1 / -1 shows (style.css: w-delta 3.2s, w-pulse 2 x 1.6s)

// ------------------------------------------------------------------ the NM log: what happened to NMs, newest first
// (2026-12-03, kenny-wong: "Kill tab is actually kill/despawned? Can separate them?") despawns have their own button
const LOG_KINDS = { all: 'All', spawn: 'Spawns', death: 'Kills', drop: 'Drops', despawn: 'Despawns', ph: 'Placeholders', slain: 'Your deaths' };
function drawLog() {
  const el = $('#nm-log');
  if (!el) return;
  const counts = { all: S.events.length, spawn: 0, death: 0, drop: 0, despawn: 0, ph: 0, slain: 0 };
  for (const ev of S.events) counts[ev.e] = (counts[ev.e] || 0) + 1;
  $('#nm-log-kinds').innerHTML = Object.entries(LOG_KINDS).map(([k, label]) =>
    `<button data-log="${k}" class="${S.logKind === k ? 'on' : ''}" aria-pressed="${S.logKind === k}">${label} <span class="muted">${fmt(counts[k])}</span></button>`).join('');
  const keep = (ev) => S.logKind === 'all' || ev.e === S.logKind;
  const pops = popsBySpawn(S.events);
  const list = S.events.filter(keep).slice(-150).reverse();
  if (!list.length) {
    el.innerHTML = `<li class="nm-log-empty">${esc(S.eventsReason || (S.events.length ? 'Nothing of this kind yet.' : 'Nothing has happened to an NM since the log started.'))}</li>`;
    return;
  }
  const now = Date.now() / 1000 + S.clockOff;
  el.innerHTML = list.map((ev) => {
    const v = eventView(ev, ev.i != null ? S.cat?.nms[ev.i] : null, pops.get(ev));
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

// (2.19.0, user 2026-12-04: "add a list of every up NM across all regions") the right column's lower panel has two
// tabs: Up now (every NM up, grouped by region, the filters' hidden ones marked) and the NM log
function drawFeed() {
  const tabs = $('#nm-feed-tabs');
  if (!tabs) return;
  const ups = upNow(S.cat.nms, S.live?.states, (n) => keepNm(n, { ...S, q: '', upOnly: false }, S.live?.states, S.checklist), regionOf, zoneName);
  const tab = (key, label, count) => `<button role="tab" data-feed="${key}" class="${S.feed === key ? 'on' : ''}" aria-selected="${S.feed === key}">${label} <span class="muted">${count}</span></button>`;
  tabs.innerHTML = tab('up', 'Up now', fmt(ups.length)) + tab('log', 'NM log', S.events.length ? `last ${fmt(S.events.length)}` : '');
  $('#nm-log-kinds').hidden = S.feed !== 'log';
  $('#nm-log').hidden = S.feed !== 'log';
  $('#nm-uplist').hidden = S.feed !== 'up';
  const note = $('#nm-up-note');
  const hidden = ups.filter((u) => u.hidden).length;
  note.hidden = S.feed !== 'up';
  note.textContent = !ups.length ? '' : `in ${fmt(new Set(ups.map((u) => u.region)).size)} regions${hidden ? `; ${fmt(hidden)} outside your filters (dimmed)` : ''}`
    + (S.live?.server_up === false ? '; saved when the server stopped' : '');
  if (S.feed === 'up') drawUpList(ups);
}

function drawUpList(ups) {
  const el = $('#nm-uplist');
  if (!ups.length) {
    const why = !S.live ? 'Reading...' : S.live.server_up === false && S.live.db_error ? S.live.db_error : 'No NM is up right now.';
    const html = `<p class="empty">${esc(why)}</p>`;
    if (el.dataset.drawn !== html) { el.innerHTML = html; el.dataset.drawn = html; }
    return;
  }
  // (while the server is stopped, up for as long as it was up when the map server last wrote the NMs' state)
  const stopped = S.live?.server_up === false && S.live?.live?.time;
  const now = stopped ? S.live.live.time : Date.now() / 1000 + S.clockOff;
  let html = '<table class="grid nm-up-table"><thead><tr><th class="done" data-sort="done" title="Beaten (tick to mark)">&#10003;</th><th data-sort="name">NM</th><th class="num" data-sort="lvl">Lv</th><th data-sort="area">Area</th><th data-sort="how">How</th><th data-sort="added" title="The release it came with (Japan)">Added</th><th data-sort="now">Now</th><th data-sort="upfor" title="How long ago it came up (from the NM log)">Up for</th></tr></thead><tbody>';
  // (2.85.0) sorted by a column: one list, without the region headings
  const upFor = (n) => {
    const since = upSince(S.events, n.i);
    return since != null ? Math.max(0, now - since) : null;
  };
  const rows = sortRows(ups, S.sort.up, (u, key) => sortValue(u.nm, key, { upFor: upFor(u.nm) }));
  let region = null;
  for (const u of rows) {
    const n = u.nm;
    if (!S.sort.up && u.region !== region) {
      region = u.region;
      const count = ups.filter((x) => x.region === region).length;
      html += `<tr class="nm-up-region" data-region="${esc(region)}"><th colspan="8">${dual(region, regionJa(region))} <span class="muted">${fmt(count)}</span></th></tr>`;
    }
    const st = stateText(u.st, n.kind);
    const up = upFor(n);
    const cls = [n.i === S.sel ? 'sel' : '', u.hidden ? 'filtered' : '', isBeaten(entryOf(n)) ? 'beaten' : '', lostTo(n) ? 'lost' : ''].filter(Boolean).join(' ');
    html += `<tr data-zone="${n.zone}" data-i="${n.i}" class="${cls}"${u.hidden ? ' title="Your filters (Added with / How they spawn / checklist) hide it on the maps and lists"' : ''}>`
      + `<td class="done">${doneBox(n)}</td>${nameCell(n)}<td class="num">${levelText(n.lvl)}</td><td>${zoneHtml(n.zone)}</td>`
      + `<td title="${esc(KIND_HELP[n.kind])}">${esc(KIND_LABEL[n.kind])}</td><td class="added">${addedCell(n)}</td><td class="${st.cls}">${esc(st.text)}</td>`
      + `<td class="muted">${up != null ? esc(clock(up)) : ''}</td></tr>`;
  }
  html += '</tbody></table>';
  if (el.dataset.drawn !== html) { el.innerHTML = html; el.dataset.drawn = html; }
  markHeads(el, S.sort.up);
}

// the countdown to the map server's next NM file, once a second while the NMs tab is open; at zero it asks at once
function tickNext() {
  const el = $('#nm-next');
  if (!el || el.closest('.view')?.hidden || !S.live) return;
  const now = Date.now() / 1000 + S.clockOff;
  const live = S.live.live;
  const left = S.live.server_up === false ? null : nextUpdateIn(live, now);
  if (left == null) {
    el.className = 'nm-next off';
    el.textContent = S.live.server_up === false ? 'map data: saved timers (server stopped)' : 'map data: waiting for the map server';
    return;
  }
  const every = live.every || 10;
  const frac = Math.min(1, Math.max(0, (every - left) / every));
  const ring = 2 * Math.PI * 6;
  el.className = 'nm-next on';
  el.innerHTML = `<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6" class="nx-track"/>`
    + `<circle cx="8" cy="8" r="6" class="nx-fill" stroke-dasharray="${(ring * frac).toFixed(2)} ${ring.toFixed(2)}"/></svg>`
    + `<span>${left > 0.5 ? `next map update in ${Math.ceil(left)} s` : 'updating...'}</span>`;
  el.title = `The map server writes every NM's state every ${every} s; last at ${new Date(live.time * 1000).toLocaleTimeString()}.`;
  if (left <= 0.5 && now - S.lastForce > 2) {
    S.lastForce = now;
    refreshNms();
  }
}

// ------------------------------------------------------------------ the region: one card per area, with its map
// (2026-12-06, user: "add placeholder current position in the mini map of NMs tab, also add NM position") where a game
// position (x, z) falls on an area map picture (512 x 512 pixels), as the game's map table puts it. DOM-free (tested)
export const mapPixel = (m, x, z) => [(x * m.scale) / 5 - m.offX, (-z * m.scale) / 5 - m.offY];
const phsOf = (i) => S.live?.phs?.[i] || [];
// (2026-12-06, user: "show its original name > NM name") a placeholder's label: its own name (from the server add-on,
// else the NM's only placeholder name) > the NM's name
export const phLabel = (n, name) => `${name || (n.ph?.length === 1 ? n.ph[0].name : 'Placeholder')} > ${n.name}`;

// The live marks on an area's small map (the region's cards): the dot of each up NM where it stands (dotsSvg leaves
// out its spawn dots), a small square where each of its placeholders does. Only for NMs with a spawn area on that map
// (the one the card shows).
function liveThumb(a, list) {
  const m = a?.maps?.find((mm) => mm.map === (a.maps[0]?.map ?? 0));
  if (!m) return '';
  let ph = '';
  let nms = '';
  for (const n of list) {
    if (!a.spawns.some((sp) => sp.i === n.i && sp.map === m.map)) continue;
    for (const [x, z] of phsOf(n.i)) {
      const [px, py] = mapPixel(m, x, z);
      ph += `<rect x="${px - 7}" y="${py - 7}" width="14" height="14" class="ph-now"/>`;
    }
    const st = stateOf(n.i);
    if (st?.s === 'up' && st.x != null) {
      const [px, py] = mapPixel(m, st.x, st.z);
      nms += `<circle cx="${px}" cy="${py}" r="17" class="here"/><circle cx="${px}" cy="${py}" r="9" class="dot s-up"/>`;
    }
  }
  return ph + nms;
}

function dotsSvg(zone, a, list, size) {
  const m = a.maps.find((mm) => mm.map === (a.maps[0]?.map ?? 0));
  if (!m) return '';
  const keep = new Set(list.map((n) => n.i));
  let html = '';
  for (const sp of a.spawns) {
    if (sp.map !== m.map || !keep.has(sp.i)) continue;
    const live = stateOf(sp.i);
    if (live?.s === 'up' && live.x != null) continue; // (2026-12-06) its dot stands where it is: liveThumb
    const st = stateText(live, S.cat.nms[sp.i].kind);
    html += `<circle cx="${sp.c[0]}" cy="${sp.c[1]}" r="${size}" class="dot ${st.cls}"/>`;
  }
  return html;
}

async function drawRegion(list) {
  const el = $('#nm-areas');
  const q = S.q.trim();
  if (q) {
    $('#nm-region-title').textContent = `Found: ${list.length} NM${list.length === 1 ? '' : 's'}`;
    el.dataset.drawn = '';
    el.style.gridTemplateColumns = ''; // (the mini maps' grid, 2.22.1)
    el.className = 'nm-found scroll';
    const found = sortRows(list, S.sort.found, sortValue); // (sorted before the cut at 300)
    el.innerHTML = list.length ? `<table class="grid"><thead><tr><th class="done" data-sort="done" title="Beaten (tick to mark)">&#10003;</th><th data-sort="name">NM</th><th class="num" data-sort="lvl">Lv</th><th data-sort="area">Area</th><th data-sort="how">How</th><th data-sort="added">Added</th><th data-sort="now">Now</th></tr></thead><tbody>${found.slice(0, 300).map((n) => {
      const st = stateText(stateOf(n.i), n.kind);
      return `<tr data-zone="${n.zone}" data-i="${n.i}" class="${isBeaten(entryOf(n)) ? 'beaten' : ''}${lostTo(n) ? ' lost' : ''}"><td class="done">${doneBox(n)}</td>${nameCell(n)}<td class="num">${levelText(n.lvl)}</td><td>${zoneHtml(n.zone)}</td><td>${esc(KIND_LABEL[n.kind])}</td><td class="added">${addedCell(n)}</td><td class="${st.cls}">${esc(st.text)}</td></tr>`;
    }).join('')}</tbody></table>` : '<p class="empty">No NM by that name with these filters.</p>';
    markHeads(el, S.sort.found);
    return;
  }
  $('#nm-region-title').innerHTML = dual(S.region, regionJa(S.region));
  el.className = 'nm-cards scroll';
  const zones = {};
  for (const n of list) if (regionOf(n.zone) === S.region) (zones[n.zone] = zones[n.zone] || []).push(n);
  const ids = areaOrder(Object.keys(zones).map(Number), (z) => S.cat.zones[String(z)], zoneName, regionOf);
  if (!ids.length) { el.innerHTML = '<p class="empty">No NMs here with these filters.</p>'; el.dataset.drawn = ''; el.style.gridTemplateColumns = ''; return; }
  // (every area's spawn data first, so the cards are drawn once, pictures and all: no flicker at each refresh)
  if (S.cat.maps_ok) await Promise.all(ids.filter((z) => S.cat.zones[String(z)]?.maps).map((z) => area(z).catch(() => null)));
  const html = ids.map((z) => {
    const up = zones[z].filter((n) => stateOf(n.i)?.s === 'up').length;
    const beaten = beatenCount(zones[z], S.checklist);
    const a = S.areas[z];
    const m = a?.maps?.[0];
    // (2.15.0) you are in this area: "you" on its card, and a gold mark on its small map when you are on that floor
    const you = S.players.some((p) => p.zone === z);
    const youDots = m ? playersOn(S.players, z, m.map).map((p) => `<circle cx="${p.c[0]}" cy="${p.c[1]}" r="16" class="you-dot${p.seen ? ' away' : ''}"/>`).join('') : '';
    const away = you && S.players[0].seen != null; // (2.83.0) logged out: the area you were in last
    const thumb = S.cat.maps_ok && m
      ? `<img src="${mapUrl(m.file, true)}" alt="" loading="lazy"><svg viewBox="0 0 512 512" aria-hidden="true">${dotsSvg(z, a, zones[z], 9)}<g class="live" data-zone="${z}"></g>${youDots}</svg>`
      : '<span class="muted">no map</span>';
    return `<button class="nm-card${z === S.zone ? ' sel' : ''}${you ? ' you-here' : ''}" data-zone="${z}">
      <div class="nm-thumb">${thumb}</div>
      <span class="nm-card-name">${you ? (away ? '<span class="you away" title="You were here when you logged out">you</span> ' : '<span class="you" title="You are here">you</span> ') : ''}${zoneHtml(z)}</span>
      <span class="nm-card-note">${zones[z].length} NM${zones[z].length === 1 ? '' : 's'}${up ? `, <b class="s-up">${up} up</b>` : ''}</span>
      ${beaten ? `<span class="nm-card-done${beaten === zones[z].length ? ' all' : ''}">&#10003; ${beaten}/${zones[z].length} beaten</span>` : ''}</button>`;
  }).join('');
  if (el.dataset.drawn !== html) { // (unchanged cards are left alone, pictures and all)
    el.innerHTML = html;
    el.dataset.drawn = html;
  }
  // (2026-12-06) the live marks move every 10 s: only their layer is drawn again, never the cards and pictures
  for (const g of el.querySelectorAll('.nm-thumb g.live')) {
    const z = Number(g.dataset.zone);
    const marks = liveThumb(S.areas[z], zones[z] || []);
    if (g.dataset.drawn !== marks) {
      g.innerHTML = marks;
      g.dataset.drawn = marks;
    }
  }
  fitRegionCards();
}

// ------------------------------------------------------------------ the area: its map and its NMs
// (2.16.0) the area map's zoom (map-zoom.js), back to the whole map when another picture is shown; mapPaint draws
// the marks again for the current view
const VIEW = { file: null, ...homeView() };
const PAINTED = homeView(); // the view the marks were last drawn for
let mapPaint = null;
let paintAsked = false;
let sliding = false;
// (2.17.4) while a drag goes on, the picture and the drawn marks only slide (no names placed again at every move,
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
    $('#nm-map').innerHTML = '<p class="empty">Click an area card (or an NM found by name) to see its map and NMs.</p>';
    $('#nm-floors').innerHTML = '';
    $('#nm-table tbody').innerHTML = '';
    $('#nm-count').textContent = '';
    drawDetail();
    return;
  }
  // (2026-12-03) an NM picked from the NM log or by name is shown even when the filters hide it
  const picked = S.sel != null ? S.cat.nms[S.sel] : null;
  const keepPicked = picked && picked.zone === z && !list.includes(picked) ? [picked] : [];
  const here = list.filter((n) => n.zone === z).concat(keepPicked).sort((a, b) => (a.lvl?.[0] ?? 999) - (b.lvl?.[0] ?? 999) || a.name.localeCompare(b.name));
  $('#nm-area-title').innerHTML = zoneHtml(z);
  $('#nm-count').textContent = `${here.length}`;
  const a = S.cat.maps_ok ? await area(z) : { maps: [], spawns: [] };
  if (a.zone !== z && S.cat.maps_ok) return;
  if (!a.maps.some((m) => m.map === S.map)) S.map = a.maps[0]?.map ?? 0;
  $('#nm-floors').innerHTML = a.maps.length > 1
    ? a.maps.map((m, k) => `<button data-map="${m.map}" class="${m.map === S.map ? 'on' : ''}">Map ${esc(m.label ?? String(k + 1))}`
      + `${S.players.some((p) => p.zone === z && p.map === m.map) ? (S.players[0].seen ? ' <span class="you away" title="You were on this map when you logged out">last seen</span>' : ' <span class="you" title="You are on this map">you</span>') : ''}</button>`).join('') : '';

  const spawnsOf = {};
  for (const sp of a.spawns) (spawnsOf[sp.i] = spawnsOf[sp.i] || []).push(sp);

  // the table
  const gridsOf = (i) => [...new Set((spawnsOf[i] || []).map((sp) => sp.grid).filter(Boolean))];
  const rows = sortRows(here, S.sort.area, (n, key) => sortValue(n, key, { where: gridsOf(n.i) }));
  markHeads($('#nm-table'), S.sort.area);
  $('#nm-table tbody').innerHTML = rows.map((n) => {
    const st = stateText(stateOf(n.i), n.kind);
    const where = gridsOf(n.i);
    const cls = [n.i === S.sel ? 'sel' : '', isBeaten(entryOf(n)) ? 'beaten' : '', lostTo(n) ? 'lost' : ''].filter(Boolean).join(' ');
    return `<tr data-i="${n.i}" class="${cls}"><td class="done">${doneBox(n)}</td>${nameCell(n)}<td class="num">${levelText(n.lvl)}</td>`
      + `<td title="${esc(KIND_HELP[n.kind])}">${esc(KIND_LABEL[n.kind])}</td><td class="ph" title="${esc(phText(n))}">${esc(phText(n, true))}</td><td class="added">${addedCell(n)}</td><td class="${st.cls}">${esc(st.text)}</td>`
      + `<td>${esc(where.slice(0, 3).join(', '))}${where.length > 3 ? '...' : ''}</td><td class="rule" title="${esc(n.retail)}">${esc(n.retail)}</td>`
      + `<td class="rule yours${n.yours !== n.retail ? ' changed' : ''}" title="${esc(n.yours)}">${n.yours !== n.retail ? esc(n.yours) : '<span class="muted">same</span>'}</td></tr>`;
  }).join('') || '<tr><td colspan="10" class="empty">No NMs here with these filters.</td></tr>';

  // the map
  const m = a.maps.find((mm) => mm.map === S.map);
  if (!m) {
    $('#nm-map').innerHTML = `<p class="empty">${S.cat.maps_ok ? 'The game has no map of this area.' : 'Map pictures need the FFXI client folder (ffxi_client_dir in the kit config).'}</p>`;
  } else {
    const keep = new Set(here.map((n) => n.i));
    const shown = a.spawns.filter((sp) => sp.map === m.map && keep.has(sp.i));
    // (the selected NM's name is placed first, so it keeps the best spot)
    shown.sort((p, q) => (q.i === S.sel) - (p.i === S.sel));
    const labelOf = (i) => `${isBeaten(entryOf(S.cat.nms[i])) ? '✓ ' : ''}${lostTo(S.cat.nms[i]) ? '✗ ' : ''}${S.cat.nms[i].name}`;
    const yous = playersOn(S.players, z, m.map);
    const youName = (p) => (p.seen ? `Last seen ${agoText(p.seen)}` : S.players.length > 1 ? p.name : 'You');
    // where each up NM stands now (the live position, on the map its spawn area is on): its dot and name move there
    const now = {};
    for (const n of here) {
      const st = stateOf(n.i);
      if (st?.s !== 'up' || st.x == null || !(spawnsOf[n.i] || []).some((sp) => sp.map === m.map)) continue;
      now[n.i] = mapPixel(m, st.x, st.z);
    }
    const spots = markSpots(shown, now);
    if (VIEW.file !== m.file) Object.assign(VIEW, homeView(), { file: m.file });
    // (2.16.0) the marks are drawn at their places in the zoomed view (map-zoom.js), at their usual size on screen,
    // and drawn again each time the view changes
    const paint = () => {
      const P = (c) => project(VIEW, c);
      const youBoxes = yous.map((p) => { const [x, y] = P(p.c); return { x: x - 12, y: y - 26, w: Math.max(24, youName(p).length * 7.5 + 4), h: 38 }; });
      // (2026-12-06) the placeholders standing on this map, labelled with the NMs' names in one go, so neither covers
      // the other: [{n, x, y, text}]
      const phs = [];
      for (const n of here) {
        if (!(spawnsOf[n.i] || []).some((sp) => sp.map === m.map)) continue;
        for (const [x0, z0, name] of phsOf(n.i)) {
          const [x, y] = P(mapPixel(m, x0, z0));
          phs.push({ n, x, y, text: phLabel(n, name) });
        }
      }
      const labels = placeLabels(spots.map(({ sp, c }) => { const [x, y] = P(c); return { x, y, text: labelOf(sp.i), big: sp.i === S.sel }; })
        .concat(phs.map((ph) => ({ x: ph.x, y: ph.y, text: ph.text }))), 512, 6.6, 13, youBoxes);
      let shapes = '';
      let marks = '';
      // the spawn areas stay where they are; each NM's dot and name stand at its spot (live when it is up)
      for (const sp of shown) {
        if (!sp.poly) continue;
        const st = stateText(stateOf(sp.i), S.cat.nms[sp.i].kind);
        shapes += `<polygon points="${sp.poly.map((pt) => P(pt).join(',')).join(' ')}" class="area ${st.cls}${sp.i === S.sel ? ' sel' : ''}" data-i="${sp.i}"/>`;
      }
      spots.forEach(({ sp, c, live }, k) => {
        const n = S.cat.nms[sp.i];
        const st = stateText(stateOf(sp.i), n.kind);
        const sel = sp.i === S.sel ? ' sel' : '';
        const lb = labels[k];
        const [cx, cy] = P(c);
        marks += `<g class="mark ${st.cls}${sel}${isBeaten(entryOf(n)) ? ' beaten' : ''}${lostTo(n) ? ' lost' : ''}${live ? ' live' : ''}" data-i="${sp.i}">`
          + (lb.line ? `<line x1="${lb.line[0]}" y1="${lb.line[1]}" x2="${lb.line[2]}" y2="${lb.line[3]}" class="leader"/>` : '')
          + (live ? `<circle cx="${cx}" cy="${cy}" r="${sel ? 10.5 : 8.5}" class="here"/>` : '')
          + `<circle cx="${cx}" cy="${cy}" r="${sel ? 7 : 5}" class="dot"/>`
          + `<text x="${lb.tx}" y="${lb.ty}" text-anchor="${lb.anchor}" class="label">${esc(labelOf(sp.i))}</text>`
          + (live ? `<title>${esc(n.name)} is here now (${stateOf(sp.i)?.hpp ?? '?'}% HP)</title>` : '') + '</g>';
      });
      // (2026-12-06) where each lottery NM's placeholders stand now: pink squares with "placeholder > NM", under the
      // NMs' marks (the picked NM's larger), on the map its spawn area is on; a click picks the NM
      let phMarks = '';
      phs.forEach((ph, k) => {
        const lb = labels[spots.length + k];
        const sel = ph.n.i === S.sel;
        const r = sel ? 5.5 : 4;
        phMarks += `<g class="ph-now${sel ? ' sel' : ''}" data-i="${ph.n.i}">`
          + (lb.line ? `<line x1="${lb.line[0]}" y1="${lb.line[1]}" x2="${lb.line[2]}" y2="${lb.line[3]}" class="leader"/>` : '')
          + `<rect x="${ph.x - r}" y="${ph.y - r}" width="${2 * r}" height="${2 * r}"/>`
          + `<text x="${lb.tx}" y="${lb.ty}" text-anchor="${lb.anchor}" class="ph-label">${esc(ph.text)}</text>`
          + `<title>${esc(ph.text)}: the placeholder is here now</title></g>`;
      });
      // (2.15.0) you: a gold dot with a pulsing ring and your name, on top of everything (clicks go through to the NMs)
      for (const p of yous) {
        const [x, y] = P(p.c);
        if (p.seen) { marks += youMarkAway(x, y, p); continue; } // (2.83.0) logged out: where you were last
        marks += `<g class="you-mark"><circle cx="${x}" cy="${y}" r="12" class="you-pulse"/><circle cx="${x}" cy="${y}" r="6.5" class="you-dot"/>`
          + `<text x="${x}" y="${y - 12}" class="you-label">${esc(youName(p))}</text>`
          + `<title>${esc(p.name)} is here${p.grid ? ` (${p.grid})` : ''}</title></g>`;
      }
      const box = $('#nm-map .nm-mapbox');
      if (!box) return;
      const svg = box.querySelector('svg');
      svg.innerHTML = shapes + phMarks + marks;
      svg.style.transform = '';
      Object.assign(PAINTED, { z: VIEW.z, x: VIEW.x, y: VIEW.y });
      box.querySelector('img').style.transform = pictureTransform(VIEW);
      box.classList.toggle('zoomed', VIEW.z > 1);
      box.querySelector('.nm-zoom-level').textContent = zoomText(VIEW);
    };
    const img = $('#nm-map img');
    if (!img || img.dataset.file !== String(m.file) || img.dataset.v !== String(S.cat.map_v)) {
      // (2.16.0) the small picture first (the area's card already loaded it), then the full one (from an HD map pack,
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

// items on the open card, by slug, for the hover details
const CARD_ITEMS = {};

const itemIcon = (it, cls = 'iicon') => (it.icon && it.id ? `<img class="${cls}" src="/api/item/icon?id=${it.id}" alt="" loading="lazy">` : '');

// (2026-12-05) a lottery NM's placeholders: "Damselfly (Lv 21-22)"; with short = names only (the list's column)
export function phText(n, short = false) {
  return (n.ph || []).map((p) => (short || !p.lvl ? p.name : `${p.name} (Lv ${levelText(p.lvl)})`)).join(', ');
}

// (2026-12-05) a drop's chance on retail and on this world (the drop rate in RULES, no Treasure Hunter); the
// title gives it with TH1 to TH4
// (2026-12-08) an item or set rolled more than once a kill (it.rolls, world_monitor_nms.py detail): each roll's
// chances; "100% + 10%" when they differ, else the one chance
export function ratesText(list) {
  return list.every((r) => r === list[0]) ? rateText(list[0]) : list.map(rateText).join(' + ');
}
const rollsOf = (it, k) => (it.rolls?.length > 1 ? it.rolls.map((r) => (k === 'yours' ? r.yours ?? r.rate : r[k])) : [k === 'yours' ? it.yours ?? it.rate : it[k]]);

export function thText(it) {
  return (it.th || []).map((r, k) => `TH${k + 1} ${it.rolls?.length > 1 ? ratesText(it.rolls.map((x) => x.th[k])) : rateText(r)}`).join(', ');
}

export function chanceCells(it) {
  if (it.rate == null) return '<td class="num"></td><td class="num"></td>';
  const retail = rollsOf(it, 'rate');
  const yours = rollsOf(it, 'yours');
  const th = thText(it);
  return `<td class="num muted">${ratesText(retail)}</td>`
    + `<td class="num${yours.some((r, k) => r !== retail[k]) ? ' changed' : ''}"${th ? ` title="With Treasure Hunter: ${th}"` : ''}>${ratesText(yours)}</td>`;
}

// (2026-12-07) what an item is used for (world_monitor_nms.py uses_of): one line each, the same NPC in many areas
// on one line ("Traded to Relic in 16 areas"); a pop names the NM as a link that opens its card
export function usesLines(uses, link = esc) { // link: how a name to look up is written (the item box: a wiki link)
  const out = [];
  const trades = new Map();
  for (const u of uses || []) {
    if (u.k === 'trade') {
      // (2.79.0) one NPC in many areas shares a line only when its trades read the same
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

// (2.79.0, user 2026-12-20: "add the short summary" of what a trade is for) one line from a use's summary
// (world_monitor_nms.py _trade_summary): the quest, what goes with the item, what it gives. Names in the chosen
// language. "" when the script shows none. tradeSummary is the plain text; tradeSummaryHtml (2.80.0, user: "[Brown
// Belt] should be highlighted and link to item equip data") makes each item a highlighted link: pointing at it shows its
// hover box (gear, the client's text), clicking opens its BG-Wiki page.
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

// (2026-12-08) where to get a pop item (world_monitor_nms.py sources_of): one line each; the fishing spots on one
// line ("Fishing in 3 areas", the areas in its title)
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

// (2026-12-08) the card's Pop item line: each item its ??? or NPC takes, pointing at it shows what it is and where to
// get it, clicking opens its BG-Wiki page; a key item it needs is a link too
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

// (2026-12-08) an item or set the server rolls more than once a kill (listed again, as King Behemoth's
// Abjurations): "x2" tag; the chance of at least one, from each roll's chance in %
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
    + `<td>${badges}</td>${chanceCells(it)}`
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
      ? sourcesLines(it.sources).map((l) => `<div>${l}</div>`).join('') : "<div>Not in the server's data: see its BG-Wiki page</div>"}</div>` : '')
    + (it.uses?.length ? `<div class="itip-uses"><div class="muted">Used for</div>${usesLines(it.uses).map((l) => `<div>${l}</div>`).join('')}</div>` : '')
    + (it.link ? '<div class="itip-rate">Click it to open its BG-Wiki page</div>' : '')
    + (it.rate != null ? `<div class="itip-rate">Chance a kill: ${ratesText(rollsOf(it, 'yours'))} on your world`
      + `${rollsOf(it, 'yours').some((r, k) => r !== rollsOf(it, 'rate')[k]) ? ` (retail ${ratesText(rollsOf(it, 'rate'))})` : ''}`
      + `${it.rolls?.length > 1 ? `<br>Rolled ${it.rolls.length} times a kill, so at least one ${rateText(atLeastOnce(rollsOf(it, 'yours')))}` : ''}`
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
  if (!d.drops.length) return '<p class="hint">No drops in the zone data.</p>';
  const got = new Set(entry?.drops || []);
  let rows = '';
  for (const dr of d.drops) {
    if (!dr.group) { rows += itemRow(dr, false, got); continue; }
    rows += `<tr class="grp${dr.items.some((x) => x.key) ? ' key' : ''}"><td class="star">${dr.items.some((x) => x.key) ? '&#9733;' : ''}</td>`
      + `<td colspan="2">One of these${rollsMark(dr)}</td>${chanceCells(dr)}<td></td></tr>`;
    rows += dr.items.slice().sort((a, b) => (b.key - a.key) || b.rate - a.rate).map((x) => itemRow(x, true, got)).join('');
  }
  const rule = `${d.drop_rule ?? 'Monster item drops'} x${d.drop_rate ?? 1}`;   // (2.58.1) NMs can have their own rate
  return `<table class="grid drops"><thead><tr><th></th><th>Drop</th><th></th><th class="num" title="Chance a kill on retail (one item of a group shares the group's chance)">Retail</th>`
    + `<th class="num" title="Chance a kill on your world: ${rule} (RULES), without Treasure Hunter. Point at a chance for TH1 to TH4">Yours</th>`
    + `<th class="got" title="Tick the drops you got">Got</th></tr></thead><tbody>${rows}</tbody></table>`
    + `<p class="hint">Yours: ${rule} in RULES, without Treasure Hunter; point at a chance to see it with TH1 to TH4.</p>`;
}

// (2026-12-05) an NM's kills and drops, newest first, from the NM log (kept for good in <kit>/nm_history.json)
const WHEN = (t) => new Date(t * 1000).toLocaleString([], { year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
// (2026-12-06, user: "mark how many times I die in NM info") the card's Your deaths line: how many times, and when
// the last was; '' while the history is not read yet. DOM-free (tested)
export function deathsText(h) {
  if (!h) return '';
  if (!h.death_count) return '<span class="muted">none yet</span>';
  const last = h.deaths?.[0];
  return `<span class="s-died">${fmt(h.death_count)} time${h.death_count === 1 ? '' : 's'}</span>${last ? ` <span class="muted">(last ${esc(WHEN(last.t))})</span>` : ''}`;
}

// (2.84.0, user 2026-12-22: "For each NM, your deaths and kills should also log the job/subjob and my lv at that
// time") your character's jobs at a kill or death: "WAR75/NIN37"; the name first when it is not `shownName` (a party
// bot's kill); from the travel history (logged before 2.84.0) only the main job. '' without them. DOM-free (tested)
export function jobsHtml(you, shownName = '') {
  if (!you || !you.job) return '';
  const main = `${you.job}${you.lvl ?? ''}`;
  const text = you.sub ? `${main}/${you.sub}${you.slvl || ''}` : main;
  const title = you.from === 'trail' ? 'Your level and main job then, from the travel history (the support job is logged from World monitor 2.84.0 on)'
    : `${you.name || 'You'}: ${you.sub ? `main job ${main}, support job ${you.sub}${you.slvl || ''}` : `${main}, no support job`}`;
  const who = you.name && you.name !== shownName ? `${esc(you.name)} ` : '';
  return ` <span class="nm-jobs${you.from === 'trail' ? ' guess' : ''}" title="${esc(title)}">${who}${esc(text)}</span>`;
}

export function historyHtml(h, shown = 10) {
  if (!h) return '';
  const kills = (h.kills || []).slice(0, shown).map((k) => `<li class="${k.mine ? 'mine' : ''}"><time>${esc(WHEN(k.t))}</time>`
    + `<span>${k.by ? `by ${esc(k.by)}` : 'killer unknown'}${k.who && k.who !== 'you' ? ` <span class="muted">(${esc(WHO[k.who] || k.who)})</span>` : ''}`
    + `${jobsHtml(k.you, k.by)}</span></li>`).join('');
  const drops = (h.drops || []).slice(0, shown).map((x) => `<li class="${x.mine ? 'mine' : ''}"><time>${esc(WHEN(x.t))}</time>`
    + `<span>${x.item ? `<img class="iicon" src="/api/item/icon?id=${x.item}" alt="" loading="lazy">` : ''}${esc(x.name)}`
    + `${x.to ? ` <span class="muted">to ${esc(x.to)}${x.mine ? '' : ' (a bot)'}</span>` : ''}</span></li>`).join('');
  // (2026-12-06) your deaths to it: when, and which of your characters
  const deaths = (h.deaths || []).slice(0, shown).map((x) => `<li class="died"><time>${esc(WHEN(x.t))}</time><span>${esc(x.player || 'you')}${jobsHtml(x.you, x.player)}</span></li>`).join('');
  const more = (n, all) => (all > n ? `<li class="muted">and ${fmt(all - n)} more</li>` : '');
  return `<h4 class="nm-h4">History <span class="hint">from the NM log: kills, what dropped and your deaths to it, with your job and level then; your kills and drops are marked on your checklist by themselves</span></h4>`
    + '<div class="nm-history">'
    + `<div><h5>Kills <span class="muted">${fmt(h.kill_count || 0)}${h.kill_count ? `, yours ${fmt(h.mine_count || 0)}` : ''}</span></h5>`
    + `${kills ? `<ul>${kills}${more(shown, h.kill_count || 0)}</ul>` : '<p class="hint">None seen yet.</p>'}</div>`
    + `<div><h5>Drops <span class="muted">${fmt(h.drop_count || 0)}</span></h5>`
    + `${drops ? `<ul>${drops}${more(shown, h.drop_count || 0)}</ul>` : '<p class="hint">None seen yet (drops are logged from the add-on of 2.26.0 on).</p>'}</div>`
    + `<div><h5>Your deaths <span class="muted">${fmt(h.death_count || 0)}</span></h5>`
    + `${deaths ? `<ul>${deaths}${more(shown, h.death_count || 0)}</ul>` : '<p class="hint">None seen yet (logged from the add-on of 2.28.0 on).</p>'}</div>`
    + '</div>';
}

// the NM's base stats as the map server works them out (family ranks, main and sub job grades, level)
export function statsHtml(st) {
  const lv = st.lvl ? (st.lvl[0] === st.lvl[1] ? `Lv ${st.lvl[0]}` : `Lv ${st.lvl[0]}-${st.lvl[1]}`) : '';
  const cells = st.names.map((name, k) => {
    const v = st.lo[k] === st.hi[k] ? `${st.lo[k]}` : `${st.lo[k]}-${st.hi[k]}`;
    return `<div class="nm-stat"><span class="nm-stat-name">${name}</span><span class="nm-stat-v">${v}</span>`
      + `${st.ranks ? `<span class="nm-stat-rank" title="The family's rank in ${name}">${esc(st.ranks[k] || '')}</span>` : ''}</div>`;
  }).join('');
  return `<h4 class="nm-h4">Stats <span class="hint">base stats at ${lv}, worked out as the map server does (family rank, job grades, level)${st.rate !== 1 ? `, NM stats x${st.rate}` : ''}; the small letter is the family's rank</span></h4>`
    + `<div class="nm-stats">${cells}</div>`;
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
    + ' <span class="muted" title="A kill by you, your squad or your pet in the NM log marks it, and a drop to you ticks the item">(marked by itself when you kill it)</span></span></div>';
}

function drawDetail(spawnsOf = {}) {
  lastSpawnsOf = spawnsOf;
  const el = $('#nm-detail');
  const n = S.sel != null ? S.cat?.nms[S.sel] : null;
  // (2.20.0) the picked NM's column opens only while an NM of the shown area is picked (its close button or Esc closes
  // it); the map keeps its size, the middle column gets narrower
  const open = !!n && n.zone === S.zone;
  const pick = el.closest('.nm-pick');
  if (pick.hidden === open) {
    pick.hidden = !open;
    $('.nm-board').classList.toggle('picking', open);
  }
  if (!open) { el.innerHTML = ''; delete el.dataset.nm; return; }
  const d = DETAILS[n.i];
  if (!d) loadDetail(n.i);
  const photo = PHOTOS[n.i];
  const st = stateOf(n.i);
  const s = stateText(st, n.kind);
  const where = [...new Set((spawnsOf[n.i] || []).map((sp) => sp.grid).filter(Boolean))];
  const row = (k, v) => (v ? `<dt>${k}</dt><dd>${v}</dd>` : '');
  const hp = (() => {
    if (st?.s === 'up' && st.maxhp) return `${fmt(st.maxhp)} <span class="muted">(live, ${st.hpp}% now)</span>`;
    if (d?.hp) return `${fmt(d.hp)} <span class="muted">(zone data)</span>`;
    return d ? '<span class="muted">worked out by the game from its level and family</span>' : '';
  })();
  const behave = d ? [...d.behave.map((b) => ({ aggressive: 'Aggressive', links: 'Links', true_detection: 'True sight and sound' }[b] || b)),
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
  const figure = photo?.src
    ? `<figure class="nm-photo" data-key="${esc(photo.src)}"><a href="${esc(photo.page)}" target="_blank" rel="noopener noreferrer"><img src="${esc(photo.src)}" referrerpolicy="no-referrer" alt="${esc(n.name)}"></a>`
      + `<figcaption>Photo: <a href="${esc(photo.page)}" target="_blank" rel="noopener noreferrer">FFXIclopedia</a> (CC BY-SA)</figcaption></figure>`
    : `<figure class="nm-photo none" data-key="${photo === undefined ? 'wait' : 'none'}"><span>${photo === undefined ? 'Looking for a photo...' : 'No photo'}</span></figure>`;
  // (the photo is kept as it is while it does not change, so the refresh every few seconds never makes it flicker)
  const oldFigure = el.querySelector('.nm-photo');
  const keepFigure = oldFigure && el.dataset.nm === String(n.i)
    && oldFigure.dataset.key === (photo?.src || (photo === undefined ? 'wait' : 'none')) ? oldFigure : null;
  el.dataset.nm = String(n.i);
  el.innerHTML = `<div class="nm-card-top">${keepFigure ? '<i class="ph-slot"></i>' : figure}<div class="nm-card-info">
    <h3 class="nm-dname">${esc(n.name)} <span class="kind-badge k-${n.kind}">${esc(KIND_LABEL[n.kind])}</span></h3>
    ${checkBar(n, d)}
    <dl class="nm-dl">
      ${row('Now', s.text ? `<span class="${s.cls}">${esc(s.text)}</span>${st?.src === 'saved' ? ' <span class="muted">(saved timer)</span>' : ''}` : '')}
      ${row('Your deaths', deathsText(d?.history))}
      ${row('Level', esc(levelText(n.lvl)))}
      ${row('HP', hp)}
      ${row('MP', d?.mp ? fmt(d.mp) : '')}
      ${row('Family', esc((n.species || '').replace(/_/g, ' ')))}
      ${row('Job', d?.jobs?.length ? `${esc(d.jobs.join(' / '))}${d.job_default ? ' <span class="muted">(not set in the zone data: the game default)</span>' : ''}`
    : esc((n.jobs || []).map((j) => j.toUpperCase()).join(' / ')))}
      ${row('Behaviour', esc(behave.join(', ')))}
      ${row('Added', added)}
      ${row('Placeholder', esc(phText(n)))}
      ${row('Respawn', esc(n.respawn || ''))}
      ${row('Where', esc(where.join(', ')) || (n.placed ? '' : `<span class="muted">${n.kind === 'unused' ? 'nowhere: it never spawns' : 'placed by a script'}</span>`))}
      ${row('How (yours)', esc(n.yours))}
      ${row('Pop item', popHtml(d?.pops))}
      ${row('Era default', n.retail !== n.yours ? esc(n.retail) : '')}
      ${row('Notes', esc((n.notes || []).join('; ')))}
      ${row('Restart', n.kept ? 'its timer or cooldown is kept when the server restarts' : '')}
      ${row('Mob id', esc((n.ids || []).join(', ')))}
    </dl></div></div>
    ${d?.stat ? statsHtml(d.stat) : ''}
    ${n.on ? '' : '<p class="hint">Not on your server (its expansion or content is off in RULES, or the area is closed).</p>'}
    <h4 class="nm-h4">Drops <span class="hint">&#9733; = key drop: equipment, a weapon or a Rare item</span></h4>
    ${d ? dropsHtml(d, entryOf(n)) : '<p class="hint">Reading...</p>'}
    ${d ? historyHtml(d.history) : ''}
    ${d?.steal?.length ? `<p class="nm-steal"><span class="muted">Steal:</span> ${d.steal.map((x) => { CARD_ITEMS[x.slug] = x; return `<span class="isteal" data-item="${esc(x.slug)}">${itemIcon(x)}${esc(x.name)}</span>`; }).join(', ')}</p>` : ''}
    ${d ? `<p class="nm-links">More: <a href="${esc(d.links.bgwiki)}" target="_blank" rel="noopener noreferrer">BG-Wiki</a> &middot; <a href="${esc(d.links.ffxiclopedia)}" target="_blank" rel="noopener noreferrer">FFXIclopedia</a></p>` : ''}`;
  if (keepFigure) { el.querySelector('.ph-slot').replaceWith(keepFigure); return; }
  el.querySelector('.nm-photo img')?.addEventListener('error', (e) => {
    e.target.closest('.nm-photo').classList.add('none');
    e.target.closest('.nm-photo').innerHTML = '<span>No photo</span>';
  });
}

// ------------------------------------------------------------------ drawing and asking
// (2.15.0) "You: La Theine Plateau G-8" beside the search: opens your area on your floor
function drawYou() {
  const el = $('#nm-you');
  const many = S.players.length > 1;
  el.hidden = !S.players.length;
  const html = S.players.map((p, k) => `<button class="nm-you-btn${p.seen ? ' away' : ''}" data-k="${k}" title="${p.seen ? `Show where ${esc(p.name)} was when you logged out` : `Show ${esc(p.name)}'s area and where ${many ? 'they are' : 'you are'} on its map`}">`
    + `<span class="nm-you-dot" aria-hidden="true"></span>${esc(youText(p, many, zoneName(p.zone)))}</button>`).join('');
  if (el.dataset.drawn !== html) {
    el.innerHTML = html;
    el.dataset.drawn = html;
  }
}

async function drawAll() {
  if (!S.cat) return;
  drawYou();
  const list = shown();
  drawTiles(list);
  drawLive();
  drawExps();
  drawDone();
  drawKinds();
  drawWorld(list);
  drawLog();
  drawFeed();
  tickNext();
  await drawRegion(list);
  await drawArea(list);
}

const getJson = async (url) => (await fetch(url)).json();

export async function refreshNms() {
  const first = !S.cat && !S.loading;
  if (first) S.loading = true;
  // the NM log since the newest event kept (a second back, as two events can share a second; kept ones are skipped)
  const since = S.events.length ? S.events[S.events.length - 1].t - 1 : 0;
  // (2.10.8) the list, the checklist, the states and the log are asked side by side: one after another, each waiting
  // for the one before, they added up on the tab's first open
  const [cat, checklist, live, log] = await Promise.allSettled([
    first ? getJson('/api/nms') : null,
    first ? getJson('/api/nms/checklist') : null,
    getJson('/api/nms/live'),
    getJson(`/api/nms/events?since=${since}`),
  ]);
  try {
    if (first) {
      S.loading = false;
      if (cat.status !== 'fulfilled') throw cat.reason;
      S.cat = cat.value;
      S.checklist = (checklist.status === 'fulfilled' && checklist.value.nms) || {};
      S.deaths = (checklist.status === 'fulfilled' && checklist.value.deaths) || {};
      if (!S.kinds.size) S.cat.open_world.forEach((k) => S.kinds.add(k));
      if (S.zone != null) S.region = regionOf(S.zone);
      if (S.linkedNm) S.sel = S.cat.nms.find((n) => n.zone === S.zone && n.name === S.linkedNm)?.i ?? null;
      if (!S.exps.size) S.cat.expansions.filter((e) => e.on).forEach((e) => S.exps.add(e.id));
      openYourArea();
      if (S.asked) { pickZone(S.asked.zone, S.asked.i); S.asked = null; }
    }
    if (!S.cat) return;
    if (live.status !== 'fulfilled') throw live.reason;
    S.live = live.value;
    if (S.live.now) S.clockOff = S.live.now - Date.now() / 1000;
    if (log.status === 'fulfilled') { // (the log is extra: the rest still draws without it)
      const added = mergeEvents(S.events, log.value.events);
      // (2026-12-05) new kills or drops in the history: the checklist (marked by itself) and the open NM's history
      if (log.value.history != null && log.value.history !== S.historyStamp) {
        const firstStamp = S.historyStamp == null;
        S.historyStamp = log.value.history;
        if (!firstStamp) await refreshHistory();
      }
      if (since) added.forEach((k) => S.newEvents.add(k)); // (the first load does not flash)
      S.eventsReason = featureMissing(S.live.features?.nm_events) || log.value.reason || null;
    }
    // (1.17.0) the list is asked once: when the RULES behind its times change (a server started with a new Timed NM
    // wait), ask for it again, so Retail / Yours never show the old times
    if (S.live.settings && JSON.stringify(S.live.settings) !== JSON.stringify(S.cat.settings)) {
      const fresh = await (await fetch('/api/nms')).json();
      S.cat = { ...fresh, settings: S.live.settings };
    }
  } catch {
    S.loading = false;
    S.live = null;
  }
  drawAll();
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

function pickZone(z, i = null) {
  S.picked = true;
  S.zone = z;
  S.region = regionOf(z);
  S.sel = i;
  S.map = 0;
  if (i != null && S.areas[z]) {
    const sp = S.areas[z].spawns.find((s) => s.i === i && s.map != null);
    if (sp) S.map = sp.map;
  }
  store();
  drawAll();
}

// The world and area maps are square, so their sizes come from the board's size. (2.22.0, user 2026-12-04: the sizes
// dragged into place in a 2844 x 1412 window, a board of 2808 x 1058: world map 649, area map 549, picked NM 673, kept
// as shares of it) The world map's column: 61.34% of the board's height (the region's mini maps under it), at most 31% of
// its width. The area map at the top of the middle column with the NM list beside it: 51.9% of the height (the Up now
// list / NM log under it keeps the rest), and small enough that the list keeps 360 px beside it while the picked NM's
// column is open. That column (23.66% of the window) pushes the middle only on a board 1564 px or wider (a window of
// 1600 px; narrower, it lies over the middle: style.css). boardW / boardH: the board's inner size. DOM-free (tested).
// (2.86.0, a player's feedback: "the bottom list has a short height") feed: the share of the board's height you gave the
// Up now list / NM log by dragging the bar above it, or null for the size above; the area map then gets the rest.
const AREA_CHROME = 37 + 16 + 12; // the area panel's head and padding, the gap under it
export const AREA_LEAST = 160;    // the smallest area map a drag leaves
const FEED_LEAST = 90;            // and the shortest list: its tabs and a row or two

// the list's share when the area map is made `area` px on a board boardH px high. DOM-free (tested).
export function feedShare(boardH, area) {
  const size = Math.max(AREA_LEAST, Math.min(area, boardH - AREA_CHROME - FEED_LEAST));
  return (boardH - AREA_CHROME - size) / boardH;
}

export function boardSizes(boardW, boardH, feed = null) {
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, Math.round(v)));
  const world = clamp(Math.min(boardW * 0.31, boardH * 0.6134), 300, 760);
  let area = feed == null
    ? clamp(Math.min(boardH * 0.519, boardH - AREA_CHROME - 200), 260, 760) // (200: the feed)
    : clamp(Math.min(boardH * (1 - feed) - AREA_CHROME, boardH - AREA_CHROME - FEED_LEAST), AREA_LEAST, 900);
  const pick = boardW >= 1564 ? clamp((boardW + 36) * 0.2366, 460, 800) + 12 : 0;    // the picked NM's column, a gap
  const room = boardW - world - 12 - pick - 16 - 360;                                       // a gap, the map's padding, the list
  if (area > room) area = Math.min(area, Math.max(240, room)); // (never larger than asked)
  return { world, area };
}

// (2.22.1, user: "ensure 8 minimap no need to scroll") the region's mini maps: the number of columns and the map size
// that show at least `want` cards without scrolling in a w x h box, the maps as big as that allows (more columns when
// the size is the same, so the row is filled). chrome: a card's height besides its map (name, beaten line, padding,
// border); a card is 14 px wider than its map. A box too small even for 56 px maps keeps 56 px ones and scrolls.
// DOM-free (tested).
export function cardFit(w, h, chrome, gap = 6, want = 8) {
  let best = null;
  for (let cols = 4; cols <= 10; cols++) {
    const rows = Math.ceil(want / cols);
    const size = Math.floor(Math.min((w - (cols - 1) * gap) / cols - 14, (h - (rows - 1) * gap) / rows - chrome));
    if (!best || size >= best.size) best = { cols, size };
  }
  if (best.size < 56) return { cols: Math.max(1, Math.floor((w + gap) / (56 + 14 + gap))), size: 56 };
  return best;
}

// The mini map cards sized by cardFit from the cards as drawn (whether any has a beaten line) and the room the region
// panel has under the world map; the narrow layout (one panel under another) keeps the stylesheet's own grid.
function fitRegionCards() {
  const el = $('#nm-areas');
  if (!el) return;
  const cards = el.classList.contains('nm-cards') ? el.querySelectorAll('.nm-card') : [];
  const col = $('.nm-col-world');
  if (!cards.length || !col || getComputedStyle(col).display === 'contents' || el.closest('.view')?.hidden) {
    el.style.gridTemplateColumns = '';
    return;
  }
  const cs = getComputedStyle(el);
  const w = el.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
  const h = el.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
  let chrome = 0;
  for (const c of cards) chrome = Math.max(chrome, c.offsetHeight - (c.querySelector('.nm-thumb')?.offsetHeight || 0));
  const { cols, size } = cardFit(w, h, chrome, parseFloat(cs.rowGap) || 6);
  el.style.gridTemplateColumns = `repeat(${cols}, ${size + 14}px)`;
}

// the board's inner size, or null while the tab is hidden or the panels are one under another
function boardRoom() {
  const board = $('.nm-board');
  if (!board || board.closest('.view')?.hidden) return null;
  const cs = getComputedStyle(board);
  const w = board.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
  const h = board.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
  return w < 900 ? null : { board, w, h }; // (narrower: the stylesheet's narrow layout)
}

function fitNmBoard() {
  const room = boardRoom();
  if (!room) return;
  const { board, w, h } = room;
  board.classList.toggle('nm-own-height', S.split != null);
  const { world, area } = boardSizes(w, h, S.split);
  const view = board.closest('.view-nms');
  view.style.setProperty('--wm', `${world}px`);
  view.style.setProperty('--am', `${area}px`);
  fitRegionCards();
}

// (2.86.0) the bar between the area panel and the Up now list / NM log: drag it, or the arrow keys on it, to share the
// height between them; a double click (or Enter) puts the usual size back. The share is kept, so it follows the window.
function setupSplit() {
  const bar = $('#nm-split');
  // the area map as it is drawn now (the board may hold it narrower than asked)
  const areaNow = () => $('#nm-map').offsetWidth - 16;
  const sizeTo = (area) => {
    const room = boardRoom();
    if (!room) return;
    S.split = feedShare(room.h, area);
    fitNmBoard();
  };
  const reset = () => {
    S.split = null;
    store();
    fitNmBoard();
  };
  let drag = null;
  bar.addEventListener('pointerdown', (e) => {
    if (e.button !== 0) return;
    e.preventDefault();
    drag = { y: e.clientY, area: areaNow() };
    bar.setPointerCapture(e.pointerId);
    bar.classList.add('dragging');
  });
  bar.addEventListener('pointermove', (e) => { if (drag && e.clientY !== drag.y) { drag.moved = true; sizeTo(drag.area + e.clientY - drag.y); } });
  const end = () => {
    if (drag?.moved) store(); // (a click alone changes nothing)
    drag = null;
    bar.classList.remove('dragging');
  };
  bar.addEventListener('pointerup', end);
  bar.addEventListener('pointercancel', end);
  bar.addEventListener('dblclick', reset);
  bar.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') return reset();
    const step = { ArrowUp: -24, ArrowDown: 24 }[e.key];
    if (!step) return;
    e.preventDefault();
    sizeTo(areaNow() + step);
    store();
  });
}

export function setupNms() {
  setupSplit();
  window.addEventListener('wm-lang', () => { if (S.cat) drawAll(); }); // (2.10.0) EN / JA: draw again
  new ResizeObserver(fitNmBoard).observe($('.nm-board'));
  new ResizeObserver(fitRegionCards).observe($('#nm-areas')); // (2.22.1) the region panel's room changes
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
  $('#nm-up').addEventListener('change', (e) => { S.upOnly = e.target.checked; drawAll(); });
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
  // (2026-12-07) a drop that pops another NM: its name opens that NM's card
  $('#nm-detail').addEventListener('click', (e) => {
    const a = e.target.closest('[data-goto-i]');
    if (!a) return;
    e.preventDefault();
    $('#tip').hidden = true;
    pickZone(Number(a.dataset.gotoZone), Number(a.dataset.gotoI));
  });
  // (2.102.0) an NM named in the item box of the Character page: its card, once the list is here
  window.addEventListener('wm-open-nm', (e) => { if (S.cat) pickZone(e.detail.zone, e.detail.i); else S.asked = e.detail; });
  // (2.20.0) closing the picked NM's column
  const closePick = () => { S.sel = null; drawAll(); };
  $('#nm-pick-close').addEventListener('click', closePick);
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && S.sel != null && !$('.view-nms').hidden && !$('.nm-pick').hidden) closePick();
  });
  // an item's details while the mouse is on it (drops and steal)
  $('#nm-detail').addEventListener('mousemove', showItemTip);
  $('#nm-detail').addEventListener('mouseleave', () => { $('#tip').hidden = true; });
  $('#nm-kinds').addEventListener('click', (e) => {
    const b = e.target.closest('[data-kind]');
    if (!b) return;
    if (e.shiftKey || e.ctrlKey) { S.kinds.clear(); S.kinds.add(b.dataset.kind); } // only this kind
    else if (S.kinds.has(b.dataset.kind)) S.kinds.delete(b.dataset.kind);
    else S.kinds.add(b.dataset.kind);
    store();
    drawAll();
  });
  // (2.85.0) a column header sorts its table: click, or Enter / space on it (the focus stays on the header)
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
  sortBy($('#nm-uplist'), 'up');
  sortBy($('#nm-areas'), 'found');
  const pickRegion = (e) => {
    const g = e.target.closest('[data-region]');
    if (!g || (e.type === 'keydown' && e.key !== 'Enter' && e.key !== ' ')) return;
    e.preventDefault();
    S.region = g.dataset.region;
    S.q = '';
    $('#nm-q').value = '';
    store();
    drawAll();
  };
  $('#nm-worldmap').addEventListener('click', pickRegion);
  $('#nm-worldmap').addEventListener('keydown', pickRegion);
  $('#nm-areas').addEventListener('click', async (e) => {
    if (checklistClick(e)) return;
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
    S.q = '';
    $('#nm-q').value = '';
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
    drawAll();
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
  // (2.19.0) the Up now / NM log tabs, the Up now tile, and an NM in the Up now list opens it on its map
  const showFeed = (feed) => {
    S.feed = feed;
    store();
    drawAll();
  };
  $('#nm-feed-tabs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-feed]');
    if (b) showFeed(b.dataset.feed);
  });
  const upTile = (e) => {
    const t = e.target.closest('[data-act="up"]');
    if (!t || (e.type === 'keydown' && e.key !== 'Enter' && e.key !== ' ')) return;
    e.preventDefault();
    showFeed('up');
    $('.nm-log-panel').scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  };
  $('#nm-tiles').addEventListener('click', upTile);
  $('#nm-tiles').addEventListener('keydown', upTile);
  $('#nm-uplist').addEventListener('click', async (e) => {
    if (checklistClick(e)) return;
    const t = e.target.closest('tr[data-i]');
    if (!t) return;
    const z = Number(t.dataset.zone);
    if (S.cat.maps_ok) await area(z).catch(() => null);
    pickZone(z, Number(t.dataset.i));
  });
  setInterval(tickNext, 1000);
  setInterval(tickVanaClock, 1000);
  tickVanaClock();
}

// (2.67.0) the game clock beside the live line, from the monitor's clock (S.clockOff: its offset from this browser's)
function tickVanaClock() {
  const el = $('#nm-vclock');
  if (!el || el.closest('.view')?.hidden) return;
  el.textContent = `Vana'diel ${vanaClock(Date.now() / 1000 + (S.clockOff || 0)).text}`;
}
