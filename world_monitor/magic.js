// The Magic page of the My stats tab: every spell by job, with a Summoner's avatars and spirits, a Blue Mage's blue
// magic, a Corsair's Phantom Rolls and a Puppetmaster's automaton parts: which ones you have, and for the others how to
// get them. All of it comes from /api/me/magic (world_monitor_spells.py); this file only draws. Names follow the EN | JP
// switch.
import { dual, lang } from './lang.js';
import { KEYS } from './site.js';

const KEY = `${KEYS}me-magic:v1`;
const SHOWS = { all: 'All', missing: 'Missing', have: 'Have' };
export const JOBS = ['WAR', 'MNK', 'WHM', 'BLM', 'RDM', 'THF', 'PLD', 'DRK', 'BST', 'BRD', 'RNG', 'SAM', 'NIN', 'DRG', 'SMN',
  'BLU', 'COR', 'PUP', 'DNC', 'SCH', 'GEO', 'RUN'];
export const JOB_NAMES = {
  WHM: 'White Mage', BLM: 'Black Mage', RDM: 'Red Mage', PLD: 'Paladin', DRK: 'Dark Knight', BRD: 'Bard', NIN: 'Ninja',
  SMN: 'Summoner', BLU: 'Blue Mage', COR: 'Corsair', PUP: 'Puppetmaster', SCH: 'Scholar', GEO: 'Geomancer',
  RUN: 'Rune Fencer', WAR: 'Warrior', MNK: 'Monk', THF: 'Thief', BST: 'Beastmaster', RNG: 'Ranger', SAM: 'Samurai',
  DRG: 'Dragoon', DNC: 'Dancer',
};
// the lists, in the order the page shows them, and a note on how each is learnt
export const CATEGORIES = {
  white: ['White magic', ''], black: ['Black magic', ''], song: ['Songs', ''], ninja: ['Ninjutsu', ''],
  avatar: ['Avatars', ''], spirit: ['Elemental spirits', ''],
  blue: ['Blue magic', 'Have Blue Mage as your main or support job, see the monster use the move, then defeat it.'],
  geo: ['Geomancy', ''], roll: ['Phantom Rolls', 'Use the die as a Corsair to learn its roll.'],
  head: ['Automaton heads', ''], frame: ['Automaton frames', ''], attach: ['Automaton attachments', 'Use the item as a Puppetmaster to add it to your automaton.'],
  trust: ['Trusts', ''],
};
const ORDER = Object.keys(CATEGORIES);
const SHOWN_WAYS = 3;       // lines of ways shown at once; the rest open on a click

// ------------------------------------------------------------------ the parts (DOM-free)
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = (n) => Number(n || 0).toLocaleString('en-GB');

// whether an entry belongs to a list: 'all' every spell, 'trust' the Trusts, else a job's own
export function inList(e, list) {
  if (list === 'trust') return e.c === 'trust';
  if (e.c === 'trust') return false;
  if (list === 'all') return e.k === 's';
  return e.j[list] != null;
}

// the level an entry asks for in a list (over 99: job points), or null when it has none
export function levelIn(e, list) {
  if (list !== 'all' && list !== 'trust') return e.j[list] ?? null;
  const found = Object.values(e.j);
  return found.length ? Math.min(...found) : null;
}

// missing, and one of your jobs can learn it now (mine: {job: your level})
export function ready(e, list, mine) {
  if (e.h !== 0) return false;
  if (list === 'trust') return true;
  const jobs = list === 'all' ? Object.keys(e.j) : [list];
  return jobs.some((j) => e.j[j] != null && e.j[j] <= 99 && e.j[j] <= (mine[j] || 0));
}

// the lists to offer: [{id, name, have, of, now, unknown, level}]
export function lists(entries, mine) {
  const ids = ['all', ...JOBS, 'trust'];
  return ids.map((id) => {
    const own = entries.filter((e) => inList(e, id));
    return {
      id, name: id === 'all' ? 'All spells' : id === 'trust' ? 'Trusts' : JOB_NAMES[id],
      level: mine[id] || 0, of: own.length, have: own.filter((e) => e.h === 1).length,
      now: own.filter((e) => ready(e, id, mine)).length, unknown: own.length > 0 && own.every((e) => e.h == null),
    };
  }).filter((l) => l.of);
}

