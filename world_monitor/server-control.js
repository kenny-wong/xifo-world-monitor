// Server tab: Start and Stop buttons for the server (2026-12-03, world_monitor_control.py). Start runs the launcher's
// own start for a world without its window (launcher_world.py run); Stop asks that world to stop, or stops the game
// servers the launcher window or nobody holds. A stop is confirmed on the page first, and again when a player is
// logged in. Plain DOM.
const $ = (sel) => document.querySelector(sel);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

const ctl = { data: null, ask: null, sending: false, note: '', patchOf: null };

// A game server's card: its state in words (the Map card also says the database's). DOM-free (tested).
export function programState(p) {
  const own = p.running ? 'running' : 'stopped';
  if (p.key !== 'xi_map') return own;
  return `map ${own}, database ${p.db ? 'answers' : 'stopped'}`;
}

// The Map card's version line and its tooltip: what the running map server was built from, or what a start would run.
// DOM-free (tested).
export function versionText(p) {
  const v = p.version;
  if (!v?.text) return null;
  const notes = [p.running ? 'The version of the map server that is running.' : 'The version the map server starts with.'];
  if (v.commit) notes.push(`Built from commit ${v.commit}${v.dirty ? ', with changes that were not committed' : ''}.`);
  if (v.files) notes.push(`The server's files are ${v.files} now: build the server and restart it to run that.`);
  return { text: `${v.text}${v.dirty ? ' (changed)' : ''}`, files: v.files ? `files: ${v.files}` : '', title: notes.join(' ') };
}

const list = (items) => `<ul>${items.join('')}</ul>`;
const change = (c) => `<li>${esc(c.text)}${c.where === 'launcher' ? ' <span class="patch-where">launcher</span>' : ''}</li>`;

// (2.59.0) What is in the version that runs: the release's patch notes and, when the server has a version line of its
// own, that line's changes beside them (its older versions folded). '' when nothing is known. DOM-free (tested).
export function patchHtml(p) {
  const head = (v, by, date) => `<h2>v${esc(String(v).replace(/^v/, ''))}${by ? ` <span class="patch-by">by ${esc(by)}</span>` : ''}</h2>${date ? `<span class="hint">${esc(date)}</span>` : ''}`;
  const cols = [];
  const r = p?.release;
  if (r) {
    const notes = r.groups.map((g) => `${g.title ? `<h3>${esc(g.title)}</h3>` : ''}${list(g.items.map((t) => `<li>${esc(t)}</li>`))}`).join('');
    cols.push(`<article class="patch-col" aria-label="The release"><div class="patch-head">${head(r.version, r.by, r.date)}</div>`
      + `<div class="patch-list" tabindex="0">${notes || '<p class="muted">No patch notes for this release in the kit.</p>'}</div></article>`);
  }
  const o = p?.own;
  if (o) {
    const [now, ...older] = o.versions;
    const shown = now && now.version === o.version ? now : null;
    const rest = shown ? older : o.versions;
    const body = (shown?.changes.length ? list(shown.changes.map(change)) : '<p class="muted">No changes listed for this version.</p>')
      + (rest.length ? `<h3>Earlier versions</h3>${rest.map((v) => `<details><summary><b>v${esc(v.version)}</b> <span class="muted">${esc(v.date)}, ${v.changes.length} change${v.changes.length === 1 ? '' : 's'}</span></summary>`
        + `${list(v.changes.map(change))}</details>`).join('')}` : '');
    cols.push(`<article class="patch-col" aria-label="The server's own version"><div class="patch-head">${head(o.version, o.by, shown?.date)}</div>`
      + `<div class="patch-list" tabindex="0">${body}</div></article>`);
  }
  return cols.join('');
}

// Asked again only when the Map card's version changed (another build, or the first look).
async function refreshPatch() {
  const box = $('#srv-patch');
  const v = ctl.data?.programs?.find((x) => x.key === 'xi_map')?.version;
  const of = v ? `${v.text}|${v.commit}` : '';
  if (!box || of === ctl.patchOf) return;
  try {
    const res = await fetch('/api/server/patch');
    if (!res.ok) return;
    const html = patchHtml(await res.json());
    box.innerHTML = html;
    box.hidden = !html;
    ctl.patchOf = of;
  } catch { /* asked again at the next refresh */ }
}

