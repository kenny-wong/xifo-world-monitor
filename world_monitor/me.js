// The My stats tab: one of your characters' monsters defeated, NMs beaten, knockouts, time online and on the move, areas
// visited, the limit break quests and when they were done, and the missions and quests finished. All of it comes from
// /api/me (world_monitor_stats.py); this file only draws. What differs between programs, and the Character, Maps and
// Teleports pages' data, is in me-own.js. Area and quest-log names follow the EN | JP switch.
import { areaJa, dual } from './lang.js';
import { openGuide, setupGuide } from './guide.js';
import { drawBags, refreshBags, setupBags } from './bags.js';
import { setupCharacter } from './character.js';
import { setupMaps } from './magic-maps.js';
import { setupMagic } from './magic.js';
import { setupTeleports } from './teleports.js';
import { $, area, esc, fmt, hours, region, share, tile, when } from './me-format.js';
import { drawLevelChart } from './level-chart.js';
import { drawTimeline } from './level-timeline.js';
import { drawSkills, setupTimelineViews } from './skill-cards.js';
import { KEYS } from './site.js';
import * as own from './me-own.js';

const ASK_EVERY_MS = 30000;
const KEY = `${KEYS}me-char:v1`;
const PAGE_KEY = `${KEYS}me-page:v1`;
const PAGES = ['overview', 'timeline', 'character', 'magic', 'maps', 'teleports', 'missions', 'quests', 'bags',
  ...own.MORE_PAGES];             // (what only one program has)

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

const logName = (en) => dual(en, LOG_JA[en] || '');

// ------------------------------------------------------------------ the parts
function drawHead(d) {
  const c = d.char;
  const pick = d.chars.length > 1
    ? `<select id="me-char" aria-label="Character">${d.chars.map((p) => `<option value="${p.id}"${p.id === c.id ? ' selected' : ''}>${esc(p.name)}</option>`).join('')}</select>`
    : '';
  $('#me-head').innerHTML = `<h2>${esc(c.name)}</h2>${pick}`
    + `<span class="me-job">${esc(c.job)}${c.lvl}${c.sub ? ` / ${esc(c.sub)}${c.slvl}` : ''}</span>${own.chips(c)}`
    + `<span class="hint">in ${area(c.zone, c.area)}${own.headNote(d)}</span>`;
}

// another nation's story counts in the totals only once you have done some of it
export function countedMissions(lists) {
  return lists.filter((l) => !l.other || l.done_n);
}

