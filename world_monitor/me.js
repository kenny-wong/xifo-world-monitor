// (2.70.0, user 2026-12-14: "a page to show my personal stats") The My stats tab: one of your characters' monsters
// defeated (name, level, area), NMs beaten, knockouts, time online and on the move, areas visited, the limit break
// quests and when they were done, and the missions and quests finished. All of it comes from /api/me
// (world_monitor_stats.py); this file only draws. Area and quest-log names follow the EN | JP switch. The Character and
// Teleports pages (character.js, teleports.js) come from /api/me/character (2.100.0).
import { regionOf } from './areas.js';
import { areaJa, dual, regionJa } from './lang.js';
import { openGuide, setupGuide } from './guide.js';
import { drawCharacter, setupCharacter } from './character.js';
import { drawMaps, refreshMaps, setupMaps } from './magic-maps.js';
import { drawTeleports, setupTeleports } from './teleports.js';

const ASK_EVERY_MS = 30000;
const KEY = 'xifo:wm:me-char:v1';
const PAGE_KEY = 'xifo:wm:me-page:v1';
const PAGES = ['overview', 'character', 'maps', 'teleports', 'missions', 'quests'];

const $ = (sel) => document.querySelector(sel);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = (n) => Number(n || 0).toLocaleString();

// Quest and mission logs as the Japanese client names them (only the ones known for sure; the rest stay English)
const LOG_JA = {
  "San d'Oria": 'サンドリア', Bastok: 'バストゥーク', Windurst: 'ウィンダス', Jeuno: 'ジュノ', 'Other Areas': 'その他のエリア',
  Outlands: '辺境', 'Aht Urhgan': 'アトルガン', Abyssea: 'アビセア', Adoulin: 'アドゥリン',
  'Rise of the Zilart': 'ジラートの幻影', 'Chains of Promathia': 'プロマシアの呪縛', 'Treasures of Aht Urhgan': 'アトルガンの秘宝',
  'Wings of the Goddess': 'アルタナの神兵', 'A Crystalline Prophecy': '石の見る夢', "A Moogle Kupo d'Etat": 'モグ祭りの夜',
  'A Shantotto Ascension': 'シャントット帝国の陰謀', 'Seekers of Adoulin': 'アドゥリンの魔境',
  "Rhapsodies of Vana'diel": 'ヴァナ・ディールの星唄', 'The Voracious Resurgence': '蝕世のエンブリオ',
};

let data = null;
let askedAt = 0;
let asking = false;
let charId = null;
try { charId = Number(localStorage.getItem(KEY)) || null; } catch { /* storage blocked */ }
let page = 'overview';
try { page = PAGES.includes(localStorage.getItem(PAGE_KEY)) ? localStorage.getItem(PAGE_KEY) : 'overview'; } catch { /* storage blocked */ }

