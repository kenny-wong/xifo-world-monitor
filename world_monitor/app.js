// World monitor page: asks world_monitor.py for the world every 5 s and draws it. Tabs (Live Players, Bots, NMs, World map, My stats, Local AI with
// the Party chat feed at its bottom, Server); only the open tab's data is asked for, besides /api/world, which the header needs.
import { refreshPerf, setupPerf } from './perf.js';
import { refreshAi } from './ai.js';
import { refreshActivity, setupActivity } from './activity.js';
import { refreshParty, setupParty } from './party.js';
import { clock } from './nm-text.js';
import { nmCounts, refreshNms, setNmPlayers, setupNms } from './nms.js';
import { setupAtlasLink } from './atlas-link.js';
import { drawAreas as drawAreaPanel, inPlace, placeLabel, rateOf } from './area-panel.js';
import { youOrLast } from './areas.js';
import { featureMissing, worldAsker } from './monitor-state.js';
import { drawHeader, setupHeader } from './header.js';
import { refreshControl, setupControl } from './server-control.js';
import { setupCommands, showCommands } from './commands.js';
import { areaJa, dual, dualText, lang } from './lang.js';
import { refreshMe, setupMe } from './me.js';
import { setupNews } from './whats-new.js';
import { setupShare } from './share-switch.js';
import { setupLan } from './lan.js';
import { keepTab, lastTab, startTab } from './last-tab.js';
import { redraw as redrawWatch, setupWatch, takeWorld, watchBot } from './bots-watch.js';
import { setTeamBots } from './nm-team.js';
import { isFav, star } from './favs.js';
import { KEYS } from './site.js';

const REFRESH_MS = 5000;
const TABS = ['players', 'world', 'nms', 'map', 'me', 'ai', 'server', 'commands'];

const KINDS = {
  'hunt': { label: 'Hunting', cls: 'k-hunt' },
  'party hunt': { label: 'Bot party', cls: 'k-party' },
  'your party': { label: 'Your party', cls: 'k-you' },
  'town': { label: 'In town', cls: 'k-town' },
  'idle': { label: 'Idle', cls: 'k-idle' },
  'craft': { label: 'Crafting', cls: 'k-craft' },
  'gather': { label: 'Gathering', cls: 'k-craft' },
  'fish': { label: 'Fishing', cls: 'k-craft' },
  'market': { label: 'Auction house', cls: 'k-market' },
  'quest': { label: 'Quest', cls: 'k-quest' },
  'battlefield': { label: 'Battlefield', cls: 'k-quest' },
  'online': { label: 'Online', cls: 'k-idle' }, // (no live file: the database only knows it is logged in)
};
const kindOf = (k) => KINDS[k] || { label: k || 'Offline', cls: 'k-idle' };
const basicLiveNote = 'This server is too old to say what its bots plan, so the server add-on (world_status.lua) shows the basic live status: '
  + 'what each bot does is seen from the game: fighting, resting, knocked out, in your party, in town or out in the field. '
  + 'With a newer XI: Forever Offline (v0.5.8 or later) you see what they plan: crafting, quests, battlefields, the auction house.';

const $ = (sel) => document.querySelector(sel);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = (n) => Number(n || 0).toLocaleString();

// filters live in the address (#show=online&kind=hunt...), so a reload or a bookmark keeps them
const hashParams = new URLSearchParams(location.hash.slice(1));
// (the Commands tab's address holds its own filters: commands.js reads those)
const params = hashParams.get('tab') === 'commands' ? new URLSearchParams('tab=commands') : hashParams;
const view = {
  tab: startTab(location.hash, lastTab(), TABS), // (2.93.0) a plain address: the tab open last
  q: params.get('q') || '',
  show: params.get('show') || 'online',
  kind: params.get('kind') || '',
  job: params.get('job') || '',
  zone: params.get('zone') ? Number(params.get('zone')) : null,
  place: params.get('place') || null, // a nation or region ("g:Bastok", "r:Zulkheim")
  sort: params.get('sort') || 'lvl',
  dir: params.get('dir') === 'asc' ? 1 : -1,
  selected: params.get('bot') ? Number(params.get('bot')) : null,
};
let world = null;

