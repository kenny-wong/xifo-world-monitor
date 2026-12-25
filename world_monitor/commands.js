// Commands tab: every in-game "!" command of the server (GET /api/commands, read from the server folder by
// world_monitor_commands.py), by GM level, with how to use it and what it does. (2026-12-03) a tab of index.html:
// app.js calls setupCommands() once and showCommands() when the tab opens.
import { filterCommands, groupCommands, howLines, levelCounts, originCounts } from './commands-view.js';

const $ = (sel) => document.querySelector(sel);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// filters live in the address (#tab=commands&level=1&q=zone&cmd=zone), so a reload or a bookmark keeps them; another
// tab's address gives none
const hashParams = new URLSearchParams(location.hash.slice(1));
const params = hashParams.get('tab') === 'commands' ? hashParams : new URLSearchParams();
const view = {
  q: params.get('q') || '',
  level: params.has('level') ? Number(params.get('level')) : null,
  group: params.get('group') || '',
  origin: params.get('origin') || '',
  char: params.get('char') ? Number(params.get('char')) : null,
  mine: params.get('mine') === '1',
  cmd: params.get('cmd') || null,
};
let data = null;

function saveView() {
  const p = new URLSearchParams();
  p.set('tab', 'commands');
  if (view.q) p.set('q', view.q);
  if (view.level != null) p.set('level', view.level);
  if (view.group) p.set('group', view.group);
  if (view.origin) p.set('origin', view.origin);
  if (view.char != null) p.set('char', view.char);
  if (view.mine) p.set('mine', '1');
  if (view.cmd) p.set('cmd', view.cmd);
  history.replaceState(null, '', `#${p}`);
}

const player = () => (data?.players || []).find((p) => p.id === view.char) || null;
const levelInfo = (n) => (data?.levels || []).find((l) => l.level === n) || { level: n, title: `Level ${n}`, who: '', adds: '', extra: [] };
const ORIGIN_KEYS = ['lsb', 'phoenix', 'xifo', 'mine'];
const originInfo = (k) => (data?.origin_info || []).find((o) => o.key === k) || { key: k, label: k || '?', name: k || '?', about: '' };
const originBadge = (k) => `<span class="org org-${esc(k)}" title="${esc(originInfo(k).name)}: ${esc(originInfo(k).about)}">${esc(originInfo(k).label)}</span>`;
const badge = (n) => `<span class="lv lv${n}" title="GM level ${n}: ${esc(levelInfo(n).title)}">${n}</span>`;

