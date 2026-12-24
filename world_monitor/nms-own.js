// What the NMs tab has of its own (nms.js is shared: core_files.json): the live state of every NM (/api/nms/live, every
// 5 s while the tab is open: up with its HP and place, the respawn countdown, a lottery NM's cooldown; while the server
// is off, the timers nm_timers.lua saved), the Up now list, the times and chances under your RULES, and its words.
// The words and sums of the states: nm-state.js.
// (nms.js reads the names below while it loads, so this file uses nms.js's only inside its functions)
import { regionJa, dual } from './lang.js';
import { $, esc, fmt } from './me-format.js';
import { featureMissing } from './monitor-state.js';
import { countText, eventText, mapPixel, markSpots, nextUpdateIn, phLabel, popsBySpawn, stateRank, stateText, upNow, upSince, worldDeltas } from './nm-state.js';
import { markHeads, sortRows } from './nm-sort.js';
import { clock, levelText } from './nm-text.js';
import { KIND_HELP, KIND_LABEL, S, addedCell, area, doneBox, drawAll, entryOf, isBeaten, keepNm, lostTo, nameCell, pickZone, ratesText, refreshNms, regionOf, rollsOf, sortValue as sharedSortValue, store, thText, zoneHtml, zoneName } from './nms.js';

export { eventText };

export const DATA = 'zone data';             // where an NM's level, HP, job and drops come from
export const ITEM_DATA = "server's data";    // and where an item comes from
export const UNUSED_HELP = 'In the zone data, but the server never makes it: it has no spot there, or nothing spawns it';
export const NO_MAPS = 'Map pictures need the FFXI client folder (ffxi_client_dir in the kit config).';
export const WHO = { you: 'you', bot: 'a bot', squad: 'your squad', pet: 'a pet', mob: 'a monster' };
export const MARKED_BY = 'A kill by you, your squad or your pet in the NM log marks it, and a drop to you ticks the item';
export const HISTORY_FROM = 'from the NM log: kills, what dropped and your deaths to it';
export const statsNote = (st) => `worked out as the map server does (family rank, job grades, level)${st.rate !== 1 ? `, NM stats x${st.rate}` : ''}`;

// ------------------------------------------------------------------ the state kept, and the tables that sort
export const SORTS = ['area', 'up', 'found'];
export const ownState = (saved) => ({
  live: null, // the newest /api/nms/live answer
  upOnly: false,
  eventsReason: null, // why there is no log, when there is none
  feed: saved.feed === 'log' ? 'log' : 'up', // (2.19.0) the lower panel: the Up now list or the NM log
  prevWorld: null, // each region's NM counts at the last drawing of the world map (for the +1 / -1 animation)
  worldSig: '', // the filters at that drawing: a change of filters is not animated
  anims: {}, // region -> { d: +n / -n, start: performance.now() } while its animation runs
  animSig: '',
  lastForce: 0, // when the countdown last asked for fresh data
});
export const ownSaved = () => ({ feed: S.feed });

const stateOf = (i) => S.live?.states?.[i] || null;
const wordsOf = (n) => stateText(stateOf(n.i), n.kind);
const isUp = (n) => stateOf(n.i)?.s === 'up';
export const shows = (n) => !S.upOnly || isUp(n); // (the "up now only" box)

// ------------------------------------------------------------------ the Now column, and the times under your RULES
export const STATE_COL = { key: 'now', label: 'Now' };
export function stateCell(n) {
  const st = wordsOf(n);
  return `<td class="${st.cls}">${esc(st.text)}</td>`;
}
// (after the spawn rule of the zone data: the one under your RULES)
export const ruleCells = (n) => `<td class="rule yours${n.yours !== n.retail ? ' changed' : ''}" title="${esc(n.yours)}">${n.yours !== n.retail ? esc(n.yours) : '<span class="muted">same</span>'}</td>`;
// upFor: seconds it has been up (the Up now list only)
export function sortValue(n, key, { upFor } = {}) {
  switch (key) {
    case 'now': return stateRank(stateOf(n.i));
    case 'era': return n.retail;
    case 'yours': return n.yours !== n.retail ? n.yours : null; // ("same" goes last)
    case 'upfor': return upFor;
    default: return null;
  }
}

