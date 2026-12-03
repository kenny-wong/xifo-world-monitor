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
  if (files.changed && files.changed.length) {
    return { kind: 'restart', action: 'restart', button: 'Restart monitor',
      text: `The World monitor's program files changed after it started (${files.changed.join(', ')}). Restart it to use them.` };
  }
  if (pageVersion && pageVersion !== p.version) {
    return { kind: 'reload', action: 'reload', button: 'Reload page',
      text: `This page is version ${pageVersion}, but the monitor now runs version ${p.version}. Reload the page.` };
  }
  return null;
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

// (2.0.0) a live feed this game server cannot write (world_monitor_features.py): a plain XIFO server has no live bot
// file or party feed, and the NM feeds come only with the server add-on. Returns the sentence the page shows, or ''
// while the feed is there (or the program did not say: an older program, or the server's modules unreadable).
export function featureMissing(f) {
  if (!f || f.on !== false) return '';
  return `This server does not write ${f.what} (${f.file} comes with ${f.from}).`;
}