// (2.135.0) the Bots tab as the Watch view (bots-watch.js) or the List: the address says it, else the one open last
const VIEW_KEY = `${KEYS}bots-view:v1`;
let botsView = params.get('view');
if (botsView !== 'watch' && botsView !== 'list') {
  // (an address with one of the List's filters is a link to the List)
  const filter = ['q', 'show', 'kind', 'job', 'zone', 'place', 'sort', 'dir', 'bot'].some((k) => params.has(k));
  try { botsView = filter || localStorage.getItem(VIEW_KEY) === 'list' ? 'list' : 'watch'; } catch { botsView = filter ? 'list' : 'watch'; }
}
const watching = () => view.tab === 'world' && botsView === 'watch';
function showBotsView(which) {
  botsView = which;
  try { localStorage.setItem(VIEW_KEY, which); } catch { /* storage blocked: this visit only */ }
  applyBotsView();
  saveView();
  drawAll();
  if (watching() && world) takeWorld(world);
}
function applyBotsView() {
  const watch = botsView === 'watch';
  $('.view-world').classList.toggle('watching', watch);
  $('#bw').hidden = !watch;
  for (const b of document.querySelectorAll('[data-bots-view]')) b.setAttribute('aria-pressed', String(b.dataset.botsView === botsView));
}

function saveView() {
  if (view.tab === 'commands') return; // (commands.js keeps that tab's address)
  const p = new URLSearchParams();
  p.set('tab', view.tab); // (Bots too since 2.93.0: a plain address means the tab open last)
  if (view.tab === 'world') p.set('view', botsView);
  if (view.q) p.set('q', view.q);
  if (view.show !== 'online') p.set('show', view.show);
  if (view.kind) p.set('kind', view.kind);
  if (view.job) p.set('job', view.job);
  if (view.zone != null) p.set('zone', view.zone);
  if (view.place) p.set('place', view.place);
  if (view.sort !== 'lvl') p.set('sort', view.sort);
  if (view.dir === 1) p.set('dir', 'asc');
  if (view.selected) p.set('bot', view.selected);
  history.replaceState(null, '', `#${p}`);
}

// ------------------------------------------------------------------ header and tiles
function drawLive(w) {
  // (2026-12-03) the top bar (server pill, chips, version, banners) is header.js; here the Bots tab's own notices
  if (!w) return;
  // (2.2.0) a basic live file (the server add-on's bots_status_basic.lua): what bots do is seen from the game
  const basic = $('#doing-basic');
  basic.hidden = !(w.live.ok && w.live.basic);
  basic.title = basicLiveNote;
  const notice = $('#notice');
  const stopped = w.server && !w.server.up;
  const text = stopped
    ? `The server is stopped${w.live.time ? ` (its last live update was ${new Date(w.live.time * 1000).toLocaleString()})` : ''}. ${w.db_error ? `The game database is not answering either, so there is nothing to show.` : 'Showing the database only: levels, jobs, gil and last areas.'}`
    : w.db_error || (w.live.asleep
      ? `The bots are not playing: they log in when you log in to the game, and log out a minute after you leave${w.live.time && w.live.stale ? ` (their last live status was ${new Date(w.live.time * 1000).toLocaleString()})` : ''}. Showing the database: who is logged in, levels, jobs and last areas.`
      : '') || (!w.live.ok ? (featureMissing(w.features?.world_status)
      ? `${featureMissing(w.features.world_status)} Showing the database only: who is online, levels, jobs and last areas.`
      : `${w.live.reason}. Showing the database only: who is online, levels and last areas. Activities, positions and HP need the live file (bots_status.lua, from the next server start).`) : '');
  notice.hidden = !text || (watching() && !w.db_error && (stopped || !!w.live.asleep)); // (the Watch view says these itself)
  notice.textContent = text;
}

