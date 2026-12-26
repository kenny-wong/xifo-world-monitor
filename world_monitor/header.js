// The top bar and banners every page of the World monitor shares (2026-12-03, kenny-wong: "why the commands tab ... does
// not show the version v2.8.0 running, v2.8.1 on disk"): the version badge, the server programs as chips, the server
// pill and the Server tab's dot, and the add-on, program-files (Restart monitor) and GitHub update banners.
// The main page (app.js) draws them from its own /api/world answer through drawHeader(); another page (commands.js)
// calls startHeader(), which asks /api/world every 5 s for the header alone. Plain DOM, no libraries.
import { drawServer } from './ai.js';
import { loadAreas, setupLangButton } from './lang.js';
import { shareFromWorld } from './share-switch.js';
import { viewOnly } from './lan.js';
import { addonBanner, addonNotice, autoReload, checkResult, monitorNotice, updateNotice, versionBadge, worldAsker, WORLD_TIMEOUT_MS } from './monitor-state.js';

const $ = (sel) => document.querySelector(sel);

let pageVersion = null;   // the files' version when this page was loaded: the page's own code is that version
let fallbackVersion = null; // the page's own version, for a program too old to say (app.js PAGE_VERSION)
let restarting = null;    // the restart under way: { pid, text }
const RELOAD_KEY = 'xifo:wm:auto-reload:v1';   // (2.75.1) the version this tab last reloaded itself for
let world = null;         // the last /api/world answer
let update = null;        // the last /api/update answer
let addonAct = null;      // (2.66.0) the add-on banner's Restart add-on: { stage: 'ask' | 'busy' | 'note', text, until }
const LATER_KEY = 'xifo:wm:updateLater:v1';

// ------------------------------------------------------------------ the server pill and the Server tab's dot
function drawPill(w, why = null) {
  const el = $('#live');
  if (!el) return;
  el.title = '';
  if (!w && why === 'timeout') {
    el.className = 'live off';
    el.textContent = 'World monitor not answering';
    el.title = `No answer from the World monitor program in ${WORLD_TIMEOUT_MS / 1000} s. The page keeps asking; restart the monitor if this stays.`;
  } else if (!w) {
    el.className = 'live off';
    el.textContent = 'World monitor program not running';
  } else if (!w.server) {
    el.className = 'live off';
    el.textContent = 'Server state unknown';
    el.title = 'The process list could not be read.';
  } else if (w.server.all) {
    el.className = 'live on';
    el.textContent = 'Server running';
  } else if (w.server.up) {
    const down = Object.entries(w.server.programs).filter(([, on]) => !on).map(([n]) => n);
    el.className = 'live warn';
    el.textContent = 'Server partly running';
    el.title = `Not running: ${down.join(', ')}`;
  } else {
    el.className = 'live off';
    el.textContent = 'Server stopped';
  }
  const dot = $('#tab-server-dot');
  if (!dot) return;
  const s = w && w.server;
  dot.hidden = !s || s.all;
  dot.className = `tdot ${s && s.up ? 'warn' : 'off'}`;
  dot.title = s && !s.all ? (s.up ? 'Server partly running' : 'Server stopped') : '';
}

// ------------------------------------------------------------------ the monitor program against its files
function drawMonitor(w) {
  if (w && !pageVersion) pageVersion = w.program ? (w.program.files || {}).version || w.program.version : fallbackVersion;
  const badge = versionBadge(w, pageVersion);
  const el = $('#version');
  el.textContent = badge.text;
  el.title = `${badge.title}\nClick to open the World monitor on GitHub`; // (2.46.1) the version links to the repo
  el.classList.toggle('stale', badge.stale);
  drawAddon(w);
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
  const running = w && w.program && w.program.version;
  let tried = '';
  let canKeep = true;
  try { tried = sessionStorage.getItem(RELOAD_KEY) || ''; } catch { canKeep = false; /* storage blocked: the button only */ }
  if (canKeep && autoReload(n, running, tried)) {
    try { sessionStorage.setItem(RELOAD_KEY, running); } catch { /* storage blocked */ }
    location.reload();
    return;
  }
  banner.hidden = !n;
  if (!n) return;
  banner.className = `mon-banner ${n.kind}`;
  $('#mon-text').textContent = n.text;
  btn.hidden = !n.action || (viewOnly && n.action === 'restart');
  btn.textContent = n.button || '';
  btn.disabled = false;
  btn.dataset.action = n.action;
}

