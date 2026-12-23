// The World monitor program itself against its files: what the page offers (Restart monitor, Reload page).
// DOM-free, tested with Node by tests/test_world_monitor_restart.py and tests/test_world_monitor_features.py.

// pageVersion: the files' version when this page was loaded (the page's own code is that version).
// Returns null when all is in step, else { kind: 'restart' | 'reload' | 'failed', text, action, button }.
export function monitorNotice(w, pageVersion) {
  const p = w && w.program;
  if (!p) {
    // a program from before 1.13.0 does not say what it is and has no restart: it must be started again by hand
    if (!w || !w.version || !pageVersion || w.version === pageVersion) return null;
    return { kind: 'failed', action: null, button: null,
      text: `The World monitor program is running version ${w.version}, older than this page, and cannot restart itself. Close it and start it again from the launcher (World page).` };
  }
  const files = p.files || {};
  if (p.restart_error) {
    return { kind: 'failed', action: 'restart', button: 'Try again',
      text: `Restart failed, so the monitor carries on as version ${p.version}: ${p.restart_error}` };
  }
  if (files.version && files.version !== p.version) {
    return { kind: 'restart', action: 'restart', button: 'Restart monitor',
      text: `The World monitor program is running version ${p.version}, but its files are version ${files.version}. Restart it to use them.` };
  }
  // (2.17.5) only a new VERSION asks for a restart: files saved while still being edited (same version) do not
  if (pageVersion && pageVersion !== p.version) {
    return { kind: 'reload', action: 'reload', button: 'Reload page',
      text: `This page is version ${pageVersion}, but the monitor now runs version ${p.version}. Reload the page.` };
  }
  return null;
}

// (2.75.1, user 2026-12-14: "if u can, refresh the existing page in browser") the monitor now runs a newer version
// than this page (it was restarted from another page, the launcher or a tool): the page reloads by itself, once per
// version (tried: the version a reload was last tried for, so a page that still comes back old never loops)
export function autoReload(notice, running, tried) {
  return Boolean(notice && notice.action === 'reload' && running && running !== tried);
}

// the version badge in the header: one version when all agree, else both
export function versionBadge(w, pageVersion) {
  const p = w && w.program;
  if (!p) {
    const old = Boolean(w && w.version && pageVersion && w.version !== pageVersion);
    return { text: w && w.version ? `v${w.version}${old ? ` running, page v${pageVersion}` : ''}` : '', title: 'World monitor version', stale: old };
  }
  const files = (p.files || {}).version;
  const started = new Date(p.started * 1000).toLocaleString();
  const title = [`Running: version ${p.version} (process ${p.pid}, started ${started})`,
    `Files: version ${files || '?'}`, `Page: version ${pageVersion || p.version}`].join('\n');
  if (files && files !== p.version) return { text: `v${p.version} running, v${files} on disk`, title, stale: true };
  if (pageVersion && pageVersion !== p.version) return { text: `page v${pageVersion}, monitor v${p.version}`, title, stale: true };
  return { text: `v${p.version}`, title, stale: false };
}

// (2.0.0) a live feed this game server does not write (world_monitor_features.py: the server add-on is not installed,
// or the server's squad code reports no lines). Returns the sentence the page shows (the program's "why"), or '' while
// the feed is there (or the program did not say: an older program, or the server's modules unreadable).
export function featureMissing(f) {
  if (!f || f.on !== false) return '';
  return f.why || `This server does not write ${f.what}.`;
}