// (2026-12-03) the bots online over the last five minutes, one sample per answer: the Online tile's arrow says
// how fast they are growing (green, up) or going down (red), per minute on average over those five minutes (2.20.1;
// it was the change over the last minute)
const onlineSamples = [];
function onlineTileHtml(t, now) {
  if (now && (!onlineSamples.length || onlineSamples[onlineSamples.length - 1].t !== now)) {
    onlineSamples.push({ t: now, v: t.online });
    while (onlineSamples.length && onlineSamples[0].t < now - 300) onlineSamples.shift();
  }
  const { rate, span } = rateOf(onlineSamples, now, 300);
  const shown = Math.abs(rate) < 9.95 ? Math.abs(rate).toFixed(1) : fmt(Math.round(Math.abs(rate)));
  const mins = Math.round(span / 60);
  const over = mins >= 5 ? 'the last 5 minutes' : mins >= 2 ? `the last ${mins} minutes (since the page opened)`
    : `the last ${Math.round(span)} seconds (since the page opened)`;
  const arrow = shown === '0.0' ? ''
    : rate > 0 ? `<span class="trend up" title="About ${shown} more online each minute, on average over ${over}">&#9650;&#8239;${shown}/min</span>`
      : `<span class="trend down" title="About ${shown} fewer online each minute, on average over ${over}">&#9660;&#8239;${shown}/min</span>`;
  const of = t.online_max != null ? `<span class="t-of"> / ${fmt(t.online_max)}</span>` : '';
  return `${fmt(t.online)}${of}${arrow}`;
}

// (2026-12-04) a small line icon per Bots tile, top right, tinted per tile in style.css (.t-icon.ic-<key>)
const TILE_ICONS = {
  roster: '<rect x="4.5" y="3" width="15" height="18" rx="2"/><path d="M8.5 8h7M8.5 12h7M8.5 16h4"/>',
  online: '<path d="M3 12h4l2.5-6 5 12 2.5-6h4"/>',
  hunt: '<circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="1.2"/><path d="M12 2.5v4M12 17.5v4M2.5 12h4M17.5 12h4"/>',
  town: '<path d="M3 11l9-7 9 7"/><path d="M5.5 9.5V20h13V9.5"/><path d="M10 20v-5h4v5"/>',
  craft: '<path d="M13.5 4.5l6 6-2.5 2.5-6-6z"/><path d="M12.2 10.8L4.6 18.4a1.5 1.5 0 0 0 2.1 2.1l7.6-7.6"/>',
  fight: '<path d="M14.5 17.5L3 6V3h3l11.5 11.5M13 19l6-6M16 16l4 4M19 21l2-2"/><path d="M14.5 6.5L18 3h3v3l-3.5 3.5M5 14l4 4M7 17l-3 3M3 19l2 2"/>',
  party: '<path d="M5.5 21V3.5"/><path d="M5.5 4h12l-2.5 4.5 2.5 4.5h-12"/>',
  level: '<path d="M6.5 12.5l5.5-5.5 5.5 5.5M6.5 18.5l5.5-5.5 5.5 5.5"/>',
};