// ------------------------------------------------------------------ the server add-on
function drawAddon(w) {
  const b = addonBanner(addonNotice(w && w.addon), addonAct);
  if (b.done) addonAct = null;
  const banner = $('#addon-banner');
  banner.hidden = b.hidden;
  if (b.hidden) return;
  banner.className = `mon-banner ${b.kind || ''}`;
  $('#addon-text').textContent = b.text;
  const act = $('#addon-act');
  act.hidden = !b.button;
  act.textContent = b.button;
  act.disabled = b.disabled;
  $('#addon-no').hidden = !b.cancel;
}

// (2.66.0, user 2026-12-13: "Add restart add-on on monitor") installs the add-on again and restarts the map server
// (/api/addon/restart, which asks first when players are in the game), then follows the restart on /api/server/control
async function restartAddon(confirm) {
  addonAct = { stage: 'busy', text: 'Installing the server add-on again and restarting the map server...' };
  drawAddon(world);
  let r;
  try {
    const res = await fetch('/api/addon/restart', { method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-World-Monitor': 'server' }, body: JSON.stringify({ confirm }) });
    r = await res.json();
  } catch {
    r = { ok: false, error: 'the World monitor did not answer' };
  }
  if (r.ok) {
    followAddonRestart(Date.now() + 120000);
    return;
  }
  addonAct = r.confirm ? { stage: 'ask', text: r.error } : { stage: 'note', text: `Not restarted: ${r.error}`, until: Date.now() + 15000 };
  drawAddon(world);
}

async function followAddonRestart(deadline) {
  let d = null;
  try {
    const res = await fetch('/api/server/control', { cache: 'no-store' });
    if (res.ok) d = await res.json();
  } catch { /* asked again below, or the note says what is known */ }
  if ((!d || d.busy) && Date.now() < deadline) {
    if (d && d.busy) addonAct = { stage: 'busy', text: d.busy };
    drawAddon(world);
    setTimeout(() => followAddonRestart(deadline), 2000);
    return;
  }
  addonAct = { stage: 'note', text: (d && d.message) || 'The map server was asked to restart: see the Server tab.', until: Date.now() + 15000 };
  drawAddon(world);
}

// (2.6.0) request: what asks for the restart (Restart monitor, or Update now, which restarts once the files are in)
// onRefused: (2.80.2) called with the program's reason when it does not take the request (an update it would not
// install); without it the reason shows as a failed restart
async function restartMonitor(request = null, text = 'Restarting the World monitor: a fresh copy starts on this port, then this page reloads...',
  onRefused = null) {
  const pid = world && world.program ? world.program.pid : null;
  restarting = { pid, text };
  drawMonitor(world);
  drawUpdate();
  try {
    const res = request ? await request() : await fetch('/api/restart', { method: 'POST', headers: { 'X-World-Monitor': 'restart' } });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error || `HTTP ${res.status}`);
  } catch (e) {
    restarting = null;
    if (onRefused) {
      drawMonitor(world);
      onRefused(e.message);
      return;
    }
    world = { ...world, program: { ...(world && world.program), restart_error: `the monitor did not take the request (${e.message})` } };
    drawMonitor(world);
    return;
  }
  const until = Date.now() + 30000;
  while (Date.now() < until) {
    await new Promise((r) => { setTimeout(r, 1000); });
    try {
      const p = await (await fetch('/api/program', { cache: 'no-store' })).json();
      if (p.pid !== pid) {
        // (2.51.1) the fresh copy answers: wait until it also answers /api/world (it is ready for the whole page), so
        // the page does not load while it is still starting
        while (Date.now() < until) {
          try {
            if ((await fetch('/api/world', { cache: 'no-store', signal: AbortSignal.timeout(5000) })).ok) break;
          } catch { /* not ready yet */ }
          await new Promise((r) => { setTimeout(r, 500); });
        }
        location.reload();
        return;
      }
      if (p.restart_error) {
        restarting = null;
        world = { ...world, program: p };
        drawMonitor(world);
        return;
      }
    } catch { /* between the two copies nothing answers for a moment */ }
  }
  restarting = null;
  world = { ...world, program: { ...(world && world.program), restart_error: 'it did not come back within 30 s. Start it from the launcher (World page) and see logs/world_monitor.log in the kit folder' } };
  drawMonitor(world);
}

// ------------------------------------------------------------------ (2.6.0) a newer version on GitHub
let updateError = '';   // (2.80.2) the program's reason when it would not install the new version

function laterVersion() {
  try { return localStorage.getItem(LATER_KEY); } catch { return null; }
}

function drawUpdate() {
  const n = updateNotice(update, laterVersion());
  if (n && updateError) n.why = updateError;     // (2.80.2) why the last Update now installed nothing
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
  if (update.checking) setTimeout(refreshUpdate, 5000); // (2.94.0) GitHub is being asked right now: its answer, not at the next look
}

// (2.94.0) Check for updates: asks GitHub now. A version put off with Later shows again, since you asked.
async function checkUpdate() {
  const el = $('#upd-check');
  el.disabled = true;
  el.className = '';
  el.textContent = 'Checking...';
  let answer = null;
  try {
    const r = await fetch('/api/update', { method: 'POST', headers: { 'X-World-Monitor': 'update', 'Content-Type': 'application/json' }, body: JSON.stringify({ action: 'check' }) });
    if (r.ok) answer = await r.json();
  } catch { /* said below */ }
  if (answer) {
    update = answer;
    updateError = '';
    if (!answer.error) try { localStorage.removeItem(LATER_KEY); } catch { /* storage blocked */ }
    drawUpdate();
  }
  const said = checkResult(answer);
  el.disabled = false;
  el.className = said.cls;
  el.textContent = said.text;
  const title = el.title;
  el.title = said.title;
  setTimeout(() => {
    el.className = '';
    el.textContent = 'Check for updates';
    el.title = title;
  }, 8000);
}

// ------------------------------------------------------------------ what the pages call
// The header from an /api/world answer (null: the program did not answer).
// why: 'timeout' when the last /api/world got no answer in time (w is then null).
export function drawHeader(w, why = null) {
  if (w) world = w;
  drawPill(w, why);
  drawServer(w);
  shareFromWorld(w);   // (2.94.0)
  if (w || restarting) drawMonitor(world);
}

// Once per page: the banners' buttons, and the update check (the monitor itself asks GitHub at most once an hour).
// version: the page's own version for a program too old to say (null when the page has none).
export function setupHeader(version = null) {
  fallbackVersion = version;
  setupLangButton($('#lang-btn'));     // (2.10.0) EN / JA for game names
  loadAreas();
  $('#mon-act').addEventListener('click', (e) => {
    if (e.currentTarget.dataset.action === 'reload') location.reload();
    else restartMonitor();
  });
  $('#addon-act').addEventListener('click', () => restartAddon(Boolean(addonAct && addonAct.stage === 'ask')));
  $('#addon-no').addEventListener('click', () => {
    addonAct = null;
    drawAddon(world);
  });
  $('#upd-check').addEventListener('click', () => { if ($('#upd-check').textContent === 'Check for updates') checkUpdate(); });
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
      `Updating the World monitor to ${version}: downloading it from GitHub and trying it, then a fresh copy starts and this page reloads...`,
      (why) => {
        updateError = why;
        drawUpdate();
      });
  });
  refreshUpdate();
  setInterval(refreshUpdate, 10 * 60 * 1000);   // (2.94.1) every 30 minutes before
}

// For a page without its own /api/world polling: the header alone, every 5 s.
export function startHeader(version = null) {
  setupHeader(version);
  const ask = worldAsker((url, opts) => fetch(url, opts));
  const tick = async () => {
    const pending = ask();
    if (!pending) return;     // (2.39.1) the last request is still out
    try {
      drawHeader(await pending);
    } catch (e) {
      drawHeader(null, e && e.name === 'TimeoutError' ? 'timeout' : null);
    }
  };
  tick();
  setInterval(tick, 5000);
}
