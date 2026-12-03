// World monitor page: asks world_monitor.py for the world every 5 s and draws it. Four tabs (Bots, NMs, Local AI with
// the Party chat feed at its bottom, Server); only the open tab's data is asked for, besides /api/world, which the header needs.
import { refreshPerf, setupPerf } from './perf.js';
import { drawServer, refreshAi } from './ai.js';
import { refreshActivity, setupActivity } from './activity.js';
import { refreshParty, setupParty } from './party.js';
import { clock, refreshNms, setupNms } from './nms.js';
import { drawAreas as drawAreaPanel, inPlace, placeLabel, trendOf } from './areas.js';
import { addonNotice, featureMissing, monitorNotice, updateNotice, versionBadge } from './monitor-state.js';
import { refreshControl, setupControl } from './server-control.js';

const REFRESH_MS = 5000;
const TABS = ['world', 'nms', 'ai', 'server'];
const tabOf = (t) => (t === 'chat' ? 'ai' : t); // (2026-12-03) Party chat is now at the bottom of Local AI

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
const basicLiveNote = 'This server does not share what its bots plan, so the server add-on (world_status.lua) shows the basic live status: '
  + 'what each bot does is seen from the game: fighting, resting, knocked out, in your party, in town or out in the field. '
  + 'A server that shares what its bots plan (xi.bots.plans) shows that instead: crafting, quests, battlefields, the auction house.';

const $ = (sel) => document.querySelector(sel);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = (n) => Number(n || 0).toLocaleString();