// ------------------------------------------------------------------ GM level cards
function drawLevels() {
  const counts = levelCounts(data.commands);
  const who = player();
  $('#level-cards').innerHTML = [0, 1, 2, 3, 4, 5].map((n) => {
    const info = levelInfo(n);
    const open = who ? n <= who.gm : null;
    const state = open == null ? '' : open ? ' open' : ' locked';
    const tag = who && who.gm === n ? `<span class="you">${esc(who.name)}</span>` : '';
    const lock = open === false ? '<span class="lock" title="Not open to this character">locked</span>' : '';
    return `<button class="lcard${state}${view.level === n ? ' sel' : ''}" data-level="${n}" aria-pressed="${view.level === n}">
      <span class="l-top">${badge(n)}<b>${esc(info.title)}</b>${tag}${lock}</span>
      <span class="l-count"><b>${counts.at[n]}</b> commands at this level, <b>${counts.upTo[n]}</b> usable in all</span>
      <span class="l-who">${esc(info.who)}</span>
    </button>`;
  }).join('');
  $('#level-cards').querySelectorAll('.lcard').forEach((b) => b.addEventListener('click', () => {
    const n = Number(b.dataset.level);
    view.level = view.level === n ? null : n;
    redraw();
  }));

  const box = $('#level-detail');
  if (view.level == null) {
    box.hidden = true;
  } else {
    const info = levelInfo(view.level);
    box.hidden = false;
    box.innerHTML = `<h3>${badge(view.level)} Level ${view.level}: ${esc(info.title)}</h3>
      <p>${esc(info.adds)}</p>
      ${info.extra?.length ? `<p class="muted">Also, without typing a command:</p><ul>${info.extra.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}`;
  }
}

// ------------------------------------------------------------------ the list
function drawOrigins(who) {
  // counts follow the other filters (level, group, search), so each button says how many it would show
  const counts = originCounts(filterCommands(data.commands, { ...view, origin: '', gm: who ? who.gm : null }));
  const total = ORIGIN_KEYS.reduce((a, k) => a + counts[k], 0);
  const button = (k, label, n, title) => `<button class="${k ? `org-btn org-${k}` : 'org-btn'}${view.origin === k ? ' on' : ''}" data-origin="${k}"
    aria-pressed="${view.origin === k}" title="${esc(title)}">${label} <span class="n">${n}</span></button>`;
  $('#origins').innerHTML = `<span class="muted">From</span>` + button('', 'All', total, 'Every origin')
    + ORIGIN_KEYS.map((k) => button(k, esc(originInfo(k).label), counts[k], `${originInfo(k).name}: ${originInfo(k).about}`)).join('')
    + (data.origins_from === 'folder' ? '<span class="hint">(by folder: this server copy has no git history)</span>' : '');
  $('#origins').querySelectorAll('.org-btn').forEach((b) => b.addEventListener('click', () => {
    view.origin = view.origin === b.dataset.origin ? '' : b.dataset.origin;
    saveView();
    drawList();
  }));
}

function drawList() {
  const who = player();
  drawOrigins(who);
  const rows = filterCommands(data.commands, { ...view, gm: who ? who.gm : null });
  const groups = groupCommands(rows, data.group_order || []);
  $('#cmd-count').textContent = rows.length === data.commands.length ? `(${rows.length})` : `(${rows.length} of ${data.commands.length})`;
  if (!rows.length) {
    $('#list').innerHTML = '<div class="empty">No command matches. Clear the search or pick another level.</div>';
    return;
  }
  $('#list').innerHTML = groups.map(([group, list]) => `
    <div class="cgroup" role="presentation"><h3>${esc(group)} <span class="muted">${list.length}</span></h3></div>
    ${list.map((c) => {
      const locked = who && c.level > who.gm;
      const what = c.note?.what || c.summary || 'No description in its file.';
      const first = howLines(c)[0]?.[0] || '';
      const use = first === `!${c.name}` ? '' : first;
      return `<button class="crow${view.cmd === c.name ? ' sel' : ''}${locked ? ' locked' : ''}" role="listitem" data-name="${esc(c.name)}">
        <span class="c-name">!${esc(c.name)}</span>${badge(c.level)}${originBadge(c.origin)}
        <span class="c-what">${esc(what)}</span>
        <code class="c-use">${esc(use)}</code>
      </button>`;
    }).join('')}`).join('');
  $('#list').querySelectorAll('.crow').forEach((b) => b.addEventListener('click', () => {
    view.cmd = b.dataset.name;
    saveView();
    $('#list').querySelectorAll('.crow.sel').forEach((x) => x.classList.remove('sel'));
    b.classList.add('sel');
    drawDetail();
    // narrow window: the details sit under the list, so bring them into view
    if (matchMedia('(max-width: 1150px)').matches) $('#cmd').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }));
}

// ------------------------------------------------------------------ one command
function originText(c) {
  const info = originInfo(c.origin);
  const when = c.origin_how === 'new' ? 'Made on this PC and not committed yet.'
    : c.origin_how === 'folder' ? 'Decided by its folder (this server copy has no git history).'
      : c.origin_how === 'note' ? 'Set by hand in the notes file.'
        : c.added ? `Added ${esc(c.added)}.` : '';
  const changed = (c.changed_by || []).map((k) => (k === 'mine' ? 'you' : esc(originInfo(k).name))).join(' and ');
  return `<p class="cd-origin">${originBadge(c.origin)} <span><b>${esc(info.name)}</b>: ${esc(info.about)} ${when}
    ${changed ? `<br><span class="changed">Changed since by ${changed}.</span>` : ''}</span></p>`;
}

function drawDetail() {
  const box = $('#cmd');
  const c = data.commands.find((x) => x.name === view.cmd);
  if (!c) {
    box.innerHTML = '<div class="empty">Pick a command to see how to use it and what it does.</div>';
    return;
  }
  const info = levelInfo(c.level);
  const who = player();
  const note = c.note || {};
  const how = howLines(c);
  const can = who ? (c.level <= who.gm
    ? `<p class="ok">${esc(who.name)} (GM level ${who.gm}) can use it.</p>`
    : `<p class="warn">${esc(who.name)} is GM level ${who.gm}, so ${esc(who.name)} can't use it. It needs GM level ${c.level} or higher.</p>`) : '';
  const others = [...(c.aliases || [])].map((a) => `!${esc(a)}`).join(', ');
  box.innerHTML = `
    <div class="cd-head">
      <h2>!${esc(c.name)}</h2>
      <button class="copy" data-copy="!${esc(c.name)} " title="Copy to paste in the game's chat">Copy</button>
    </div>
    <p class="cd-level">${badge(c.level)} GM level ${c.level}: ${esc(info.title)}${c.level === 0 ? ', every character' : ' and higher'}</p>
    ${can}
    ${originText(c)}
    <h3>What it does</h3>
    <p>${esc(note.what || c.summary || 'Its file has no description.')}</p>
    <h3>How to use it</h3>
    ${how.length ? `<table class="how"><tbody>${how.map(([u, m]) => `<tr><td><code>${esc(u)}</code></td><td>${esc(m)}</td></tr>`).join('')}</tbody></table>`
      : `<p><code>!${esc(c.name)}</code></p>`}
    ${c.param_kinds?.length && !note.how ? `<p class="muted small">Reads up to ${c.param_kinds.length} value${c.param_kinds.length > 1 ? 's' : ''} after the name: ${esc(c.param_kinds.join(', '))}. Where a player name is optional, leaving it out means yourself.</p>` : ''}
    ${note.example ? `<h3>Example</h3><p><code>${esc(note.example)}</code></p>` : ''}
    ${note.effect ? `<h3>What happens</h3><p>${esc(note.effect)}</p>` : ''}
    ${note.warn ? `<p class="warn">${esc(note.warn)}</p>` : ''}
    ${c.details?.length ? `<details class="src"><summary>From the command's own file</summary><pre>${esc(c.details.join('\n'))}</pre></details>` : ''}
    <dl class="facts">
      ${others ? `<dt>Also typed as</dt><dd>${others}</dd>` : ''}
      <dt>Group</dt><dd>${esc(c.group)}</dd>
      <dt>File</dt><dd><code>${esc(c.source)}</code></dd>
      ${c.level_by ? `<dt>GM level set by</dt><dd><code>${esc(c.level_by)}</code></dd>` : ''}
      ${c.replaces ? `<dt>Replaces</dt><dd><code>${esc(c.replaces)}</code></dd>` : ''}
    </dl>`;
  box.querySelector('.copy').addEventListener('click', async (e) => {
    const btn = e.currentTarget;
    try {
      await navigator.clipboard.writeText(btn.dataset.copy);
      btn.textContent = 'Copied';
    } catch {
      btn.textContent = 'Copy failed';
    }
    setTimeout(() => { btn.textContent = 'Copy'; }, 1500);
  });
}

// ------------------------------------------------------------------ toolbar
function drawToolbar() {
  const groups = groupCommands(data.commands, data.group_order || []).map(([g]) => g);
  $('#group').innerHTML = '<option value="">Every group</option>' + groups.map((g) => `<option${g === view.group ? ' selected' : ''}>${esc(g)}</option>`).join('');
  $('#char').innerHTML = '<option value="">every GM level</option>' + (data.players || []).map((p) =>
    `<option value="${p.id}"${p.id === view.char ? ' selected' : ''}>${esc(p.name)} (GM ${p.gm})</option>`).join('');
  const who = player();
  $('#mine').disabled = !who;
  $('#mine').checked = !!who && view.mine;
  $('#mine-label').textContent = who ? `only what ${who.name} can use` : 'only what a character can use (pick one)';
  $('#set-level').innerHTML = (data.set_level || []).map((x) => `<li>${esc(x)}</li>`).join('');
  const notes = [];
  if (data.db_error) notes.push(`Your characters' GM levels are not shown: ${data.db_error}`);
  if (data.errors?.length) notes.push(...data.errors);
  $('#cmd-notice').hidden = !notes.length;
  $('#cmd-notice').textContent = notes.join(' ');
}

function redraw() {
  saveView();
  drawLevels();
  drawList();
  drawDetail();
}

async function load() {
  try {
    const res = await fetch('api/commands', { cache: 'no-store' });
    if (!res.ok) throw new Error(`${res.status}`);
    data = await res.json();
  } catch (e) {
    $('#cmd-notice').hidden = false;
    $('#cmd-notice').textContent = `Could not read the commands from world_monitor.py (${e.message}). Is it still running?`;
    return;
  }
  if (view.char == null && data.players?.length === 1) view.char = data.players[0].id;
  if (view.char != null && !player()) view.char = null;
  drawToolbar();
  redraw();
}

const shown = () => !$('.view-commands').hidden;
let loading = null;

// Once, at the page's start: the controls.
export function setupCommands() {
  $('#cmd-q').value = view.q;
  $('#cmd-q').addEventListener('input', (e) => { view.q = e.target.value; saveView(); drawList(); });
  $('#group').addEventListener('change', (e) => { view.group = e.target.value; saveView(); drawList(); });
  $('#mine').addEventListener('change', (e) => { view.mine = e.target.checked; saveView(); drawList(); });
  $('#char').addEventListener('change', (e) => {
    view.char = e.target.value ? Number(e.target.value) : null;
    if (view.char == null) view.mine = false;
    drawToolbar();
    redraw();
  });
  document.addEventListener('keydown', (e) => {
    if (shown() && e.key === '/' && document.activeElement !== $('#cmd-q')) { e.preventDefault(); $('#cmd-q').focus(); }
  });
  // a GM level changed in the database shows up when you come back to the page
  document.addEventListener('visibilitychange', () => { if (!document.hidden && data && shown()) load(); });
}

// When the tab opens (and at each refresh while it is open): the commands are read once, then the address keeps the
// filters.
export function showCommands() {
  if (!data) {
    if (!loading) loading = load().finally(() => { loading = null; });
    return;
  }
  saveView();
}