function drawTiles(t, now) {
  const k = t.kinds || {};
  const busy = Object.entries(k).filter(([n]) => !['hunt', 'party hunt', 'town', 'idle', 'your party', 'online'].includes(n)).reduce((a, [, v]) => a + v, 0);
  const tiles = [
    ['roster', 'Roster', fmt(t.roster), t.retired ? `${fmt(t.retired)} retired` : 'bot characters'],
    // (the setting is the launcher's Rates tab "bots online"; the server aims for 90% of the roster when that is less)
    ['online', 'Online', '', t.online_max == null ? (t.roster ? `${Math.round((100 * t.online) / t.roster)}% of the roster` : '')
      : t.online_target != null && t.online_target < t.online_max ? `setting ${fmt(t.online_max)}; aims for ${fmt(t.online_target)} now (90% of the roster)`
        : (t.roster ? `${Math.round((100 * t.online) / t.roster)}% of the roster; at most ${fmt(t.online_max)} (setting)` : ''), onlineTileHtml(t, now)],
    ['hunt', 'Hunting', fmt((k.hunt || 0) + (k['party hunt'] || 0)), `${fmt(k['party hunt'] || 0)} in bot parties`],
    ['town', 'In town', fmt((k.town || 0) + (k.idle || 0)), ''],
    ['craft', 'Crafting / other', fmt(busy), 'craft, gather, fish, AH, quests'],
    ['fight', 'Fighting now', fmt(t.fighting), ''],
    ['party', 'In your party', fmt(k['your party'] || 0), `${fmt(t.players)} real player${t.players === 1 ? '' : 's'} on`],
    ['level', 'Average level', t.avg_lvl || '-', `online bots; highest ${t.max_lvl || '-'}`],
  ];
  $('#tiles').innerHTML = tiles.map(([icon, label, value, note, html]) =>
    `<div class="tile has-icon"><svg class="t-icon ic-${icon}" viewBox="0 0 24 24" aria-hidden="true">${TILE_ICONS[icon]}</svg><span class="t-label">${esc(label)}</span><span class="t-value">${html ?? esc(value)}</span><span class="t-note">${esc(note)}</span></div>`).join('');
}

// ------------------------------------------------------------------ areas (mini map and the grouped table: area-panel.js)
function drawAreas(zones) {
  drawAreaPanel(zones, view,
    (place) => { view.place = place; view.zone = null; saveView(); drawAll(); },
    (zone) => { view.zone = view.zone === zone ? null : zone; view.place = null; saveView(); drawAll(); },
    world.world_file ?? null,
    { mapV: world.map_v, // (2.20.2) the HD packs' mark for the picture addresses
      eastFile: world.east_file ?? null, // (2.25.0) the game's Near East map, for Aht Urhgan's map
      myZone: youOrLast(world.players, world.last)[0]?.zone ?? null, // (2.21.0) your area (2.83.0: where you were last): its map shows when no area is picked
      onPickBot: (id) => { view.selected = id; saveView(); drawAll(); drawDetail(); }, // (2.18.0) a dot on the area map
      kindLabel: (k) => kindOf(k).label,
      // (2.20.0) a job in the area's Who is here filters the bot list by it (again: every job)
      job: view.job, onPickJob: (job) => { view.job = view.job === job ? '' : job; saveView(); drawAll(); } });
}

// ------------------------------------------------------------------ bots
function filtered(bots) {
  const q = view.q.trim().toLowerCase();
  return bots.filter((b) => {
    if (view.show === 'online' && !b.online) return false;
    if (view.show === 'offline' && (b.online || b.retired)) return false;
    if (view.show === 'retired' && !b.retired) return false;
    if (view.show !== 'retired' && view.show !== 'all' && b.retired) return false;
    if (view.kind && (b.kind || '') !== view.kind) return false;
    if (view.job && b.job !== view.job) return false;
    if (view.zone != null && b.zone !== view.zone) return false;
    if (view.place && !inPlace(b.zone, view.place)) return false;
    if (q && !`${b.name} ${b.area} ${areaJa(b.zone)} ${b.doing || ''} ${b.job} ${b.ls || ''}`.toLowerCase().includes(q)) return false;
    return true;
  });
}

function sorted(rows) {
  const key = view.sort;
  return rows.slice().sort((a, b) => {
    const x = a[key] ?? '';
    const y = b[key] ?? '';
    if (typeof x === 'number' && typeof y === 'number') return (x - y) * view.dir || a.name.localeCompare(b.name);
    return String(x).localeCompare(String(y)) * view.dir || a.name.localeCompare(b.name);
  });
}