// a list's entries as the page shows them: [{c, entries}], each by level then name
export function groups(entries, list, { show = 'all', onlyReady = false, text = '', mine = {} } = {}) {
  const words = String(text || '').toLowerCase().split(/\s+/).filter(Boolean);
  const fits = (e) => inList(e, list) && (show === 'all' || e.h === (show === 'have' ? 1 : 0) || (show === 'missing' && e.h == null))
    && (!onlyReady || ready(e, list, mine))
    && words.every((w) => `${e.en} ${e.ja}`.toLowerCase().includes(w));
  const at = (e) => levelIn(e, list) ?? 9999;
  return ORDER.map((c) => ({
    c, entries: entries.filter((e) => e.c === c && fits(e)).sort((a, b) => at(a) - at(b) || a.en.localeCompare(b.en)),
  })).filter((g) => g.entries.length);
}

// "A, B or C"
export const orList = (parts) => (parts.length < 2 ? parts.join('') : `${parts.slice(0, -1).join(', ')} or ${parts.at(-1)}`);

// ways that say the same thing but for the area, put together: [[first way, [zone, ...]], ...]
function together(ways, same) {
  const out = new Map();
  for (const w of ways) {
    const key = JSON.stringify(same(w));
    if (!out.has(key)) out.set(key, [w, []]);
    if (!out.get(key)[1].includes(w[1])) out.get(key)[1].push(w[1]);
  }
  return [...out.values()];
}

// The ways to get an entry as lines of HTML, one for each kind of way. area(zone) -> the area's name as HTML.
export function wayLines(ways, area) {
  const of = (kind) => ways.filter((w) => w[0] === kind);
  const b = (t) => `<b>${esc(t)}</b>`;
  const out = [];
  for (const w of of('cipher')) out.push(`Trade ${b((lang() === 'ja' && w[2]) || w[1])} to a Trust instructor`);
  const shops = of('shop');
  if (shops.length) {
    const prices = shops.map((w) => w[3]).filter(Boolean);
    const low = prices.length ? Math.min(...prices) : 0;
    const price = low ? `<span class="mg-price">${prices.every((p) => p === low) ? '' : 'from '}${fmt(low)} gil</span>` : '';
    out.push(`Buy ${price}: ${orList(together(shops, (w) => [w[2], w[5]]).map(([w, zones]) => `${b(w[2])} in ${orList(zones.map(area))}${w[5] ? ` <span class="muted">(${esc(w[5])})</span>` : ''}`))}`);
  }
  for (const [kind, word] of [['quest', 'Quest'], ['mission', 'Mission']]) {
    if (of(kind).length) out.push(`${word}: ${orList(of(kind).map((w) => b(w[1])))}`);
  }
  if (of('battle').length) out.push(`Battlefield: ${orList(of('battle').map((w) => `${b(w[1])} <span class="muted">(${area(w[2])})</span>`))}`);
  if (of('reservoir').length) {
    out.push(`Learn its Indi- spell first, then touch the Geomantic Reservoir in ${orList(of('reservoir').map((w) => area(w[1])))}`);
  }
  if (of('blue').length) {
    out.push(`Learn from: ${together(of('blue'), (w) => [w[2], w[3], w[4], w[5]]).map(([w, zones]) => `${b(w[2])} <span class="muted">Lv ${w[3] === w[4] ? w[3] : `${w[3]}-${w[4]}`}${w[5] ? ', NM' : ''}</span> in ${zones.map(area).join(', ')}`).join('; ')}`);
  }
  if (of('drop').length) {
    out.push(`Drops from ${together(of('drop'), (w) => [w[2], w[3]]).map(([w, zones]) => `${b(w[2])}${w[3] ? ` <span class="muted">${w[3]}%</span>` : ''} in ${zones.map(area).join(', ')}`).join('; ')}`);
  }
  if (of('npc').length) out.push(`From ${orList(of('npc').map((w) => `${b(w[2])} in ${area(w[1])}`))}`);
  const chests = of('chest');           // a third part: a coffer of the add-on stories, opened with a key from them
  const plain = chests.filter((w) => !w[2]);
  if (plain.length) out.push(`Treasure chest or coffer in ${orList(plain.map((w) => area(w[1])))}`);
  for (const w of chests.filter((c) => c[2])) out.push(`Treasure Coffer (Tenshodo) in ${area(w[1])} <span class="muted">(needs a key of the add-on stories)</span>`);
  if (of('craft').length) out.push(`Craft: ${orList(of('craft').map((w) => `${b(w[1])} <span class="muted">level ${w[2]}</span>`))}`);
  if (of('trade').length) out.push(`From ${orList(of('trade').map((w) => esc(w[1])))}`);
  return out;
}