// ------------------------------------------------------------------ tiles, releases and the live line
export const TILE_ICONS = {
  up: '<path d="M12 20V5M6 11l6-6 6 6"/>',
  soon: '<circle cx="12" cy="13" r="7.5"/><path d="M12 9v4l2.8 2M9.5 2.5h5"/>',
  ready: '<rect x="4" y="4" width="16" height="16" rx="3"/><circle cx="9" cy="9" r="1.1"/><circle cx="15" cy="15" r="1.1"/><circle cx="15" cy="9" r="1.1"/><circle cx="9" cy="15" r="1.1"/>',
  cool: '<path d="M7 3h10M7 21h10M8 3v2.5c0 2 4 4.5 4 6.5s-4 4.5-4 6.5V21M16 3v2.5c0 2-4 4.5-4 6.5s4 4.5 4 6.5V21"/>',
};
export function tiles(list) {
  const c = { up: 0, soon: 0, ready: 0, cool: 0 };
  for (const n of list) {
    const st = stateOf(n.i);
    if (!st) continue;
    if (st.s === 'up') c.up += 1;
    else if (st.s === 'respawn' && st.left < 3600) c.soon += 1;
    else if (st.s === 'ready') c.ready += 1;
    else if (st.s === 'cooldown') c.cool += 1;
  }
  const upAll = S.live?.counts?.up ?? c.up;
  const upHidden = Math.max(0, upAll - c.up);
  return [
    // (the Up now tile opens the Up now list: every NM up, the filters' hidden ones too)
    ['up', 'Up now', `${fmt(c.up)}${upHidden ? `<span class="t-of"> +${fmt(upHidden)}</span>` : ''}`,
      upHidden ? `${fmt(upHidden)} more outside your filters: see the list` : 'spawned on your server: see the list',
      { cls: ' t-act', attrs: ' data-act="up" role="button" tabindex="0" title="Show the list of every NM up now"' }],
    ['soon', 'Within an hour', fmt(c.soon), 'their respawn timer ends'],
    ['ready', 'Lottery: can pop', fmt(c.ready), 'no cooldown: kill the placeholder'],
    ['cool', 'Lottery: cooling', fmt(c.cool), 'a placeholder cannot roll them yet'],
  ];
}

export const expOff = (e) => (e.on ? { title: '', html: '' }
  : { title: ' (not on your server)', html: ' <b class="exp-off" title="This release is switched off on your server">off</b>' });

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

// ------------------------------------------------------------------ the world map: how many are up in each region
const ANIM_MS = 3200; // how long a region's +1 / -1 shows (style.css: w-delta 3.2s, w-pulse 2 x 1.6s)