function drawBots(bots) {
  const rows = sorted(filtered(bots));
  $('#count').textContent = `${fmt(rows.length)} shown`;
  const LIMIT = 600; // a few hundred rows keep the page quick; search or filter for the rest
  const html = rows.slice(0, LIMIT).map((b) => {
    const k = kindOf(b.online ? (b.kind || 'online') : null);
    const doing = b.online ? (b.doing || '') : (b.retired ? 'retired' : `offline, last seen ${b.last_seen || '?'}`);
    const hp = b.online && b.hpp != null ? `<span class="hp"><i style="width:${Math.max(0, Math.min(100, b.hpp))}%"></i></span>` : '';
    return `<tr data-id="${b.id}" class="${b.online ? '' : 'dim'} ${view.selected === b.id ? 'sel' : ''}">
      <td><span class="dot ${b.online ? (b.fight ? 'fight' : 'on') : ''}"></span>${star(b.id, 'in')}${esc(b.name)}</td>
      <td class="num">${b.lvl || ''}</td>
      <td>${esc(b.job)}${b.sub ? `<span class="muted">/${esc(b.sub)}${b.slvl || ''}</span>` : ''}</td>
      <td>${dual(b.area, areaJa(b.zone))}</td>
      <td><span class="tag ${k.cls}">${esc(b.online ? k.label : '-')}</span> <span class="doing">${esc(doing)}</span></td>
      <td class="num">${hp}</td>
      <td class="num">${b.gil != null ? fmt(b.gil) : ''}</td>
      <td>${esc(b.nation || '')}</td></tr>`;
  }).join('');
  const more = rows.length > LIMIT ? `<tr><td colspan="8" class="empty">${fmt(rows.length - LIMIT)} more: search or filter to see them</td></tr>` : '';
  $('#bots tbody').innerHTML = html + more || '<tr><td colspan="8" class="empty">No bots match</td></tr>';
  document.querySelectorAll('#bots th').forEach((th) => {
    th.classList.toggle('sorted', th.dataset.sort === view.sort);
    th.dataset.dir = th.dataset.sort === view.sort ? (view.dir === 1 ? 'asc' : 'desc') : '';
  });
  const zone = world.zones.find((z) => z.zone === view.zone);
  const chip = $('#clear-zone');
  chip.hidden = view.zone == null && !view.place;
  chip.textContent = `${view.place ? placeLabel(view.place) : (zone ? zone.area : `Area ${view.zone}`)}  ×`;
}

function fillSelect(sel, values, current, label) {
  const opts = [`<option value="">${label}</option>`].concat(values.map(([v, text]) => `<option value="${esc(v)}">${esc(text)}</option>`));
  const html = opts.join('');
  if (sel.dataset.html !== html) {
    sel.innerHTML = html;
    sel.dataset.html = html;
  }
  sel.value = current;
}

// ------------------------------------------------------------------ side panels
function drawKinds(t) {
  const entries = Object.entries(t.kinds || {}).sort((a, b) => b[1] - a[1]);
  const max = Math.max(1, ...entries.map(([, v]) => v));
  $('#kinds').innerHTML = entries.map(([k, v]) => {
    const info = kindOf(k);
    return `<button class="bar ${view.kind === k ? 'sel' : ''}" data-kind="${esc(k)}" title="Show only: ${esc(info.label)}">
      <span class="b-label">${esc(info.label)}</span>
      <span class="b-track"><i class="${info.cls}" style="width:${(100 * v) / max}%"></i></span>
      <span class="b-value">${fmt(v)}</span></button>`;
  }).join('') || '<p class="empty">No one online</p>';
}

function drawLevels(t) {
  const levels = t.levels || [];
  const max = Math.max(1, ...levels);
  $('#levels').innerHTML = levels.map((n, i) => `<div class="h-col" title="Levels ${i * 5 + 1}-${i * 5 + 5}: ${fmt(n)} bots">
      <span class="h-bar" style="height:${(100 * n) / max}%"><span class="h-n${n ? '' : ' zero'}">${fmt(n)}</span></span><span class="h-label">${i * 5 + 1}</span></div>`).join('');
}