export const wikiLink = (e, which) => (which === 'ja' && e.ja
  ? `https://wiki.ffo.jp/search.cgi?CCC=%E6%84%9B&Command=Search&qf=${encodeURIComponent(e.ja)}&order=match&ffotype=title&type=title`
  : `https://www.bg-wiki.com/ffxi/${encodeURIComponent(e.en.replace(/ /g, '_'))}`);

export const levelText = (lv) => (lv == null ? '' : lv > 99 ? `${fmt(lv)} JP` : `${lv}`);

// ------------------------------------------------------------------ drawing
const $ = (sel) => document.querySelector(sel);
let data = null;            // {char, entries, areas, known, jobs, job, sub}
let chosen = { list: '', show: 'all', onlyReady: false };
let says = {};              // what each program says when it cannot tell what you have: {s, r, p}
const opened = new Set();   // entries whose ways are all open

const areaName = (zone) => dual(...(data.areas[String(zone)] || [`Area ${zone}`, '']));

function keep() {
  try { localStorage.setItem(KEY, JSON.stringify(chosen)); } catch { /* storage blocked */ }
}

function listNow(all) {
  if (all.some((l) => l.id === chosen.list)) return chosen.list;
  return all.find((l) => l.id === data.job)?.id || all.find((l) => l.id === data.sub)?.id || all[0]?.id || '';
}

function listButton(l, on) {
  const level = l.id === 'all' || l.id === 'trust' ? '' : `<span class="mg-lv">${l.level ? `Lv ${l.level}` : ''}</span>`;
  const count = l.unknown ? '?' : `${l.have} / ${l.of}`;
  return `<button type="button" class="mg-job${l.id === on ? ' on' : ''}${l.level || l.id === 'all' || l.id === 'trust' ? '' : ' none'}" data-list="${l.id}" aria-pressed="${l.id === on}">`
    + `<span class="mg-job-top"><b>${esc(l.name)}</b>${level}</span>`
    + `<span class="me-prog"><i style="width:${l.unknown ? 0 : (100 * l.have) / l.of}%"></i></span>`
    + `<span class="mg-job-count"><span>${count}</span>${l.now ? `<span class="mg-now" title="Missing ones your level allows">${l.now} to get</span>` : ''}</span></button>`;
}

function row(e, list) {
  const level = levelIn(e, list);
  const jobs = list === 'all' ? Object.entries(e.j).sort((a, b) => a[1] - b[1]).map(([j, lv]) => `${j} ${levelText(lv)}`).join(', ') : '';
  const state = e.h === 1 ? ['done', '&#10003;', 'You have it'] : e.h === 0 ? ['', '', 'Missing'] : ['unknown', '?', 'Not known yet'];
  let ways = '';
  if (e.h !== 1) {
    const lines = wayLines(e.w, areaName);
    const key = `${e.k}${e.id}`;
    const shown = opened.has(key) ? lines : lines.slice(0, SHOWN_WAYS);
    ways = lines.length
      ? `<ul class="mg-how">${shown.map((l) => `<li>${l}</li>`).join('')}</ul>${lines.length > SHOWN_WAYS
        ? `<button type="button" class="mg-more" data-more="${key}">${opened.has(key) ? 'Fewer' : `${lines.length - SHOWN_WAYS} more ways`}</button>` : ''}`
      : '<div class="mg-how muted">No way to get it found: see the wiki</div>';
  }
  return `<li class="mg-row ${state[0]}${ready(e, list, data.jobs) ? ' ready' : ''}">`
    + `<span class="me-tick ${state[0]}" role="img" aria-label="${state[2]}">${state[1]}</span>`
    + `<span class="mg-level">${list === 'trust' ? '' : levelText(level)}</span>`
    + `<div class="mg-body"><a class="mg-name" href="${esc(wikiLink(e, lang()))}" target="_blank" rel="noopener noreferrer" title="Open on the wiki">${dual(e.en, e.ja)}</a>`
    + `${jobs && e.c !== 'trust' ? `<span class="mg-jobs-of">${esc(jobs)}</span>` : ''}${ways}</div></li>`;
}

function unknownNotes(list) {
  const kinds = [...new Set(data.entries.filter((e) => inList(e, list) && e.h == null).map((e) => e.k))];
  return kinds.map((k) => says[k]).filter(Boolean);
}

