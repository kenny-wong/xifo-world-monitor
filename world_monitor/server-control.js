// Server tab: Start and Stop buttons for the server (2026-12-03, world_monitor_control.py). Start runs the launcher's
// own start for a world without its window (launcher_world.py run); Stop asks that world to stop, or stops the game
// servers the launcher window or nobody holds. A stop is confirmed on the page first, and again when a player is
// logged in. Plain DOM.
const $ = (sel) => document.querySelector(sel);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

const ctl = { data: null, ask: null, sending: false, note: '' };

// What the owner line says. DOM-free (tested).
export function ownerText(d) {
  if (!d) return '';
  const w = d.world || {};
  if (d.owner === 'world') return `Started without the launcher window (launcher_world.py): ${w.state || '?'}`;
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
  if (!d) {
    start.disabled = stop.disabled = true;
    box.innerHTML = '<p class="muted">Reading...</p>';
    return;
  }
  start.disabled = !d.can_start || ctl.sending;
  stop.disabled = !d.can_stop || ctl.sending;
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

async function doStop(confirm) {
  const r = await send('/api/server/stop', { confirm });
  if (!r.ok && r.confirm) {
    ctl.ask = { text: r.error, yes: 'Stop anyway', act: () => doStop(true) };
  } else {
    ctl.note = r.ok ? '' : `Not stopped: ${r.error}`;
  }
  refreshControl();
}

export async function refreshControl() {
  try {
    const res = await fetch('/api/server/control');
    if (res.ok) ctl.data = await res.json();
  } catch { /* drawn as it was */ }
  draw();
}

export function setupControl() {
  $('#srv-start')?.addEventListener('click', async () => {
    ctl.ask = null;
    const r = await send('/api/server/start');
    ctl.note = r.ok ? '' : `Not started: ${r.error}`;
    refreshControl();
  });
  $('#srv-stop')?.addEventListener('click', () => {
    const d = ctl.data;
    const names = d?.running || [];
    const what = d?.owner === 'world' ? 'the server and its database' : `the running game server${names.length === 1 ? '' : 's'} (${names.join(', ')})`;
    ctl.ask = { text: `Stop ${what}?`, yes: 'Yes, stop', act: () => doStop(false) };
    ctl.note = '';
    draw();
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