async function drawNews() {
  try {
    const items = await (await fetch('/api/news')).json();
    $('#news').innerHTML = items.map((n) => `<li><time>${esc(new Date(n.t * 1000).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }))}</time>
      <b>${esc(n.name)}</b> ${esc(n.text)}</li>`).join('') || '<li class="empty">Nothing yet</li>';
  } catch {
    /* the next refresh tries again */
  }
}

// ------------------------------------------------------------------ one bot
async function drawDetail() {
  const box = $('#detail');
  if (!view.selected || view.tab !== 'world') {
    box.hidden = true;
    return;
  }
  box.hidden = false;
  let b;
  try {
    const res = await fetch(`/api/bot?id=${view.selected}`);
    if (!res.ok) throw new Error();
    b = await res.json();
  } catch {
    $('#detail-body').innerHTML = '<p class="empty">This bot could not be read.</p>';
    return;
  }
  const k = kindOf(b.online ? (b.kind || 'online') : null);
  const jobs = Object.entries(b.jobs || {}).sort((x, y) => y[1] - x[1])
    .map(([j, l]) => `<span class="job ${j === b.job ? 'main' : ''}">${esc(j)} ${l}</span>`).join('') || '<span class="muted">-</span>';
  const facts = [
    ['Status', b.online ? (b.fight ? 'Online, fighting' : 'Online') : (b.retired ? 'Retired (stopped playing)' : 'Offline')],
    ['Doing', b.online ? (b.doing || 'logged in') : '-'],
    ['Area', `${dualText(b.area, areaJa(b.zone))}${b.online && b.x != null ? `  (x ${b.x}, z ${b.z})` : ''}`],
    ['HP / MP', b.online && b.hpp != null ? `${b.hpp}% / ${b.mpp}%` : '-'],
    ['Party leader', b.leader || '-'],
    ['Linkshell', b.ls || '-'],
    ['Race / nation', `${b.race || '?'} / ${b.nation || '?'}${b.rank ? `, rank ${b.rank}` : ''}`],
    ['Gil', fmt(b.gil)],
    ['Joined', b.created || '-'],
    ['Last seen', b.online ? 'now' : (b.last_seen || '-')],
  ];
  $('#detail-body').innerHTML = `
    <h2>${esc(b.name)} ${star(b.id, 'in')}${b.online ? `<button type="button" class="chip d-watch" data-see="${b.id}">Watch</button>` : ''}</h2>
    <p class="d-sub">Lv${b.lvl} ${esc(b.job)}${b.sub ? `/${esc(b.sub)}${b.slvl}` : ''} <span class="tag ${k.cls}">${esc(b.online ? k.label : (b.retired ? 'Retired' : 'Offline'))}</span></p>
    <dl class="facts">${facts.map(([d, v]) => `<dt>${esc(d)}</dt><dd>${esc(v)}</dd>`).join('')}</dl>
    <h3>Job levels</h3><div class="jobs">${jobs}</div>
    <h3>Life story</h3>
    <ol class="feed">${(b.story || []).map((s) => `<li><time>${esc(new Date(s.t * 1000).toLocaleDateString([], { month: 'short', day: 'numeric' }))}</time> ${esc(s.text)}</li>`).join('') || '<li class="empty">Nothing worth remembering yet</li>'}</ol>`;
}

// ------------------------------------------------------------------ the monitor program against its files
// (2026-12-03) the version badge, the Restart monitor and update banners are header.js; this page's own version:
const PAGE_VERSION = '2.138.1';  // this page's version, for a program too old to say (kept equal to VERSION by a test)

// ------------------------------------------------------------------ refresh
function drawAll() {
  if (!world) return;
  drawHeader(world);
  drawLive(world);
  if (watching()) return; // (the List draws when it is shown)
  drawTiles(world.totals, world.now);
  drawAreas(world.zones);
  const jobs = [...new Set(world.bots.map((b) => b.job).filter((j) => j && j !== '?'))].sort();
  fillSelect($('#job'), jobs.map((j) => [j, j]), view.job, 'Any job');
  const kinds = Object.keys(world.totals.kinds || {}).sort();
  if (view.kind && !kinds.includes(view.kind)) kinds.push(view.kind);
  fillSelect($('#kind'), kinds.map((k) => [k, kindOf(k).label]), view.kind, 'Any activity');
  drawBots(world.bots);
  drawKinds(world.totals);
  drawLevels(world.totals);
}

