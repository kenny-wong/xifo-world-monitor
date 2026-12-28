// The Magic page of the My stats tab: every spell by job, with a Summoner's avatars and spirits, a Blue Mage's blue
// magic, a Corsair's Phantom Rolls and a Puppetmaster's automaton parts: which ones you have, and for the others, in a
// box as you point at one, how to get it. All of it comes from /api/me/magic (world_monitor_spells.py); this file only draws. Names follow the EN | JP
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
const PAD = 16;             // how far the box stands from the pointer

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

// how a row is marked: 'now' you can learn it at your level, 'later' your level is too low, '' neither (you have it,
// it is not known, or a Trust, which asks for no level)
export function learnState(e, list, mine) {
  if (e.h !== 0 || list === 'trust') return '';
  return ready(e, list, mine) ? 'now' : 'later';
}

// what the top of a list says about your level
export function levelNote(l) {
  if (l.id === 'trust' || l.unknown || l.have === l.of) return '';
  const all = l.id === 'all';
  if (!all && !l.level) return `You have no ${l.name} level yet.`;
  const at = all ? 'with your job levels' : `(${l.name} Lv ${l.level})`;
  return l.now ? `You can learn <b class="mg-can">${fmt(l.now)}</b> of the missing ones now ${at}: they are marked <span class="mg-learn">Learn now</span>.`
    : `None of the missing ones can be learnt yet ${at}.`;
}

// the jobs for which a list marks an entry important, with why: [[job, why], ...]
export function keyFor(e, list) {
  if (!e.key || list === 'trust') return [];
  return Object.entries(e.key).filter(([job]) => list === 'all' || job === list);
}

// what the top of a list says about the important ones
export function keyNote(entries, list, mine) {
  const key = entries.filter((e) => inList(e, list) && keyFor(e, list).length);
  if (!key.length || key.every((e) => e.h == null)) return '';
  const missing = key.filter((e) => e.h === 0);
  const tag = '<span class="mg-key">&#9733; Important</span>';
  if (!missing.length) return `${tag} You have every one of them.`;
  const now = missing.filter((e) => ready(e, list, mine)).length;
  return `${tag} <b>${fmt(missing.length)}</b> you are missing${now ? `, <b class="mg-can">${fmt(now)}</b> of them you can learn now` : ''}.`;
}