// filters live in the address (#show=online&kind=hunt...), so a reload or a bookmark keeps them
const params = new URLSearchParams(location.hash.slice(1));
const view = {
  tab: TABS.includes(tabOf(params.get('tab'))) ? tabOf(params.get('tab')) : 'world',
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

function saveView() {
  const p = new URLSearchParams();
  if (view.tab !== 'world') p.set('tab', view.tab);
  if (view.q) p.set('q', view.q);
  if (view.show !== 'online') p.set('show', view.show);
  if (view.kind) p.set('kind', view.kind);
  if (view.job) p.set('job', view.job);
  if (view.zone != null) p.set('zone', view.zone);
  if (view.place) p.set('place', view.place);
  if (view.sort !== 'lvl') p.set('sort', view.sort);
  if (view.dir === 1) p.set('dir', 'asc');
  if (view.selected) p.set('bot', view.selected);
  history.replaceState(null, '', p.toString() ? `#${p}` : location.pathname);
}

// ------------------------------------------------------------------ header and tiles
function drawLive(w) {
  // (2026-12-03) the top bar's pill says what the server is doing, on every tab; the bots' state is the Bots tab's
  // own notice below
  const el = $('#live');
  el.title = '';
  if (!w) {
    el.className = 'live off';
    el.textContent = 'World monitor program not running';
    return;
  }
  const s = w.server;
  if (!s) {
    el.className = 'live off';
    el.textContent = 'Server state unknown';
    el.title = 'The process list could not be read.';
  } else if (s.all) {
    el.className = 'live on';
    el.textContent = 'Server running';
  } else if (s.up) {
    const down = Object.entries(s.programs).filter(([, on]) => !on).map(([n]) => n);
    el.className = 'live warn';
    el.textContent = 'Server partly running';
    el.title = `Not running: ${down.join(', ')}`;
  } else {
    el.className = 'live off';
    el.textContent = 'Server stopped';
  }
  const dot = $('#tab-server-dot');
  dot.hidden = !s || s.all;
  dot.className = `tdot ${s && s.up ? 'warn' : 'off'}`;
  dot.title = s && !s.all ? (s.up ? 'Server partly running' : 'Server stopped') : '';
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
  notice.hidden = !text;
  notice.textContent = text;
}

// (2026-12-03) the bots online over the last two minutes, one sample per answer: the Online tile's arrow says
// whether they are growing (green, up) or going down (red) over the last minute
const onlineSamples = [];
function onlineTileHtml(t, now) {
  if (now && (!onlineSamples.length || onlineSamples[onlineSamples.length - 1].t !== now)) {
    onlineSamples.push({ t: now, v: t.online });
    while (onlineSamples.length && onlineSamples[0].t < now - 120) onlineSamples.shift();
  }
  const d = trendOf(onlineSamples, now, 60);
  const arrow = d > 0
    ? `<span class="trend up" title="${fmt(d)} more online than a minute ago">&#9650;&#8239;${fmt(d)}</span>`
    : d < 0 ? `<span class="trend down" title="${fmt(-d)} fewer online than a minute ago">&#9660;&#8239;${fmt(-d)}</span>` : '';
  const of = t.online_max != null ? `<span class="t-of"> / ${fmt(t.online_max)}</span>` : '';
  return `${fmt(t.online)}${of}${arrow}`;
}

function drawTiles(t, now) {
  const k = t.kinds || {};
  const busy = Object.entries(k).filter(([n]) => !['hunt', 'party hunt', 'town', 'idle', 'your party', 'online'].includes(n)).reduce((a, [, v]) => a + v, 0);
  const tiles = [
    ['Roster', fmt(t.roster), t.retired ? `${fmt(t.retired)} retired` : 'bot characters'],
    // (the setting is the launcher's Rates tab "bots online"; the server aims for 90% of the roster when that is less)
    ['Online', '', t.online_max == null ? (t.roster ? `${Math.round((100 * t.online) / t.roster)}% of the roster` : '')
      : t.online_target != null && t.online_target < t.online_max ? `setting ${fmt(t.online_max)}; aims for ${fmt(t.online_target)} now (90% of the roster)`
        : (t.roster ? `${Math.round((100 * t.online) / t.roster)}% of the roster; at most ${fmt(t.online_max)} (setting)` : ''), onlineTileHtml(t, now)],
    ['Hunting', fmt((k.hunt || 0) + (k['party hunt'] || 0)), `${fmt(k['party hunt'] || 0)} in bot parties`],
    ['In town', fmt((k.town || 0) + (k.idle || 0)), ''],
    ['Crafting / other', fmt(busy), 'craft, gather, fish, AH, quests'],
    ['Fighting now', fmt(t.fighting), ''],
    ['In your party', fmt(k['your party'] || 0), `${fmt(t.players)} real player${t.players === 1 ? '' : 's'} on`],
    ['Average level', t.avg_lvl || '-', `online bots; highest ${t.max_lvl || '-'}`],
  ];
  $('#tiles').innerHTML = tiles.map(([label, value, note, html]) =>
    `<div class="tile"><span class="t-label">${esc(label)}</span><span class="t-value">${html ?? esc(value)}</span><span class="t-note">${esc(note)}</span></div>`).join('');
}

// ------------------------------------------------------------------ areas (mini map and the grouped table: areas.js)
function drawAreas(zones) {
  drawAreaPanel(zones, view,
    (place) => { view.place = place; view.zone = null; saveView(); drawAll(); },
    (zone) => { view.zone = view.zone === zone ? null : zone; view.place = null; saveView(); drawAll(); },
    world.world_file ?? null);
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
    if (q && !`${b.name} ${b.area} ${b.doing || ''} ${b.job} ${b.ls || ''}`.toLowerCase().includes(q)) return false;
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
      <td><span class="dot ${b.online ? (b.fight ? 'fight' : 'on') : ''}"></span>${esc(b.name)}</td>
      <td class="num">${b.lvl || ''}</td>
      <td>${esc(b.job)}${b.sub ? `<span class="muted">/${esc(b.sub)}${b.slvl || ''}</span>` : ''}</td>
      <td>${esc(b.area)}</td>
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
      <span class="h-bar" style="height:${(100 * n) / max}%"></span><span class="h-label">${i * 5 + 1}</span></div>`).join('');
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
    ['Area', `${b.area}${b.online && b.x != null ? `  (x ${b.x}, z ${b.z})` : ''}`],
    ['HP / MP', b.online && b.hpp != null ? `${b.hpp}% / ${b.mpp}%` : '-'],
    ['Party leader', b.leader || '-'],
    ['Linkshell', b.ls || '-'],
    ['Race / nation', `${b.race || '?'} / ${b.nation || '?'}${b.rank ? `, rank ${b.rank}` : ''}`],
    ['Gil', fmt(b.gil)],
    ['Joined', b.created || '-'],
    ['Last seen', b.online ? 'now' : (b.last_seen || '-')],
  ];
  $('#detail-body').innerHTML = `
    <h2>${esc(b.name)}</h2>
    <p class="d-sub">Lv${b.lvl} ${esc(b.job)}${b.sub ? `/${esc(b.sub)}${b.slvl}` : ''} <span class="tag ${k.cls}">${esc(b.online ? k.label : (b.retired ? 'Retired' : 'Offline'))}</span></p>
    <dl class="facts">${facts.map(([d, v]) => `<dt>${esc(d)}</dt><dd>${esc(v)}</dd>`).join('')}</dl>
    <h3>Job levels</h3><div class="jobs">${jobs}</div>
    <h3>Life story</h3>
    <ol class="feed">${(b.story || []).map((s) => `<li><time>${esc(new Date(s.t * 1000).toLocaleDateString([], { month: 'short', day: 'numeric' }))}</time> ${esc(s.text)}</li>`).join('') || '<li class="empty">Nothing worth remembering yet</li>'}</ol>`;
}

// ------------------------------------------------------------------ the monitor program against its files
// (2026-12-03) the files' version when this page was loaded: the page's own code is that version
let pageVersion = null;
const PAGE_VERSION = '2.8.1';  // this page's version, for a program too old to say (kept equal to VERSION by a test)
let restarting = null;          // the restart under way: { pid, until, text }

function drawMonitor(w) {
  if (w && !pageVersion) pageVersion = w.program ? (w.program.files || {}).version || w.program.version : PAGE_VERSION;
  const badge = versionBadge(w, pageVersion);
  const el = $('#version');
  el.textContent = badge.text;
  el.title = badge.title;
  el.classList.toggle('stale', badge.stale);
  const addon = addonNotice(w && w.addon);
  $('#addon-banner').hidden = !addon;
  if (addon) {
    $('#addon-banner').className = `mon-banner ${addon.kind}`;
    $('#addon-text').textContent = addon.text;
  }
  const banner = $('#mon-banner');
  const btn = $('#mon-act');
  if (restarting) {
    banner.hidden = false;
    banner.className = 'mon-banner';
    $('#mon-text').textContent = restarting.text;
    btn.textContent = 'Restarting...';
    btn.disabled = true;
    return;
  }
  const n = monitorNotice(w, pageVersion);
  banner.hidden = !n;
  if (!n) return;
  banner.className = `mon-banner ${n.kind}`;
  $('#mon-text').textContent = n.text;
  btn.hidden = !n.action;
  btn.textContent = n.button || '';
  btn.disabled = false;
  btn.dataset.action = n.action;
}

// (2.6.0) request: what asks for the restart (Restart monitor, or Update now, which restarts once the files are in)
async function restartMonitor(request = null, text = 'Restarting the World monitor: a fresh copy starts on this port, then this page reloads...') {
  const pid = world && world.program ? world.program.pid : null;
  restarting = { pid, text };
  drawMonitor(world);
  try {
    const res = request ? await request() : await fetch('/api/restart', { method: 'POST', headers: { 'X-World-Monitor': 'restart' } });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error || `HTTP ${res.status}`);
  } catch (e) {
    restarting = null;
    world = { ...world, program: { ...world.program, restart_error: `the monitor did not take the request (${e.message})` } };
    drawMonitor(world);
    return;
  }
  const until = Date.now() + 30000;
  while (Date.now() < until) {
    await new Promise((r) => { setTimeout(r, 1000); });
    try {
      const p = await (await fetch('/api/program', { cache: 'no-store' })).json();
      if (p.pid !== pid) { location.reload(); return; }
      if (p.restart_error) {
        restarting = null;
        world = { ...world, program: p };
        drawMonitor(world);
        return;
      }
    } catch { /* between the two copies nothing answers for a moment */ }
  }
  restarting = null;
  world = { ...world, program: { ...world.program, restart_error: 'it did not come back within 30 s. Start it from the launcher (World page) and see logs/world_monitor.log in the kit folder' } };
  drawMonitor(world);
}

$('#mon-act').addEventListener('click', (e) => {
  if (e.currentTarget.dataset.action === 'reload') location.reload();
  else restartMonitor();
});

// ------------------------------------------------------------------ (2.6.0) a newer version on GitHub
const LATER_KEY = 'xifo:wm:updateLater:v1';
let update = null;

function laterVersion() {
  try { return localStorage.getItem(LATER_KEY); } catch { return null; }
}

function drawUpdate() {
  const n = updateNotice(update, laterVersion());
  $('#upd-banner').hidden = !n || Boolean(restarting);
  if (!n) return;
  $('#upd-text').textContent = n.text;
  $('#upd-notes').textContent = n.notes;
  $('#upd-why').textContent = n.why;
  $('#upd-link').hidden = !n.url;
  $('#upd-link').href = n.url || '#';
  $('#upd-act').hidden = !n.button;
  $('#upd-act').textContent = n.button || '';
}

async function refreshUpdate() {
  try {
    update = await (await fetch('/api/update', { cache: 'no-store' })).json();
  } catch {
    return;
  }
  drawUpdate();
}

$('#upd-later').addEventListener('click', () => {
  try { localStorage.setItem(LATER_KEY, update && update.latest ? update.latest.version : ''); } catch { /* storage blocked */ }
  drawUpdate();
});

$('#upd-act').addEventListener('click', () => {
  const version = update && update.latest ? update.latest.version : '';
  $('#upd-banner').hidden = true;
  restartMonitor(
    () => fetch('/api/update', { method: 'POST', headers: { 'X-World-Monitor': 'update', 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'apply' }) }),
    `Updating the World monitor to ${version}: downloading it from GitHub, then a fresh copy starts and this page reloads...`);
});

// ------------------------------------------------------------------ refresh
function drawAll() {
  if (!world) return;
  drawMonitor(world);
  drawLive(world);
  drawServer(world);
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
    drawNews();
    if (view.selected) drawDetail();
  } else if (view.tab === 'nms') {
    refreshNms();
  } else if (view.tab === 'ai') {
    refreshAi();
    refreshActivity();
    refreshParty();
  } else if (view.tab === 'server') {
    refreshControl();
    refreshPerf();
  }
}

async function refresh() {
  try {
    const res = await fetch('/api/world');
    world = await res.json();
    drawAll();
  } catch {
    drawLive(null);
    drawServer(null);
    if (restarting) drawMonitor(world);
  }
  refreshTab();
}

// ------------------------------------------------------------------ tabs
function showTab(tab) {
  view.tab = tab;
  document.querySelectorAll('.view').forEach((v) => { v.hidden = v.dataset.view !== tab; });
  document.querySelectorAll('.tabs a[data-tab]').forEach((a) => {
    if (a.dataset.tab === tab) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  });
  const names = { world: 'Bots', nms: 'NMs', ai: 'Local AI', server: 'Server' };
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

// a typed address or a link with another #tab= switches tabs too
window.addEventListener('hashchange', () => {
  const tab = tabOf(new URLSearchParams(location.hash.slice(1)).get('tab') || 'world');
  if (!TABS.includes(tab) || tab === view.tab) return;
  showTab(tab);
  refreshTab();
});

showTab(view.tab);
setupPerf();
setupControl();
setupActivity();
setupParty();
setupNms();
refresh();
setInterval(refresh, REFRESH_MS);
refreshUpdate();
setInterval(refreshUpdate, 30 * 60 * 1000); // (the monitor itself asks GitHub at most once a day)