function drawPrograms(d) {
  const box = $('#srv-programs');
  if (!box) return;
  const button = (p, act, label, cls, can, title) =>
    `<button type="button" class="btn small ${cls}" data-prog="${esc(p.key)}" data-act="${act}"${can && !ctl.sending ? '' : ' disabled'} title="${esc(can ? title : p.why)}">${label}</button>`;
  box.innerHTML = (d?.programs || []).map((p) => {
    const buttons = p.running
      ? button(p, 'restart', 'Restart', '', p.can_stop, p.key === 'xi_map' ? 'Stop the map server and start it again (the database stays)' : `Stop ${p.key} and start it again`)
        + button(p, 'stop', 'Stop', 'danger', p.can_stop, `Stop ${p.key}`)
      : button(p, 'start', 'Start', 'go', p.can_start, p.key === 'xi_map' ? 'Start the map server (and the database first when it does not answer)' : `Start ${p.key}`);
    // (2026-12-04) a stopped server that cannot be started says why on its card, not only in the button's tooltip
    const why = !p.running && !p.can_start && p.why ? `<span class="muted srv-prog-why">${esc(p.why)}</span>` : '';
    const v = versionText(p);
    const version = v ? `<span class="srv-prog-version" title="${esc(v.title)}">${esc(v.text)}${v.files ? ` <span class="srv-prog-files">${esc(v.files)}</span>` : ''}</span>` : '';
    return `<div class="srv-prog ${p.running ? 'on' : 'off'}"><span class="pg-dot"></span><span class="srv-prog-name"><b>${esc(p.label)}</b>`
      + `<span class="muted">${esc(programState(p))}</span>${version}${why}</span><span class="srv-prog-acts">${buttons}</span></div>`;
  }).join('');
}

// What Restart server will do, for its confirm and title. DOM-free (tested).
export function restartText(d) {
  if (d?.owner === 'world') return 'Restart the server: the world stops (its database too) and starts again, with your rules.';
  if (d?.owner === 'launcher' && d.via === 'launcher') return 'Restart the map server: the launcher window stops it and starts it again (it holds the server).';
  if (d?.owner === 'launcher') return 'Restart the server: the game servers stop and the five start again (the database first), with the settings in place.';
  return "Restart the server: the game servers stop and the server starts again the launcher's way, with your rules.";
}

// What the owner line says. DOM-free (tested).
export function ownerText(d) {
  if (!d) return '';
  const w = d.world || {};
  if (d.owner === 'world') return `Started without the launcher window (launcher_world.py): ${w.state || '?'}`;
  if (d.owner === 'launcher' && d.via === 'launcher') return d.running.length ? 'The launcher window holds the server: the buttons ask it' : 'The launcher window is open: Start asks it to start the map';
  if (d.owner === 'launcher') return d.running.length ? 'The launcher window holds the server' : 'The launcher window is open';
  if (d.owner === 'none') return `Running without the launcher (${d.running.join(', ')})`;
  return 'Stopped';
}

function draw() {
  const box = $('#srv-body');
  if (!box) return;
  const d = ctl.data;
  const start = $('#srv-start');
  const stop = $('#srv-stop');
  const restart = $('#srv-restart');
  if (!d) {
    start.disabled = stop.disabled = restart.disabled = true;
    box.innerHTML = '<p class="muted">Reading...</p>';
    return;
  }
  drawPrograms(d);
  start.disabled = !d.can_start || ctl.sending;
  stop.disabled = !d.can_stop || ctl.sending;
  restart.disabled = !d.can_restart || ctl.sending;
  restart.title = d.can_restart ? restartText(d) : d.why_restart;
  start.title = d.can_start ? 'Start the server the way the launcher does (database, rules, the five game servers)' : d.why_start;
  stop.title = d.can_stop ? 'Stop the game servers' : d.why_stop;
  $('#srv-owner').textContent = ownerText(d);
  let html = '';
  if (ctl.ask) {
    html += `<div class="srv-ask" role="alertdialog" aria-label="Confirm"><span>${esc(ctl.ask.text)}</span>`
      + `<button type="button" class="btn danger" data-srv="yes">${esc(ctl.ask.yes)}</button>`
      + '<button type="button" class="btn" data-srv="no">Cancel</button></div>';
  }
  const lines = [];
  if (d.busy) lines.push(d.busy);
  if (!d.can_start && d.why_start && d.owner === 'launcher') lines.push(d.why_start);
  if (ctl.note) lines.push(ctl.note);
  else if (d.message) lines.push(d.message);
  if (d.world?.problem) lines.push(`Last problem: ${d.world.problem}`);
  html += lines.map((l) => `<p class="srv-line">${esc(l)}</p>`).join('');
  if (d.log?.length && d.owner === 'world') {
    html += `<pre class="srv-log" aria-label="The world's last log lines">${esc(d.log.join('\n'))}</pre>`;
  }
  box.innerHTML = html;
}