// why it is important, one line for each reason: "Important for White Mage and Paladin: ..."
export function whyLines(why) {
  const by = new Map();
  for (const [job, text] of why) by.set(text, [...(by.get(text) || []), JOB_NAMES[job] || job]);
  return [...by].map(([text, names]) => `&#9733; Important for ${esc(names.join(', '))}: ${esc(text)}`);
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
export function groups(entries, list, { show = 'all', onlyReady = false, onlyKey = false, text = '', mine = {} } = {}) {
  const words = String(text || '').toLowerCase().split(/\s+/).filter(Boolean);
  const fits = (e) => inList(e, list) && (show === 'all' || e.h === (show === 'have' ? 1 : 0) || (show === 'missing' && e.h == null))
    && (!onlyReady || ready(e, list, mine))
    && (!onlyKey || keyFor(e, list).length > 0)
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

// a plain rolled scroll, drawn for what no item teaches (blue magic, avatars) and where the game has no picture
export const PLAIN_SCROLL = '<svg class="mg-icon mg-plain" viewBox="0 0 32 32" aria-hidden="true">'
  + '<path d="M9 7h15a3 3 0 0 1 3 3v1h-5v12a3 3 0 0 1-3 3H8a3 3 0 0 1-3-3v-1h5V9a2 2 0 0 0-1-2zM22 11V7M10 22h9v1a3 3 0 0 0 3 3M13 13h6M13 17h6"/></svg>';

// the icon of an entry: the item that teaches it, as the game draws it
export const iconHtml = (e) => (e.i
  ? `<img class="mg-icon" src="/api/item/icon?id=${Number(e.i)}" alt="" width="32" height="32" loading="lazy">`
  : PLAIN_SCROLL);

// what the box says about an entry; kept: the one a click leaves open, with its close button
export function tipHtml(e, area, kept = false, why = []) {
  const lines = wayLines(e.w, area);
  return `${kept ? CLOSE : ''}`
    + `<div class="mg-tip-name">${dual(e.en, e.ja)}</div>`
    + whyLines(why).map((l) => `<div class="mg-why">${l}</div>`).join('')
    + (lines.length ? `<ul class="mg-how">${lines.map((l) => `<li>${l}</li>`).join('')}</ul>`
      : '<div class="mg-how">No way to get it found: see the wiki</div>');
}

// ------------------------------------------------------------------ drawing
const $ = (sel) => document.querySelector(sel);
let data = null;            // {char, entries, areas, known, jobs, job, sub}
let chosen = { list: '', show: 'all', onlyReady: false, onlyKey: false };
let current = '';           // the list on the page
let says = {};              // what each program says when it cannot tell what you have: {s, r, p}
let byKey = new Map();      // the entries by the key their row carries
let tip = null;             // the box (hoverBox)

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
    + `<span class="mg-job-count"><span>${count}</span>${l.now ? `<span class="mg-now" title="Missing ones you can learn at your level now">${l.now} to learn</span>` : ''}</span></button>`;
}

function row(e, list) {
  const level = levelIn(e, list);
  const learn = learnState(e, list, data.jobs);
  // under All spells, the jobs that can learn it now stand out
  const jobs = list === 'all' ? Object.entries(e.j).sort((a, b) => a[1] - b[1]).map(([j, lv]) => {
    const text = esc(`${j} ${levelText(lv)}`);
    return learn === 'now' && ready(e, j, data.jobs) ? `<b class="mg-can">${text}</b>` : text;
  }).join(', ') : '';
  const need = list === 'trust' || level == null ? '' : level > 99 ? levelText(level) : `Lv ${level}`;
  const state = e.h === 1 ? ['done', '&#10003;', 'You have it'] : e.h === 0 ? ['', '', 'Missing'] : ['unknown', '?', 'Not known yet'];
  const how = e.h !== 1;       // only what you do not have says how to get it, and whether it is important
  // the second line, under the name: the tags, so that they do not squeeze the name, and under All spells the jobs
  const star = how && keyFor(e, list).length ? '<span class="mg-key">&#9733; Important</span>' : '';
  const sub = `${learn === 'now' ? '<span class="mg-learn">Learn now</span>' : ''}${star}${jobs && e.c !== 'trust' ? `<span class="mg-jobs-of">${jobs}</span>` : ''}`;
  return `<li class="mg-row ${state[0]}${learn === 'now' ? ' ready' : ''}${learn === 'later' ? ' later' : ''}${how ? ' how' : ''}"${how ? ` data-way="${e.k}${e.id}"` : ''}>`
    + `<span class="me-tick ${state[0]}" role="img" aria-label="${state[2]}">${state[1]}</span>`
    + `<span class="mg-level">${need}</span>`
    + iconHtml(e)
    + `<div class="mg-body"><a class="mg-name" href="${esc(wikiLink(e, lang()))}" target="_blank" rel="noopener noreferrer">${dual(e.en, e.ja)}</a>`
    + `${sub ? `<span class="mg-sub">${sub}</span>` : ''}</div></li>`;
}

function unknownNotes(list) {
  const kinds = [...new Set(data.entries.filter((e) => inList(e, list) && e.h == null).map((e) => e.k))];
  return kinds.map((k) => says[k]).filter(Boolean);
}

// A box that says more about what you point at: an element of `box` with data-way="key". It follows the pointer; a
// click or a tap keeps it open; the keyboard gets it on focus. scroller: what scrolls the rows. html(key, kept): what
// the box says, '' for no box. Returns {show(key, kept), hide(), state() -> [key, kept]}. The Magic page's, and of any
// page of My stats that shows how to get something.
export function hoverBox(id, box, scroller, html) {
  let shown = '';             // the key of the entry it is about
  let kept = false;           // a click keeps it open
  let at = { x: 0, y: 0 };
  const tip = document.createElement('div');
  tip.id = id;
  tip.className = 'tip mg-tip';
  tip.hidden = true;
  document.body.append(tip);
  const hide = () => {
    shown = '';
    kept = false;
    tip.hidden = true;
    tip.classList.remove('kept');
  };
  // beside the pointer, on the side where it fits
  const place = () => {
    const w = tip.offsetWidth;
    const h = tip.offsetHeight;
    const x = at.x + PAD + w > window.innerWidth - 8 ? at.x - w - PAD : at.x + PAD;
    const y = Math.min(at.y + PAD, window.innerHeight - h - 8);
    tip.style.left = `${Math.max(8, x)}px`;
    tip.style.top = `${Math.max(8, y)}px`;
  };
  const show = (key, keep) => {
    const inside = html(key, keep);
    if (!inside) { hide(); return; }
    shown = key;
    kept = keep;
    tip.innerHTML = inside;
    tip.classList.toggle('kept', keep);
    tip.hidden = false;
    tip.scrollTop = 0;
    place();
  };
  const rowAt = (e) => e.target.closest?.('[data-way]');
  box.addEventListener('mousemove', (e) => {
    if (kept) return;
    at = { x: e.clientX, y: e.clientY };
    const key = rowAt(e)?.dataset.way || '';
    if (!key) hide();
    else if (key !== shown) show(key, false);
    else place();
  });
  box.addEventListener('mouseleave', () => { if (!kept) hide(); });
  box.addEventListener('click', (e) => {
    const row = rowAt(e);
    if (!row || e.target.closest('a')) return;      // the name goes to the wiki
    if (kept && shown === row.dataset.way) { hide(); return; }
    at = { x: e.clientX, y: e.clientY };
    show(row.dataset.way, true);
  });
  box.addEventListener('focusin', (e) => {
    const row = rowAt(e);
    if (!row || kept || !e.target.matches(':focus-visible')) return;
    const r = row.getBoundingClientRect();
    at = { x: r.left + Math.min(r.width / 2, 200), y: r.top + r.height / 2 };
    show(row.dataset.way, false);
  });
  box.addEventListener('focusout', () => { if (!kept) hide(); });
  tip.addEventListener('click', (e) => { if (e.target.closest('[data-close]')) hide(); });
  document.addEventListener('pointerdown', (e) => { if (kept && !tip.contains(e.target) && !box.contains(e.target)) hide(); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') hide(); });
  scroller.addEventListener('scroll', () => { if (!kept) hide(); });
  window.addEventListener('scroll', () => { if (!kept) hide(); });
  window.addEventListener('hashchange', hide);
  return { show, hide, state: () => [shown, kept] };
}

// the close button of a box a click holds open
export const CLOSE = '<button type="button" class="mg-x" data-close title="Close (Esc)" aria-label="Close">&#215;</button>';

function draw() {
  const [was, wasKept] = tip.state();
  tip.hide();
  byKey = new Map(data.entries.map((e) => [`${e.k}${e.id}`, e]));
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
  $('#mg-only-key').checked = chosen.onlyKey;
  current = list;
  if (!l) {
    $('#mg-title').textContent = 'Magic';
    $('#mg-sum').textContent = 'No spells found: is the game folder right?';
    $('#mg-list').innerHTML = '';
    return;
  }
  $('#mg-title').textContent = l.name;
  const notes = unknownNotes(list);
  const have = l.unknown ? '' : `You have <b>${l.have}</b> of ${l.of}. ${levelNote(l)}`;
  const text = $('#mg-q').value.trim();
  const found = groups(data.entries, list, { ...chosen, text, mine: data.jobs });
  const hint = found.some((g) => g.entries.some((e) => e.h !== 1)) ? '<span class="muted">Point at one, or tap it, to see how to get it.</span>' : '';
  const important = keyNote(data.entries, list, data.jobs);
  $('#mg-sum').innerHTML = [have, ...notes.map((n) => `<span class="mg-warn">${esc(n)}</span>`), hint].filter(Boolean).join(' ')
    + (important ? `<span class="mg-keyline">${important}</span>` : '');
  $('#mg-list').innerHTML = found.map((g) => {
    const own = data.entries.filter((e) => e.c === g.c && inList(e, list));
    const got = own.filter((e) => e.h === 1).length;
    const [title, note] = CATEGORIES[g.c];
    return `<section class="mg-group"><h3>${title} <span class="me-pg-n">${own.every((e) => e.h == null) ? own.length : `${got} / ${own.length}`}</span></h3>`
      + `${note ? `<p class="hint">${note}</p>` : ''}<ul class="mg-rows">${g.entries.map((e) => row(e, list)).join('')}</ul></section>`;
  }).join('') || `<p class="muted">${text ? 'Nothing by that name here' : chosen.onlyKey ? 'No important ones to show here' : chosen.onlyReady ? 'Nothing left to learn at your level' : chosen.show === 'have' ? 'None yet' : 'You have them all'}</p>`;
  if (was && $(`#mg-list [data-way="${was}"]`)) tip.show(was, wasKept);   // a fresh read does not close what you are reading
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
    // where Trusts have a page of their own (with their pictures), they are not listed here as well
    const apart = !!document.querySelector('[data-me-page="trusts"]');
    data = { ...body, entries: apart ? body.entries.filter((e) => e.c !== 'trust') : body.entries, job: char.job, sub: char.sub };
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
    if (kept) {
      chosen = {
        list: String(kept.list || ''), show: Object.hasOwn(SHOWS, kept.show) ? kept.show : 'all',
        onlyReady: !!kept.onlyReady, onlyKey: !!kept.onlyKey,
      };
    }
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
  $('#mg-only-key').addEventListener('change', () => { chosen.onlyKey = $('#mg-only-key').checked; again(); });
  $('#mg-lists').addEventListener('click', (e) => {
    const b = e.target.closest('[data-list]');
    if (!b) return;
    chosen.list = b.dataset.list;
    again();
    $('.mg-scroll').scrollTop = 0;
  });
  $('#mg-q').addEventListener('input', () => { if (data) { drawn = ''; drawMagic(); } });
  // an item with no picture in this client: the plain scroll (a picture's error does not bubble: caught on the way down)
  $('#mg-list').addEventListener('error', (e) => { if (e.target.matches('img.mg-icon')) e.target.outerHTML = PLAIN_SCROLL; }, true);
  tip = hoverBox('mg-tip', $('#mg-list'), $('.mg-scroll'), (key, keep) => {
    const e = byKey.get(key);
    return e ? tipHtml(e, areaName, keep, keyFor(e, current)) : '';
  });
}