// ------------------------------------------------------------------ small formats (DOM-free)
export function hours(s) {
  const h = Number(s || 0) / 3600;
  if (h < 1) return `${Math.round(Number(s || 0) / 60)} min`;
  return `${h < 10 ? h.toFixed(1) : Math.round(h).toLocaleString()} h`;
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
export function when(t, withTime = true) {
  if (!t) return '';
  const d = new Date(t * 1000);
  const day = `${d.getDate()} ${MONTHS[d.getMonth()]}`;
  const year = d.getFullYear() !== new Date().getFullYear() ? ` ${d.getFullYear()}` : '';
  if (!withTime) return day + year;
  return `${day}${year} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

export function share(part, whole) {
  return whole > 0 ? `${Math.round((100 * part) / whole)}%` : '';
}

const area = (zone, en) => dual(en, areaJa(zone));
const region = (zone) => { const r = regionOf(zone); return dual(r, regionJa(r)); };
const logName = (en) => dual(en, LOG_JA[en] || '');

// ------------------------------------------------------------------ the parts
function tile(label, value, note = '', title = '') {
  return `<div class="tile"${title ? ` title="${esc(title)}"` : ''}><span class="t-label">${esc(label)}</span>`
    + `<span class="t-value">${value}</span><span class="t-note">${note}</span></div>`;
}

function drawHead(d) {
  const c = d.char;
  const pick = d.chars.length > 1
    ? `<select id="me-char" aria-label="Character">${d.chars.map((p) => `<option value="${p.id}"${p.id === c.id ? ' selected' : ''}>${esc(p.name)}</option>`).join('')}</select>`
    : '';
  const cap = c.genkai ? `<span class="me-chip" title="The level cap your limit breaks allow">Cap ${c.genkai}</span>` : '';
  const rank = c.rank ? `<span class="me-chip" title="Your nation's mission rank">${esc(c.nation)} rank ${c.rank}</span>` : `<span class="me-chip">${esc(c.nation)}</span>`;
  $('#me-head').innerHTML = `<h2>${esc(c.name)}</h2>${pick}`
    + `<span class="me-job">${esc(c.job)}${c.lvl}${c.sub ? ` / ${esc(c.sub)}${c.slvl}` : ''}</span>${cap}${rank}`
    + `<span class="hint">in ${area(c.zone, c.area)}${c.created ? ` &middot; started ${when(c.created, false)}` : ''}</span>`;
}

// (2.87.0) another nation's story counts in the totals only once you have done some of it
export function countedMissions(lists) {
  return lists.filter((l) => !l.other || l.done_n);
}

function drawTiles(d) {
  const h = d.char.history || {};
  const k = d.kills;
  const t = d.time;
  const questsDone = d.quests.reduce((n, l) => n + l.done_n, 0);
  const questsNow = d.quests.reduce((n, l) => n + l.items.filter((it) => it.current).length, 0);
  const stories = countedMissions(d.missions);
  const missionsDone = stories.reduce((n, l) => n + l.done_n, 0);
  const storiesBegun = stories.filter((l) => l.done_n || l.groups.some((g) => g.items.some((it) => it.current))).length;
  const since = d.trail_since ? `since ${when(d.trail_since, false)}` : 'no travel log yet';
  $('#me-tiles').innerHTML = [
    tile('Monsters defeated', fmt(h.enemies_defeated ?? (k ? k.total : 0)),
      k ? `${fmt(k.total)} in the kill log, ${fmt(k.kinds)} kinds` : 'the game\'s own count',
      "The game's own count of the monsters you defeated with your claim; the kill log also counts your party's"),
    tile('NMs beaten', fmt(d.nms.length), `${fmt(d.nms.reduce((n, r) => n + r.count, 0))} kills`),
    tile('Knockouts', fmt(h.times_knocked_out ?? d.deaths.length), `${fmt(d.deaths.length)} in the travel log`),
    tile('Online', hours(t.online), `${fmt(h.battles_fought || 0)} battles`, 'Total time logged in (the game keeps it)'),
    tile('On the move', hours(t.move), `${share(t.move, t.logged)} of ${hours(t.logged)} ${since}`,
      'Time walking or running, from the travel log (a step of 3 yalms or more between two looks 5 s apart)'),
    tile('Areas visited', fmt(d.places.length), d.char.history.distance_travelled ? `${fmt(d.char.history.distance_travelled)} yalms walked` : ''),
    tile('Quests done', fmt(questsDone), `${fmt(questsNow)} in progress`),
    tile('Missions done', fmt(missionsDone), storiesBegun ? `${storiesBegun} of ${stories.length} story lines begun` : 'none started'),
  ].join('');
}

function dateCell(at, before) {
  if (at) return `<span title="When the monitor saw it done">${when(at)}</span>`;
  return `<span class="muted" title="Done before the monitor started keeping dates">${before}</span>`;
}

function drawLimit(d) {
  const before = d.tracking_since ? `before ${when(d.tracking_since, false)}` : 'earlier';
  $('#me-limit').innerHTML = d.limit.map((q) => {
    const state = q.done ? '<span class="me-state done">Done</span>' : q.current ? '<span class="me-state now">In progress</span>' : '<span class="me-state">Not yet</span>';
    let date = '';
    if (q.done) {
      date = q.at ? when(q.at) : (q.by ? `<span title="First seen above level ${q.from} in the travel log">by ${when(q.by)}</span>` : `<span class="muted">${before}</span>`);
    }
    return `<li class="${q.done ? 'is-done' : q.current ? 'is-now' : ''} g-row" data-guide="q|3|${q.id}" tabindex="0" role="button" title="Click for the guide"><span class="me-lb">LB${q.n}</span>`
      + `<span class="me-lb-name">${dual(q.name, q.ja)}<span class="muted"> &middot; cap ${q.from} &rarr; ${q.to}</span></span>${state}<span class="me-date">${date}</span></li>`;
  }).join('');
}

function drawKills(d) {
  const k = d.kills;
  const note = $('#me-kills-note');
  if (!k) {
    const how = d.kill_log.on
      ? 'The kill log is installed; restart the game server once so the map server loads it. Each monster your party defeats is listed from then on.'
      : 'The kill log comes with the World monitor\'s server add-on (kill_log.lua): it is installed when the monitor starts; restart the game server once to load it.';
    note.textContent = how;
    note.hidden = false;
    $('#me-mobs tbody').innerHTML = '';
    $('#me-recent tbody').innerHTML = '<tr><td colspan="5" class="muted">None yet</td></tr>';
    $('#me-kills-count').textContent = '';
    return;
  }
  note.hidden = true;
  $('#me-kills-count').textContent = `${fmt(k.total)} since ${when(k.since, false)}`;
  $('#me-mobs tbody').innerHTML = k.mobs.map((m) => `<tr class="${m.nm ? 'nm' : ''}"><td class="num">${m.lo === m.hi ? m.lo : `${m.lo}-${m.hi}`}</td>`
    + `<td>${esc(m.name)}${m.nm ? ' <span class="me-nm">NM</span>' : ''}</td><td>${area(m.zone, m.area)}</td>`
    + `<td class="num">${fmt(m.count)}</td><td class="me-when" title="First ${esc(when(m.first))}">${when(m.last)}</td></tr>`).join('');
  $('#me-recent tbody').innerHTML = k.recent.map((r) => `<tr class="${r.nm ? 'nm' : ''}"><td class="me-when">${when(r.t)}</td><td class="num">${r.lvl}</td>`
    + `<td>${esc(r.name)}${r.nm ? ' <span class="me-nm">NM</span>' : ''}</td><td>${area(r.zone, r.area)}</td>`
    + `<td class="muted">${esc(r.job)}${r.pl || ''}${r.me ? '' : ' &middot; party'}</td></tr>`).join('');
}

function drawNms(d) {
  $('#me-nms-count').textContent = d.nms.length ? `${d.nms.length}` : '';
  $('#me-nms tbody').innerHTML = d.nms.length
    ? d.nms.map((n) => `<tr><td>${esc(n.name)}</td><td>${area(n.zone, n.area)}</td><td class="num">${fmt(n.count)}</td>`
      + `<td class="me-when" title="${n.count > 1 ? `First ${esc(when(n.first))}` : ''}">${when(n.last)}</td></tr>`).join('')
    : '<tr><td colspan="4" class="muted">No NM beaten yet</td></tr>';
}

function drawDeaths(d) {
  const h = d.char.history || {};
  $('#me-deaths-count').textContent = h.times_knocked_out != null ? `${fmt(h.times_knocked_out)} in all` : '';
  $('#me-deaths tbody').innerHTML = d.deaths.length
    ? d.deaths.map((k) => `<tr><td class="me-when">${when(k.t)}</td><td>${area(k.zone, k.area)}</td><td>${esc(k.by) || '<span class="muted">?</span>'}</td>`
      + `<td class="muted">${esc(k.job || '')}${k.lvl ?? ''}</td></tr>`).join('')
    : '<tr><td colspan="4" class="muted">None in the travel log</td></tr>';
}

function drawPlaces(d) {
  const most = Math.max(1, ...d.places.map((p) => p.seconds));
  $('#me-places-count').textContent = `${d.places.length}`;
  $('#me-places tbody').innerHTML = d.places.map((p) => `<tr><td>${area(p.zone, p.area)}<div class="me-sub">${region(p.zone)}</div></td>`
    + `<td class="num">${p.seconds ? hours(p.seconds) : ''}</td><td><span class="me-bar"><i style="width:${(100 * p.seconds) / most}%"></i></span></td>`
    + `<td class="me-when">${p.first ? when(p.first, false) : '<span class="muted">earlier</span>'}</td></tr>`).join('');
}

function drawLevels(d) {
  // the first time each level of each job showed, newest first, one row per job with its levels
  const byJob = new Map();
  for (const [t, lvl, job] of d.levels) {
    if (!byJob.has(job)) byJob.set(job, []);
    byJob.get(job).push([t, lvl]);
  }
  const rows = [...byJob.entries()].map(([job, list]) => {
    list.sort((a, b) => a[1] - b[1]);
    const top = list[list.length - 1];
    return { job, top, list };
  }).sort((a, b) => b.top[0] - a.top[0]);
  $('#me-levels').innerHTML = rows.length
    ? rows.map((r) => `<div class="me-lv-row"><b>${esc(r.job)}</b><span class="me-lv-list">${r.list.map(([t, l]) => `<span title="${when(t)}">${l}</span>`).join('')}</span></div>`).join('')
    : '<p class="muted">No level-ups in the travel log yet</p>';
}

// (2.71.0) a row of a mission or quest list: a tick box, its number, its name, and when it was done
function tickRow(it, before, guide = '') {
  const cls = it.done ? 'done' : it.current ? 'now' : '';
  const box = `<span class="me-tick ${cls}" aria-label="${it.done ? 'Done' : it.current ? 'Current' : 'Not done'}">${it.done ? '&#10003;' : it.current ? '&#9654;' : ''}</span>`;
  const date = it.done ? (it.at ? when(it.at, false) : '') : (it.current ? 'now' : '');
  const title = it.done ? (it.at ? `Done ${when(it.at)}` : `Done ${before}`) : (it.current ? 'Your current one' : 'Not done yet');
  const find = `${it.name} ${it.ja || ''}`.toLowerCase();
  const open = guide ? ` data-guide="${guide}|${it.id}" tabindex="0" role="button"` : '';
  return `<li class="${cls}${it.leg ? ' leg' : ''}${guide ? ' g-row' : ''}" title="${esc(title)}. Click for the guide" data-find="${esc(find)}"${open}>${box}<span class="me-no">${esc(it.no || '')}</span>`
    + `<span class="me-name">${dual(it.name, it.ja)}</span><span class="me-at">${date}</span></li>`;
}

// the rows of one group; under 2-3, before you picked a route, a line above each of the two says which nation it
// visits first (it.route)
export function groupRows(items, row) {
  let route = null;
  return items.map((it) => {
    const head = it.route && it.route !== route
      ? `<li class="leg-route" data-find="${esc(items.filter((x) => x.route === it.route).map((x) => `${x.name} ${x.ja || ''}`).join(' ').toLowerCase())}">Start with ${logName(it.route)}</li>` : '';
    route = it.route || null;
    return head + row(it);
  }).join('');
}

function bar(done, of) {
  return `<div class="me-sum"><span class="me-prog" title="${done} of ${of}"><i style="width:${of ? (100 * done) / of : 0}%"></i></span>`
    + `<span class="me-count">${done} / ${of}</span></div>`;
}

const questOpen = new Map(); // quest log -> open or not, once you clicked it (else: open)
const nationOpen = new Map(); // another nation's story -> the same (else: open when any of it is done)

// whether a block that opens and closes is open: as you left it, else its usual way
function isOpen(box) {
  const log = Number(box.dataset.log);
  if (box.dataset.other === undefined) return questOpen.get(log) ?? true;
  return nationOpen.get(log) ?? box.dataset.other === 'begun';
}

function missionStory(l, before) {
  const body = l.groups.map((g) => `${g.name ? `<h4>${dual(g.name, g.ja)}</h4>` : ''}<ol class="me-ticks">${groupRows(g.items, (it) => tickRow(it, before, `m|${l.log}`))}</ol>`).join('');
  if (!l.other) return `<div class="me-story"><h3>${logName(l.name)}</h3>${bar(l.done_n, l.of)}${body}</div>`;
  const begun = l.done_n || l.groups.some((g) => g.items.some((it) => it.current));
  return `<details class="me-story" data-log="${l.log}" data-other="${begun ? 'begun' : ''}">`
    + `<summary title="Another nation's missions: click to open or close"><h3>${logName(l.name)}</h3>${bar(l.done_n, l.of)}</summary>${body}</details>`;
}

function drawLists(d) {
  const before = d.tracking_since ? `before ${when(d.tracking_since, false)}` : 'earlier';
  $('#me-missions-hint').textContent = d.expansions_off?.length
    ? `the three nations and the expansions on your server; off: ${d.expansions_off.join(', ')}` : 'the three nations and every expansion';
  $('#me-missions').innerHTML = d.missions.map((l) => missionStory(l, before)).join('') || '<p class="muted">No missions on this server</p>';
  $('#me-quests').innerHTML = d.quests.map((l) => `<details class="me-story" data-log="${l.log}"><summary><h3>${logName(l.name)}</h3>`
    + `${bar(l.done_n, l.of)}</summary>`
    + `<ol class="me-ticks">${l.items.map((it) => tickRow(it, before, `q|${l.log}`)).join('')}</ol></details>`).join('')
    || '<p class="muted">No quests on this server</p>';
  document.querySelectorAll('#me-missions details, #me-quests details').forEach((box) => { box.open = isOpen(box); });
  const sum = (lists) => lists.reduce((a, l) => [a[0] + l.done_n, a[1] + l.of], [0, 0]);
  const [md, mo] = sum(countedMissions(d.missions));
  const [qd, qo] = sum(d.quests);
  $('#me-pg-missions').textContent = `${md} / ${mo}`;
  $('#me-pg-quests').textContent = `${qd} / ${qo}`;
  document.querySelectorAll('.view-me .me-find').forEach(applyFind);
}

// (2.72.0) the find box of the Missions and Quests pages: only the rows whose English or Japanese name holds the
// text, the headings without any hidden, and every quest log open while it looks
export function matches(findText, rowText) {
  const words = String(findText || '').toLowerCase().split(/\s+/).filter(Boolean);
  return words.every((w) => String(rowText || '').includes(w));
}

function applyFind(input) {
  const root = $(input.dataset.find);
  if (!root) return;
  const text = input.value.trim();
  root.querySelectorAll('li[data-find]').forEach((li) => { li.hidden = !matches(text, li.dataset.find); });
  root.querySelectorAll('ol.me-ticks').forEach((ol) => {
    const none = !!text && !ol.querySelector('li[data-find]:not([hidden])');
    ol.hidden = none;
    const head = ol.previousElementSibling;
    if (head && head.tagName === 'H4') head.hidden = none;
  });
  root.querySelectorAll('.me-story').forEach((box) => {
    box.hidden = !!text && !box.querySelector('li[data-find]:not([hidden])');
    if (box.tagName === 'DETAILS') box.open = text ? true : isOpen(box);
  });
}

function showPage(p) {
  page = PAGES.includes(p) ? p : 'overview';
  document.querySelectorAll('.view-me .me-page').forEach((el) => { el.hidden = el.dataset.page !== page; });
  document.querySelectorAll('#me-pages [data-me-page]').forEach((b) => {
    b.setAttribute('aria-selected', String(b.dataset.mePage === page));
    b.classList.toggle('on', b.dataset.mePage === page);
  });
}

export function drawMe() {
  if (!data) return;
  const empty = $('#me-empty');
  if (!data.char) {
    empty.textContent = 'No character of yours in the game database yet.';
    empty.hidden = false;
    return;
  }
  empty.hidden = true;
  drawHead(data);
  drawTiles(data);
  drawLimit(data);
  drawKills(data);
  drawNms(data);
  drawDeaths(data);
  drawPlaces(data);
  drawLevels(data);
  drawLists(data);
}

// ------------------------------------------------------------------ asking
// (2.100.0) the Character and Teleports pages, asked for on their own like the maps: the overview does not wait for them
let character = null;   // the last answer
let characterAsk = 0;   // the newest request: an older answer (another character's) never draws over a newer one
function drawMine() {
  if (!character || character.char !== data?.char?.id) return;
  drawCharacter(character, data.char.job, data.char.sub);
  drawTeleports(character, data.char.zone);
}
async function refreshCharacter(id) {
  const n = ++characterAsk;
  const say = (text) => { for (const sel of ['#ch-note', '#tp-note']) { $(sel).textContent = text; $(sel).hidden = !text; } };
  try {
    const res = await fetch(`/api/me/character?char=${id}`, { signal: AbortSignal.timeout(30000) });
    const body = await res.json();
    if (n !== characterAsk) return;
    if (res.status === 404) throw new Error('restart the monitor, it is older than this page');
    if (!res.ok || body.error) throw new Error(body.error || `HTTP ${res.status}`);
    character = body;
    say('');
    drawMine();
  } catch (e) {
    if (n === characterAsk && character?.char !== id) say(`Could not read your character: ${e.message || e}`);
  }
}

export async function refreshMe(force = false) {
  if (asking || (!force && Date.now() - askedAt < ASK_EVERY_MS)) return;
  asking = true;
  try {
    const res = await fetch(`/api/me${charId ? `?char=${charId}` : ''}`, { signal: AbortSignal.timeout(20000) });
    const body = await res.json();
    if (!res.ok || body.error) throw new Error(body.error || `HTTP ${res.status}`);
    data = body;
    askedAt = Date.now();
    drawMe();
    if (data.char) {
      refreshMaps(data.char.id, data.char.zone); // (2.96.0) on its own: nothing here waits for it
      refreshCharacter(data.char.id);
    }
  } catch (e) {
    const empty = $('#me-empty');
    empty.textContent = `Could not read your stats: ${e.message || e}`;
    empty.hidden = false;
  } finally {
    asking = false;
  }
}

export function setupMe() {
  showPage(page);
  $('#me-pages').addEventListener('click', (e) => {
    const b = e.target.closest('[data-me-page]');
    if (!b) return;
    showPage(b.dataset.mePage);
    try { localStorage.setItem(PAGE_KEY, page); } catch { /* storage blocked */ }
  });
  document.querySelectorAll('.view-me .me-find').forEach((input) => input.addEventListener('input', () => applyFind(input)));
  // (2.73.0) a mission, quest or limit break clicked (or Enter on it): its guide
  const pick = (e) => {
    const row = e.target.closest('[data-guide]');
    if (!row || (e.type === 'keydown' && e.key !== 'Enter' && e.key !== ' ')) return;
    e.preventDefault();
    const [kind, log, id] = row.dataset.guide.split('|');
    openGuide(kind, log, id, data?.char?.id);
  };
  for (const sel of ['#me-missions', '#me-quests', '#me-limit']) {
    $(sel).addEventListener('click', pick);
    $(sel).addEventListener('keydown', pick);
  }
  setupGuide(() => data?.char?.id);
  setupMaps(() => data?.char?.id);
  setupCharacter();
  setupTeleports();
  $('#me-head').addEventListener('change', (e) => {
    if (e.target.id !== 'me-char') return;
    charId = Number(e.target.value) || null;
    try { localStorage.setItem(KEY, String(charId)); } catch { /* storage blocked */ }
    refreshMe(true);
  });
  window.addEventListener('wm-lang', () => { drawMe(); drawMaps(); drawMine(); });
  // a quest log or a nation's story opened or closed by hand stays so when the tab draws again (not what a find opens)
  for (const [sel, kept] of [['#me-quests', questOpen], ['#me-missions', nationOpen]]) {
    $(sel).addEventListener('toggle', (e) => {
      const box = e.target.closest('details[data-log]');
      const finding = document.querySelector(`.view-me .me-find[data-find="${sel}"]`).value.trim();
      if (box && !finding && box.open !== isOpen(box)) kept.set(Number(box.dataset.log), box.open);
    }, true);
  }
}