function drawTiles(d) {
  const t = d.time;
  const questsDone = d.quests.reduce((n, l) => n + l.done_n, 0);
  const questsNow = d.quests.reduce((n, l) => n + l.items.filter((it) => it.current).length, 0);
  const stories = countedMissions(d.missions);
  const missionsDone = stories.reduce((n, l) => n + l.done_n, 0);
  const storiesBegun = stories.filter((l) => l.done_n || l.groups.some((g) => g.items.some((it) => it.current))).length;
  const since = d.trail_since ? `since ${when(d.trail_since, false)}` : 'no travel log yet';
  $('#me-tiles').innerHTML = [
    ...own.tiles(d),
    tile('On the move', hours(t.move), `${share(t.move, t.logged)} of ${hours(t.logged)} ${since}`,
      'Time walking or running, from the travel log (a step of 3 yalms or more between two looks 5 s apart)'),
    tile('Areas visited', fmt(d.places.length), own.areasNote(d, since)),
    tile('Quests done', fmt(questsDone), `${fmt(questsNow)} in progress`),
    tile('Missions done', fmt(missionsDone), storiesBegun ? `${storiesBegun} of ${stories.length} story lines begun` : 'none started'),
  ].join('');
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

// the level cell of a monster, where the kill log knows levels
const levelCell = (text) => (own.KILL_LEVELS ? `<td class="num">${text}</td>` : '');

function drawKills(d) {
  const k = d.kills;
  const note = $('#me-kills-note');
  if (!k) {
    note.textContent = own.noKills(d);
    note.hidden = false;
    $('#me-mobs tbody').innerHTML = '';
    $('#me-recent tbody').innerHTML = `<tr><td colspan="${own.KILL_LEVELS ? 5 : 4}" class="muted">None yet</td></tr>`;
    $('#me-kills-count').textContent = '';
    return;
  }
  note.hidden = true;
  $('#me-kills-count').textContent = `${fmt(k.total)} since ${when(k.since, false)}`;
  $('#me-mobs tbody').innerHTML = k.mobs.map((m) => `<tr class="${m.nm ? 'nm' : ''}">${levelCell(m.lo === m.hi ? m.lo : `${m.lo}-${m.hi}`)}`
    + `<td>${esc(m.name)}${m.nm ? ' <span class="me-nm">NM</span>' : ''}</td><td>${area(m.zone, m.area)}</td>`
    + `<td class="num">${fmt(m.count)}</td><td class="me-when" title="First ${esc(when(m.first))}">${when(m.last)}</td></tr>`).join('');
  $('#me-recent tbody').innerHTML = k.recent.map((r) => `<tr class="${r.nm ? 'nm' : ''}"><td class="me-when">${when(r.t)}</td>${levelCell(r.lvl)}`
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
  $('#me-deaths-count').textContent = own.deathsCount(d);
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

// a row of a mission or quest list: a tick box, its number, its name, and when it was done; where: the area a quest starts
// in, for the find box
function tickRow(it, before, guide = '', where = '') {
  const cls = it.done ? 'done' : it.current ? 'now' : '';
  const box = `<span class="me-tick ${cls}" aria-label="${it.done ? 'Done' : it.current ? 'Current' : 'Not done'}">${it.done ? '&#10003;' : it.current ? '&#9654;' : ''}</span>`;
  const date = it.done ? (it.at ? when(it.at, false) : '') : (it.current ? 'now' : '');
  const title = it.done ? (it.at ? `Done ${when(it.at)}` : `Done ${before}`) : (it.current ? 'Your current one' : 'Not done yet');
  const find = `${it.name} ${it.ja || ''} ${where}`.toLowerCase();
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
const areaOpen = new Map();   // "quest log:area" a quest starts in -> the same (else: open)

// whether a block that opens and closes is open: as you left it, else its usual way
function isOpen(box) {
  if (box.dataset.area !== undefined) return areaOpen.get(box.dataset.area) ?? true;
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

// a quest log's quests by the area they start in, in the program's order: [{ zone, name, done, items }]; zone null for
// those whose area is not known; [] when it is known of none
export function startGroups(l) {
  return (l.areas || []).map(([zone, name]) => {
    const items = l.items.filter((it) => (it.zone ?? null) === zone);
    return { zone, name, done: items.filter((it) => it.done).length, items };
  });
}

function questLog(l, before) {
  const rows = (items, where = '') => `<ol class="me-ticks">${items.map((it) => tickRow(it, before, `q|${l.log}`, where)).join('')}</ol>`;
  const groups = startGroups(l).map((g) => `<details class="me-area" data-area="${l.log}:${g.zone ?? ''}">`
    + `<summary title="Quests that start here: click to open or close"><h4>${g.zone === null ? 'Start area not known' : area(g.zone, g.name)}</h4>`
    + `<span class="me-count">${g.done} / ${g.items.length}</span></summary>${rows(g.items, `${g.name} ${areaJa(g.zone) || ''}`)}</details>`).join('');
  return `<details class="me-story" data-log="${l.log}"><summary><h3>${logName(l.name)}</h3>${bar(l.done_n, l.of)}</summary>`
    + `${groups ? `<div class="me-areas">${groups}</div>` : rows(l.items)}</details>`;
}

// only when something changed, so a list you scrolled stays where it is
const drawn = new Map();
function fill(sel, html) {
  if (drawn.get(sel) === html) return;
  drawn.set(sel, html);
  $(sel).innerHTML = html;
  document.querySelectorAll(`${sel} details`).forEach((box) => { box.open = isOpen(box); });
}

function drawLists(d) {
  const before = d.tracking_since ? `before ${when(d.tracking_since, false)}` : 'earlier';
  own.drawMissionsHint(d);
  fill('#me-missions', d.missions.map((l) => missionStory(l, before)).join('') || `<p class="muted">No missions${own.HERE}</p>`);
  fill('#me-quests', d.quests.map((l) => questLog(l, before)).join('') || `<p class="muted">No quests${own.HERE}</p>`);
  const sum = (lists) => lists.reduce((a, l) => [a[0] + l.done_n, a[1] + l.of], [0, 0]);
  const [md, mo] = sum(countedMissions(d.missions));
  const [qd, qo] = sum(d.quests);
  $('#me-pg-missions').textContent = `${md} / ${mo}`;
  $('#me-pg-quests').textContent = `${qd} / ${qo}`;
  document.querySelectorAll('.view-me .me-find').forEach(applyFind);
}

// the find box of the Missions and Quests pages: only the rows whose English or Japanese name (or, for a quest, the area it
// starts in) holds the text, the headings without any hidden, and every quest log open while it looks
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
  root.querySelectorAll('.me-story, .me-area').forEach((box) => {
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
  $('.view-me').classList.toggle('no-char', !data.char);
  if (!data.char) {
    empty.textContent = own.NO_CHARACTER;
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
  drawLevelChart($('#me-levels'), data.job_levels);
  drawTimeline($('#me-timeline'), data);
  drawSkills($('#me-skills'), data.skills, data.timeline?.start, data.now, own.NO_SKILLS);
  drawLists(data);
  drawBags();
  own.drawPages(data);
}

// ------------------------------------------------------------------ asking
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
    if (data.char) {                    // on their own: nothing here waits for them
      own.askPages(data);
      refreshBags(data.char.id);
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
  // a mission, quest or limit break clicked (or Enter on it): its guide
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
  setupBags(() => data?.char?.id);
  setupMaps(() => data?.char?.id);
  setupMagic(own.MAGIC_UNKNOWN);
  setupCharacter();
  setupTeleports();
  own.setupPages();
  setupTimelineViews($('#lvt-show'));
  $('#me-head').addEventListener('change', (e) => {
    if (e.target.id !== 'me-char') return;
    charId = Number(e.target.value) || null;
    try { localStorage.setItem(KEY, String(charId)); } catch { /* storage blocked */ }
    refreshMe(true);
  });
  window.addEventListener('wm-lang', drawMe);
  // a quest log, an area in it or a nation's story opened or closed by hand stays so when the tab draws again (not what a find opens)
  for (const [sel, kept] of [['#me-quests', questOpen], ['#me-missions', nationOpen]]) {
    $(sel).addEventListener('toggle', (e) => {
      const box = e.target.closest('details');
      const finding = document.querySelector(`.view-me .me-find[data-find="${sel}"]`).value.trim();
      if (!box || finding || box.open === isOpen(box)) return;
      if (box.dataset.area !== undefined) areaOpen.set(box.dataset.area, box.open);
      else kept.set(Number(box.dataset.log), box.open);
    }, true);
  }
}
