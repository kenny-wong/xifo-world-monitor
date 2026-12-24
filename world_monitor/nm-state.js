// What an NM is doing now, in words and numbers: its state (/api/nms/live), the server's NM log and the live places.
// For the NMs tab (nms-own.js); this page's own file. DOM-free (tested in Node).
import { clock } from './nm-text.js';

// the Now column: up (lowest HP first), then can pop, then by the time left, waiting, not up; nothing known: no value
export function stateRank(st) {
  switch (st?.s) {
    case 'up': return [0, st.hpp ?? 101];
    case 'ready': return [1, 0];
    case 'respawn':
    case 'cooldown':
    case 'hours': return [2, st.left ?? 0];
    case 'waiting': return [3, 0];
    case 'down': return [4, 0];
    default: return null;
  }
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

// what a region's bubble says: "4/45" when some of its NMs are up now, else just "45"
export const countText = (up, nms) => (up ? `${up}/${nms}` : String(nms));

// ------------------------------------------------------------------ the NM log (2026-12-03): the server's log/nm_events.jsonl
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

// The kinds of event only this server's log has, as the log shows them (the others: nms.js eventView).
export function eventText(ev, nm = null, pop = null) {
  if (ev.e === 'spawn') {
    const how = spawnHow(nm, pop);
    return { cls: 'ev-spawn', label: 'Spawned', text: [ev.lvl ? `level ${ev.lvl}` : '', how].filter(Boolean).join(': ') };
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

// ------------------------------------------------------------------ the maps and the Up now list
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

// where a game position (x, z) falls on an area map picture (512 x 512 pixels), as the game's map table puts it
export const mapPixel = (m, x, z) => [(x * m.scale) / 5 - m.offX, (-z * m.scale) / 5 - m.offY];

// (2026-12-06, user: "show its original name > NM name") a placeholder's label: its own name (from the server add-on,
// else the NM's only placeholder name) > the NM's name
export const phLabel = (n, name) => `${name || (n.ph?.length === 1 ? n.ph[0].name : 'Placeholder')} > ${n.name}`;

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