export function worldMarks(list) {
  const byRegion = {};
  for (const n of list) {
    const r = regionOf(n.zone);
    const t = byRegion[r] || (byRegion[r] = { nms: 0, up: 0 });
    t.nms += 1;
    if (isUp(n)) t.up += 1;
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

  // what one region's bubble at (x, y) with radius r gets (k: the map's scale)
  const region = (name, { x, y, r, k }) => {
    const t = byRegion[name] || { nms: 0, up: 0 };
    const out = { aria: `, ${t.up} up`, title: t.up ? `, ${t.up} up now` : '', count: countText(t.up, t.nms) };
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
      out.ring = ring('w-up-halo') + ring('w-up');
    }
    const anim = S.anims[name];
    if (anim) {
      const way = anim.d > 0 ? 'plus' : 'minus';
      const late = `style="animation-delay: -${Math.round(t0 - anim.start)}ms"`;
      out.over = `<circle cx="${x}" cy="${y}" r="${r.toFixed(1)}" class="w-pulse ${way}" ${late}/>`
        + `<text x="${x}" y="${(y - r - 3 * k).toFixed(1)}" class="w-delta ${way}" ${late}>${anim.d > 0 ? '+' : '\u2212'}${Math.abs(anim.d)}</text>`;
    }
    return out;
  };

  // after the NMs of the regions on the other map
  const note = (regions) => {
    const up = regions.reduce((sum, r) => sum + (byRegion[r]?.up || 0), 0);
    return up ? `, ${fmt(up)} up` : '';
  };

  // the changed counts roll from the old number to the new one (not when the user asked for less motion)
  const drawn = (svg) => {
    if (!Object.keys(deltas).length || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return;
    const start = performance.now();
    const rolls = Object.entries(deltas).map(([name, d]) => {
      const g = [...svg.querySelectorAll('.w-region')].find((el) => el.dataset.region === name);
      const t = byRegion[name];
      return { el: g?.querySelector('.w-count'), from: t.up - d, to: t.up, nms: t.nms };
    }).filter((x) => x.el);
    const step = (now) => {
      const p = Math.min(1, (now - start) / 900);
      const ease = 1 - (1 - p) ** 3;
      for (const x of rolls) x.el.textContent = countText(Math.round(x.from + (x.to - x.from) * ease), x.nms);
      if (p < 1 && svg.isConnected) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  };
  return { region, note, drawn };
}

// ------------------------------------------------------------------ the NM log
// (2026-12-03, kenny-wong: "Kill tab is actually kill/despawned? Can separate them?") despawns have their own button
export const LOG_KINDS = { all: 'All', spawn: 'Spawns', death: 'Kills', drop: 'Drops', despawn: 'Despawns', ph: 'Placeholders', slain: 'Your deaths' };
export const logEmpty = (some) => S.eventsReason || (some ? 'Nothing of this kind yet.' : 'Nothing has happened to an NM since the log started.');
export const popsOf = (events) => popsBySpawn(events);
export const dropTo = (x) => (x.to ? ` <span class="muted">to ${esc(x.to)}${x.mine ? '' : ' (a bot)'}</span>` : '');

// (2.19.0, user 2026-12-04: "add a list of every up NM across all regions") the right column's lower panel has two
// tabs: Up now (every NM up, grouped by region, the filters' hidden ones marked) and the NM log
function drawFeed() {
  const tabs = $('#nm-feed-tabs');
  if (!tabs) return;
  const ups = upNow(S.cat.nms, S.live?.states, (n) => keepNm(n, { ...S, q: '' }, S.checklist), regionOf, zoneName);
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
  const rows = sortRows(ups, S.sort.up, (u, key) => sharedSortValue(u.nm, key, { upFor: upFor(u.nm) }));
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

// ------------------------------------------------------------------ the area maps: where each NM and placeholder is now
export const spotClass = (n) => wordsOf(n).cls;
const phsOf = (i) => S.live?.phs?.[i] || [];
// (2026-12-06) up at a known place: its dot stands where it is (liveThumb), not on its spawn areas
export function moved(i) {
  const st = stateOf(i);
  return st?.s === 'up' && st.x != null;
}
export function cardNote(list) {
  const up = list.filter(isUp).length;
  return up ? `, <b class="s-up">${up} up</b>` : '';
}

// The live marks on an area's small map (the region's cards): the dot of each up NM where it stands (its spawn dots are
// left out), a small square where each of its placeholders does. Only for NMs with a spawn area on that map (the one
// the card shows).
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
    if (moved(n.i)) {
      const st = stateOf(n.i);
      const [px, py] = mapPixel(m, st.x, st.z);
      nms += `<circle cx="${px}" cy="${py}" r="17" class="here"/><circle cx="${px}" cy="${py}" r="9" class="dot s-up"/>`;
    }
  }
  return ph + nms;
}
// (2026-12-06) the live marks move every 10 s: only their layer (over the spawn dots, under you) is drawn again, never
// the cards and pictures
export function cardsDrawn(el, zones) {
  for (const card of el.querySelectorAll('.nm-card')) {
    const svg = card.querySelector('.nm-thumb svg');
    if (!svg) continue;
    let g = svg.querySelector('g.live');
    if (!g) {
      g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
      g.setAttribute('class', 'live');
      svg.insertBefore(g, svg.querySelector('.you-dot'));
    }
    const z = Number(card.dataset.zone);
    const marks = liveThumb(S.areas[z], zones[z] || []);
    if (g.dataset.drawn !== marks) {
      g.innerHTML = marks;
      g.dataset.drawn = marks;
    }
  }
}

// the area map: an up NM's dot and name where it stands now, and where each lottery NM's placeholders are: pink squares
// with "placeholder > NM", under the NMs' marks (the picked NM's larger); a click picks the NM. Both on the map its
// spawn area is on.
export function areaMarks(shown, here, spawnsOf, m) {
  const onMap = here.filter((n) => (spawnsOf[n.i] || []).some((sp) => sp.map === m.map));
  const now = {};
  for (const n of onMap) {
    const st = stateOf(n.i);
    if (moved(n.i)) now[n.i] = mapPixel(m, st.x, st.z);
  }
  const spots = markSpots(shown, now).map((spot) => {
    if (!spot.live) return spot;
    return { ...spot, live: `${S.cat.nms[spot.sp.i].name} is here now (${stateOf(spot.sp.i)?.hpp ?? '?'}% HP)` };
  });
  const more = (P) => onMap.flatMap((n) => phsOf(n.i).map(([x0, z0, name]) => {
    const [x, y] = P(mapPixel(m, x0, z0));
    const text = phLabel(n, name);
    const draw = (lb) => {
      const sel = n.i === S.sel;
      const r = sel ? 5.5 : 4;
      return `<g class="ph-now${sel ? ' sel' : ''}" data-i="${n.i}">`
        + (lb.line ? `<line x1="${lb.line[0]}" y1="${lb.line[1]}" x2="${lb.line[2]}" y2="${lb.line[3]}" class="leader"/>` : '')
        + `<rect x="${x - r}" y="${y - r}" width="${2 * r}" height="${2 * r}"/>`
        + `<text x="${lb.tx}" y="${lb.ty}" text-anchor="${lb.anchor}" class="ph-label">${esc(text)}</text>`
        + `<title>${esc(text)}: the placeholder is here now</title></g>`;
    };
    return { x, y, text, draw };
  }));
  return { spots, more };
}

// ------------------------------------------------------------------ chances: retail's, and yours under your RULES
export const chances = (it) => rollsOf(it, (r) => r.yours ?? r.rate);
const retailChances = (it) => rollsOf(it, (r) => r.rate);
const isChanged = (it) => chances(it).some((r, k) => r !== retailChances(it)[k]);
export const chanceLine = (it) => `Chance a kill: ${ratesText(chances(it))} on your world${isChanged(it) ? ` (retail ${ratesText(retailChances(it))})` : ''}`;
const dropRule = (d) => `${d.drop_rule ?? 'Monster item drops'} x${d.drop_rate ?? 1}`; // (2.58.1) NMs can have their own rate
export const chanceHeads = (d) => "<th class=\"num\" title=\"Chance a kill on retail (one item of a group shares the group's chance)\">Retail</th>"
  + `<th class="num" title="Chance a kill on your world: ${dropRule(d)} (RULES), without Treasure Hunter. Point at a chance for TH1 to TH4">Yours</th>`;
export const chanceNote = (d) => `Yours: ${dropRule(d)} in RULES, without Treasure Hunter; point at a chance to see it with TH1 to TH4.`;
// (2026-12-05) a drop's chance on retail and on this world (the drop rate in RULES, no Treasure Hunter); the title
// gives it with TH1 to TH4
export function chanceCells(it) {
  if (it.rate == null) return '<td class="num"></td><td class="num"></td>';
  const th = thText(it);
  return `<td class="num muted">${ratesText(retailChances(it))}</td>`
    + `<td class="num${isChanged(it) ? ' changed' : ''}"${th ? ` title="With Treasure Hunter: ${th}"` : ''}>${ratesText(chances(it))}</td>`;
}

// ------------------------------------------------------------------ the picked NM's card
export function cardRows(n) {
  const st = stateOf(n.i);
  const s = wordsOf(n);
  return {
    top: [['Now', s.text ? `<span class="${s.cls}">${esc(s.text)}</span>${st?.src === 'saved' ? ' <span class="muted">(saved timer)</span>' : ''}` : '']],
    hp: st?.s === 'up' && st.maxhp ? `${fmt(st.maxhp)} <span class="muted">(live, ${st.hpp}% now)</span>` : '',
    how: [['How (yours)', esc(n.yours)]],
    more: [['Era default', n.retail !== n.yours ? esc(n.retail) : '']],
    end: [['Restart', n.kept ? 'its timer or cooldown is kept when the server restarts' : ''], ['Mob id', esc((n.ids || []).join(', '))]],
    note: n.on ? '' : '<p class="hint">Not on your server (its expansion or content is off in RULES, or the area is closed).</p>',
  };
}

// ------------------------------------------------------------------ asking and drawing
const getJson = async (url) => (await fetch(url)).json();
export const askMore = () => getJson('/api/nms/live');
export function takeMore(live) {
  S.live = null;
  if (live.status !== 'fulfilled') throw live.reason;
  S.live = live.value;
  if (S.live.now) S.clockOff = S.live.now - Date.now() / 1000;
}
export async function asked(log) {
  if (log) S.eventsReason = featureMissing(S.live.features?.nm_events) || log.reason || null;
  // (1.17.0) the list is asked once: when the RULES behind its times change (a server started with a new Timed NM
  // wait), ask for it again, so Retail / Yours never show the old times
  if (!S.live.settings || JSON.stringify(S.live.settings) === JSON.stringify(S.cat.settings)) return;
  try {
    S.cat = { ...await getJson('/api/nms'), settings: S.live.settings };
  } catch {
    S.live = null;
  }
}
export function drawMore() {
  drawLive();
  drawFeed();
  tickNext();
}

// checklistClick(e): a tick box in a list; sortBy(root, table): its column headers sort it
export function setup({ checklistClick, sortBy }) {
  $('#nm-up').addEventListener('change', (e) => { S.upOnly = e.target.checked; drawAll(); });
  sortBy($('#nm-uplist'), 'up');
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
}