// (2.6.0) a newer World monitor on GitHub (world_monitor_update.py, /api/update). dismissed: the version the user said
// "Later" to (it shows again for a newer one). Returns null, or { text, notes, url, button, why }.
export function updateNotice(u, dismissed) {
  if (!u || !u.available || !u.latest) return null;
  if (dismissed && dismissed === u.latest.version) return null;
  const notes = (u.latest.notes || '').split('\n').map((l) => l.replace(/^[-*#\s]+/, '').trim()).filter(Boolean)[0] || '';
  return {
    text: `World monitor ${u.latest.version} is available (you have ${u.current}).`,
    notes,
    url: u.latest.url || '',
    button: u.can_update ? 'Update now' : null,
    why: u.can_update ? '' : (u.busy ? 'An update is under way.' : (u.why_not ? `It is not updated from here: ${u.why_not}.` : '')),
  };
}

// (2.94.0, user 2026-12-23: "add button to Check update from github so that it can update more soon") What the Check for
// updates button says once GitHub was asked. u: the answer (null: the monitor did not answer).
export function checkResult(u) {
  if (!u) return { cls: 'bad', text: 'Check failed', title: 'The World monitor does not answer.' };
  if (u.error) return { cls: 'bad', text: 'Check failed', title: `GitHub could not be asked: ${u.error}` };
  if (u.available && u.latest) return { cls: 'ok', text: `${u.latest.version} is out`, title: 'See the notice at the top of the page.' };
  return { cls: 'ok', text: 'Up to date', title: `${u.current} is the newest version.` };
}

// (2.6.0) the server add-on (/api/world addon): installing it failed, or it changed after the map server started (the
// map server reads its Lua only when it starts). Returns null, or { kind, text }.
export function addonNotice(a) {
  if (!a) return null;
  if (a.install && a.install.ok === false) return { kind: 'failed', text: a.install.message };
  if (a.pending) {
    const at = (t) => new Date(t * 1000).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
    const when = a.map_started && a.changed ? ` (map server running since ${at(a.map_started)}; add-on changed ${at(a.changed)})` : '';
    // (2.66.0, user 2026-12-13: "Add restart add-on on monitor") with a button that does it
    return { kind: '', text: `The server add-on changed after the map server started, so the map server still runs the old one${when}. Restart the map server to load it: Restart add-on installs the add-on again and restarts the map server (anyone in the game is logged out).`, button: 'Restart add-on' };
  }
  return null;
}

// (2.66.0) The add-on banner as drawn. n: addonNotice(); act: the banner's Restart add-on under way or just tried:
// null, { stage: 'ask', text } (players are in the game: "Restart anyway" or Cancel), { stage: 'busy', text } or
// { stage: 'note', text, until } (what came of it, shown until that time at least). done: act is over (the add-on
// no longer waits for a restart, or a note's time is up): the caller forgets it.
export function addonBanner(n, act, now = Date.now()) {
  const pending = Boolean(n && n.button);
  const done = Boolean(act) && !pending && (act.stage === 'ask' || (act.stage === 'note' && now >= (act.until || 0)));
  const a = done ? null : act;
  if (!a) {
    if (!n) return { hidden: true, done };
    return { hidden: false, kind: n.kind, text: n.text, button: n.button || '', disabled: false, cancel: false, done };
  }
  if (a.stage === 'ask') return { hidden: false, kind: '', text: a.text, button: 'Restart anyway', disabled: false, cancel: true, done };
  if (a.stage === 'busy') return { hidden: false, kind: '', text: a.text, button: 'Restarting...', disabled: true, cancel: false, done };
  return { hidden: false, kind: '', text: a.text, button: pending ? n.button : '', disabled: false, cancel: false, done };
}

// (2.39.1) Asks /api/world one request at a time and gives up after ms. Before, the page asked every 5 s with no
// limit: a monitor that stopped answering piled up requests until all the browser's connections to it were waiting,
// and the page said "Connecting..." for good, even after the monitor came back. ask() returns null while the last
// request is still out (skip this tick), else a promise of the answer; a request past ms rejects with a TimeoutError.
export const WORLD_TIMEOUT_MS = 15000;
export function worldAsker(fetchFn, ms = WORLD_TIMEOUT_MS) {
  let pending = null;
  return () => {
    if (pending) return null;
    pending = (async () => {
      const res = await fetchFn('/api/world', { cache: 'no-store', signal: AbortSignal.timeout(ms) });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return res.json();
    })().finally(() => { pending = null; });
    return pending;
  };
}