// the open tab's own data (each tab's panels draw only while they can be seen)
function refreshTab() {
  if (view.tab === 'world') {
    if (watching()) { if (world) takeWorld(world); } else drawNews();
    if (view.selected) drawDetail();
  } else if (view.tab === 'nms') {
    refreshNms();
  } else if (view.tab === 'me') {
    refreshMe();
  } else if (view.tab === 'ai') {
    refreshAi();
    refreshActivity();
    refreshParty();
  } else if (view.tab === 'server') {
    refreshControl();
    refreshPerf();
  } else if (view.tab === 'commands') {
    showCommands();
  }
}

const askWorld = worldAsker((url, opts) => fetch(url, opts));

async function refresh() {
  const pending = askWorld();
  if (!pending) return;       // (2.39.1) the last request is still out: no pile of requests, nor of the tab's own
  try {
    world = await pending;
    setNmPlayers(youOrLast(world.players, world.last)); // (2.83.0) logged out: where you were last
    setTeamBots(world.bots);
    drawAll();
  } catch (e) {
    setNmPlayers([]);
    drawHeader(null, e && e.name === 'TimeoutError' ? 'timeout' : null);
  }
  refreshTab();
}

// ------------------------------------------------------------------ tabs
function showTab(tab) {
  view.tab = tab;
  keepTab(tab);
  document.querySelectorAll('.view').forEach((v) => { v.hidden = v.dataset.view !== tab; });
  // (2.34.0) the World map and (2.92.0) Live Players: a page in a frame, loaded the first time its tab opens (it
  // measures its size then)
  const frame = document.querySelector(`.view[data-view="${tab}"] > iframe[data-src]`);
  if (frame && !frame.getAttribute('src')) frame.setAttribute('src', frame.dataset.src);
  document.querySelectorAll('.tabs a[data-tab]').forEach((a) => {
    if (a.dataset.tab === tab) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  });
  const names = { players: 'Live Players', world: 'Bots', nms: 'NMs', map: 'World map', me: 'My stats', ai: 'Local AI', server: 'Server', commands: 'Commands' };
  document.title = `${names[tab]} - World monitor - XI: Forever Offline`;
  drawDetail();
}

document.querySelector('.tabs').addEventListener('click', (e) => {
  const a = e.target.closest('a[data-tab]');
  if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.button !== 0) return;
  e.preventDefault();
  if (a.dataset.tab === view.tab) return;
  showTab(a.dataset.tab);
  saveView();
  if (view.tab === 'me') refreshMe(true);
  refreshTab();
});

// ------------------------------------------------------------------ controls
$('#q').value = view.q;
$('#show').value = view.show;
$('#q').addEventListener('input', (e) => { view.q = e.target.value; saveView(); drawAll(); });
$('#show').addEventListener('change', (e) => { view.show = e.target.value; saveView(); drawAll(); });
$('#kind').addEventListener('change', (e) => { view.kind = e.target.value; saveView(); drawAll(); });
$('#job').addEventListener('change', (e) => { view.job = e.target.value; saveView(); drawAll(); });
$('#clear-zone').addEventListener('click', () => { view.zone = null; view.place = null; saveView(); drawAll(); });
$('#kinds').addEventListener('click', (e) => {
  const b = e.target.closest('[data-kind]');
  if (!b) return;
  view.kind = view.kind === b.dataset.kind ? '' : b.dataset.kind;
  saveView();
  drawAll();
});
document.querySelector('#bots thead').addEventListener('click', (e) => {
  const th = e.target.closest('th[data-sort]');
  if (!th) return;
  if (view.sort === th.dataset.sort) view.dir = -view.dir;
  else { view.sort = th.dataset.sort; view.dir = ['name', 'job', 'area', 'kind', 'nation'].includes(view.sort) ? 1 : -1; }
  saveView();
  drawAll();
});
$('#bots tbody').addEventListener('click', (e) => {
  const tr = e.target.closest('tr[data-id]');
  if (!tr) return;
  view.selected = Number(tr.dataset.id);
  saveView();
  drawAll();
  drawDetail();
});
$('#close').addEventListener('click', () => { view.selected = null; saveView(); drawAll(); drawDetail(); });
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && view.selected) { view.selected = null; saveView(); drawAll(); drawDetail(); }
});