async function send(path, body) {
  ctl.sending = true;
  draw();
  try {
    const res = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-World-Monitor': 'server' }, body: JSON.stringify(body || {}) });
    return await res.json();
  } catch {
    return { ok: false, error: 'the World monitor did not answer' };
  } finally {
    ctl.sending = false;
  }
}

async function doRestart(confirm) {
  const r = await send('/api/server/restart', { confirm });
  if (!r.ok && r.confirm) ctl.ask = { text: r.error, yes: 'Restart anyway', act: () => doRestart(true) };
  else ctl.note = r.ok ? '' : `Not restarted: ${r.error}`;
  refreshControl();
  setTimeout(refreshControl, 2000);
  setTimeout(refreshControl, 6000);
}

async function doStop(confirm) {
  const r = await send('/api/server/stop', { confirm });
  if (!r.ok && r.confirm) {
    ctl.ask = { text: r.error, yes: 'Stop anyway', act: () => doStop(true) };
  } else {
    ctl.note = r.ok ? '' : `Not stopped: ${r.error}`;
  }
  refreshControl();
}

async function program(name, action, confirm = false) {
  const r = await send('/api/server/program', { name, action, confirm });
  if (!r.ok && r.confirm) ctl.ask = { text: r.error, yes: action === 'restart' ? 'Restart anyway' : 'Stop anyway', act: () => program(name, action, true) };
  else ctl.note = r.ok ? '' : `${{ start: 'Not started', stop: 'Not stopped', restart: 'Not restarted' }[action]}: ${r.error}`;
  refreshControl();
  // (a start or stop takes a few seconds: look again soon, not only at the next 5 s refresh)
  setTimeout(refreshControl, 1500);
  setTimeout(refreshControl, 4000);
}

export async function refreshControl() {
  try {
    const res = await fetch('/api/server/control');
    if (res.ok) ctl.data = await res.json();
  } catch { /* drawn as it was */ }
  draw();
  refreshPatch();
}

export function setupControl() {
  $('#srv-start')?.addEventListener('click', async () => {
    ctl.ask = null;
    const r = await send('/api/server/start');
    ctl.note = r.ok ? '' : `Not started: ${r.error}`;
    refreshControl();
  });
  $('#srv-restart')?.addEventListener('click', () => {
    ctl.ask = { text: `${restartText(ctl.data)} Go ahead?`, yes: 'Yes, restart', act: () => doRestart(false) };
    ctl.note = '';
    draw();
  });
  $('#srv-stop')?.addEventListener('click', () => {
    const d = ctl.data;
    const names = d?.running || [];
    const what = d?.owner === 'world' ? 'the server and its database' : `the running game server${names.length === 1 ? '' : 's'} (${names.join(', ')})`;
    ctl.ask = { text: `Stop ${what}?`, yes: 'Yes, stop', act: () => doStop(false) };
    ctl.note = '';
    draw();
  });
  $('#srv-programs')?.addEventListener('click', (e) => {
    const b = e.target.closest('button[data-prog]');
    if (!b || b.disabled) return;
    ctl.ask = null;
    ctl.note = '';
    program(b.dataset.prog, b.dataset.act);
  });
  $('#srv-body')?.addEventListener('click', (e) => {
    const b = e.target.closest('[data-srv]');
    if (!b || !ctl.ask) return;
    const act = ctl.ask.act;
    ctl.ask = null;
    if (b.dataset.srv === 'yes') act();
    else draw();
  });
}