function draw() {
  const all = lists(data.entries, data.jobs);
  const list = listNow(all);
  const l = all.find((x) => x.id === list);
  $('#mg-lists').innerHTML = all.map((x) => listButton(x, list)).join('');
  const total = all.find((x) => x.id === 'all');
  $('#me-pg-magic').textContent = total && !total.unknown ? `${total.have} / ${total.of}` : '';
  document.querySelectorAll('#mg-show button').forEach((b) => {
    b.classList.toggle('on', b.dataset.show === chosen.show);
    b.setAttribute('aria-pressed', String(b.dataset.show === chosen.show));
  });
  $('#mg-ready').checked = chosen.onlyReady;
  if (!l) {
    $('#mg-title').textContent = 'Magic';
    $('#mg-sum').textContent = 'No spells found: is the game folder right?';
    $('#mg-list').innerHTML = '';
    return;
  }
  $('#mg-title').textContent = l.name;
  const notes = unknownNotes(list);
  const have = l.unknown ? '' : `You have <b>${l.have}</b> of ${l.of}.${l.now ? ` <b>${l.now}</b> you are missing can be learnt at your level now.` : ''}`;
  $('#mg-sum').innerHTML = [have, ...notes.map((n) => `<span class="mg-warn">${esc(n)}</span>`)].filter(Boolean).join(' ');
  const text = $('#mg-q').value.trim();
  const found = groups(data.entries, list, { ...chosen, text, mine: data.jobs });
  $('#mg-list').innerHTML = found.map((g) => {
    const own = data.entries.filter((e) => e.c === g.c && inList(e, list));
    const got = own.filter((e) => e.h === 1).length;
    const [title, note] = CATEGORIES[g.c];
    return `<section class="mg-group"><h3>${title} <span class="me-pg-n">${own.every((e) => e.h == null) ? own.length : `${got} / ${own.length}`}</span></h3>`
      + `${note ? `<p class="hint">${note}</p>` : ''}<ul class="mg-rows">${g.entries.map((e) => row(e, list)).join('')}</ul></section>`;
  }).join('') || `<p class="muted">${text ? 'Nothing by that name here' : chosen.onlyReady ? 'Nothing left to get at your level' : chosen.show === 'have' ? 'None yet' : 'You have them all'}</p>`;
}

// Drawn again only when something changed, so that what you read does not jump every half a minute
let drawn = '';
export function drawMagic() {
  if (!data) return;
  const sig = JSON.stringify([data, chosen, lang()]);
  if (sig === drawn) return;
  drawn = sig;
  draw();
}

// ------------------------------------------------------------------ asking
let asked = 0;      // the newest request, so an older answer (another character's) never draws over a newer one
let waiting = null; // the character asked for now
export async function refreshMagic(char) {
  if (waiting === char.id) return;
  waiting = char.id;
  const n = ++asked;
  try {
    const res = await fetch(`/api/me/magic?char=${char.id}`, { signal: AbortSignal.timeout(60000) });
    const body = await res.json();
    if (n !== asked) return;
    if (res.status === 404) throw new Error('restart the monitor, it is older than this page');
    if (!res.ok || body.error) throw new Error(body.error || `HTTP ${res.status}`);
    if (!body.entries) return;
    data = { ...body, job: char.job, sub: char.sub };
    drawMagic();
  } catch (e) {
    if (n === asked && data?.char !== char.id) $('#mg-sum').textContent = `Could not read your magic: ${e.message || e}`;
  } finally {
    if (n === asked) waiting = null;
  }
}

export function setupMagic(words = {}) {
  says = words;
  try {
    const kept = JSON.parse(localStorage.getItem(KEY));
    if (kept) chosen = { list: String(kept.list || ''), show: Object.hasOwn(SHOWS, kept.show) ? kept.show : 'all', onlyReady: !!kept.onlyReady };
  } catch { /* storage blocked or nothing kept */ }
  $('#mg-show').innerHTML = Object.entries(SHOWS).map(([k, name]) => `<button type="button" data-show="${k}">${name}</button>`).join('');
  const again = () => { keep(); if (data) drawMagic(); };
  $('#mg-show').addEventListener('click', (e) => {
    const b = e.target.closest('[data-show]');
    if (!b) return;
    chosen.show = b.dataset.show;
    again();
  });
  $('#mg-ready').addEventListener('change', () => { chosen.onlyReady = $('#mg-ready').checked; again(); });
  $('#mg-lists').addEventListener('click', (e) => {
    const b = e.target.closest('[data-list]');
    if (!b) return;
    chosen.list = b.dataset.list;
    again();
    $('.mg-scroll').scrollTop = 0;
  });
  $('#mg-q').addEventListener('input', () => { if (data) { drawn = ''; drawMagic(); } });
  $('#mg-list').addEventListener('click', (e) => {
    const b = e.target.closest('[data-more]');
    if (!b) return;
    if (!opened.delete(b.dataset.more)) opened.add(b.dataset.more);
    drawn = '';
    drawMagic();
  });
}