// (2.10.0) EN / JP, or the area names arriving: the Bots tab draws again.
// (2.43.0) The World map's atlas follows the top bar's switch: told when its frame loads and at each change (it also
// reads the same storage key, but storage can be blocked).
const frames = [$('#atlas-frame'), $('#players-frame')];
const tellFrame = (f) => { if (f.getAttribute('src')) f.contentWindow?.postMessage({ wmLang: lang() }, location.origin); };
for (const f of frames) f.addEventListener('load', () => tellFrame(f));
window.addEventListener('wm-lang', () => { drawAll(); redrawWatch(); frames.forEach(tellFrame); });

// the World map: a quest guide's map square or an area opens there, and an area's NMs open here (atlas-link.js)
setupAtlasLink({ frame: $('#atlas-frame'), showMap: () => { showTab('map'); saveView(); }, counts: nmCounts });

// (2.102.0) an NM named in the item box of the Character page: the NMs tab with its card (nms.js picks it); or an area's NMs, from the World map
window.addEventListener('wm-open-nm', () => { showTab('nms'); saveView(); refreshTab(); });

// a typed address or a link with another #tab= switches tabs too
window.addEventListener('hashchange', () => {
  const tab = startTab(location.hash, view.tab, TABS);
  if (tab === view.tab) return;
  showTab(tab);
  refreshTab();
});

// (2.135.0) the Watch view and the List
$('#bw-switch').addEventListener('click', (e) => {
  const b = e.target.closest('[data-bots-view]');
  if (b && b.dataset.botsView !== botsView) showBotsView(b.dataset.botsView);
});
$('#detail-body').addEventListener('click', async (e) => {
  const b = e.target.closest('[data-see]');
  if (!b) return;
  if (botsView !== 'watch') showBotsView('watch');
  await takeWorld(world);
  watchBot(b.dataset.see);
});
// (2.138.1) a star in the list changes where it stands, so the list keeps its place and the keyboard its star
window.addEventListener('wm-favs', () => {
  for (const old of document.querySelectorAll('#bots [data-star]')) {
    const id = old.dataset.star;
    if ((old.getAttribute('aria-pressed') === 'true') === isFav(id)) continue;
    const focused = document.activeElement === old;
    old.outerHTML = star(id, 'in');
    if (focused) $(`#bots [data-star="${id}"]`)?.focus();
  }
  if (view.selected) drawDetail();
});
applyBotsView();
setupWatch({ openBot: (id) => { view.selected = id; saveView(); drawDetail(); } });
showTab(view.tab);
if (!location.hash) saveView(); // (so F5 stays on this tab, whatever another window of the page has open)
// (2.119.0) after an update, a popup introduces the features newer than the version before; the Live Players tab's
// "See an example" opens its part again
const showNews = setupNews((tab) => { showTab(tab); saveView(); });
window.addEventListener('message', (e) => {
  if (e.origin === location.origin && e.source === $('#players-frame').contentWindow && e.data?.wmNews) showNews('live-players');
});
setupShare(() => { showTab('players'); saveView(); }, $('#players-frame'));
setupPerf();
setupMe();
setupControl();
setupActivity();
setupParty();
setupNms();
setupCommands();
refresh();
setInterval(refresh, REFRESH_MS);
setupHeader(PAGE_VERSION);
setupLan($('#lan'));
// (2.51.1) boot.js: the page started, so no reload (and its count of failed loads starts again)
window.wmStarted = true;
window.dispatchEvent(new Event('wm-started'));
