// "Server and local AI" parts of the World monitor page: which server programs run and whether the database
// answers (from /api/world, chips in the top bar), and the local AI (/api/ai): Ollama running or not, the models it holds in memory and
// the RAM and VRAM they use, with Load / Unload buttons for its models (2.11.0, POST /api/ai/model) and a Start Ollama
// button when it is not running (2.13.0, the same route with action "start"), Stop Ollama when it is (2.14.0, "stop").
// Plain DOM, no libraries.
const $ = (sel) => document.querySelector(sel);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = (n) => Number(n || 0).toLocaleString();

const PROGRAMS = [
  ['xi_connect', 'Login', 'xi_connect: logs you in'],
  ['xi_world', 'World', 'xi_world: the world server (parties, linkshells)'],
  ['xi_search', 'Search', 'xi_search: /sea and the auction house'],
  ['xi_profile', 'Profile', 'xi_profile: character profiles'],
  ['xi_map', 'Map', 'xi_map: the game simulation (zones, monsters, bots)'],
];

// MB as "812 MB" or "7.4 GB"
export function size(mb) {
  if (mb == null) return '-';
  return mb >= 1024 ? `${(mb / 1024).toFixed(1)} GB` : `${fmt(Math.round(mb))} MB`;
}

// seconds as "29 min" / "45 s" / "1 h 5 min"
export function inTime(s) {
  if (s == null) return 'stays loaded';
  if (s <= 0) return 'now';
  if (s < 60) return `${s} s`;
  const m = Math.round(s / 60);
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
}

function chip(on, label, title, text) {
  return `<span class="schip ${on == null ? 'unknown' : (on ? 'on' : 'off')}" title="${esc(title)}"><i></i>${esc(label)}${text ? ` <span class="muted">${esc(text)}</span>` : ''}</span>`;
}

// ------------------------------------------------------------------ server (from /api/world)
// (2026-12-03) the five server programs and the database as chips in the top bar, on every tab, left of the
// "Server running" pill (the Server tab no longer has its own copy)
export function drawServer(w) {
  const box = $('#top-chips');
  if (!box) return;
  if (!w) {
    box.innerHTML = '';
    return;
  }
  const s = w.server;
  const chips = PROGRAMS.map(([key, label, title]) => chip(s ? s.programs[key] : null, label,
    `${title}: ${s ? (s.programs[key] ? 'running' : 'stopped') : 'unknown (the process list could not be read)'}`,
    s ? (s.programs[key] ? 'running' : 'stopped') : '')).join('');
  const db = chip(w.db_ok, 'Database', w.db_ok ? 'MariaDB, the game database: answers' : `MariaDB: ${w.db_error || 'not reachable'}`,
    w.db_ok ? 'answers' : 'not reachable');
  box.innerHTML = `${chips}${db}`;
}

// ------------------------------------------------------------------ local AI (from /api/ai)
function gpuBar(gpu, modelsVram) {
  const total = Math.max(1, gpu.total_mb);
  const models = Math.min(modelsVram, gpu.used_mb);
  const other = Math.max(0, gpu.used_mb - models);
  const pct = (v) => `${((100 * v) / total).toFixed(1)}%`;
  return `<div class="gpu">
      <div class="gpu-head"><b>${esc(gpu.name)}</b><span class="muted">${size(gpu.used_mb)} of ${size(gpu.total_mb)} used, ${gpu.util}% busy</span></div>
      <div class="gpu-bar" role="img" aria-label="Graphics memory: Ollama ${size(models)}, everything else ${size(other)}, free ${size(total - gpu.used_mb)}">
        <i class="g-ai" style="width:${pct(models)}"></i><i class="g-other" style="width:${pct(other)}"></i>
      </div>
      <div class="gpu-legend"><span><i class="g-ai"></i>Ollama (AI models) ${size(models)}</span><span><i class="g-other"></i>game, Windows, other programs ${size(other)}</span><span><i class="g-free"></i>free ${size(total - gpu.used_mb)}</span></div>
    </div>`;
}

// (2.11.0) Load / Unload: what this page is doing (busy: name -> 'load' | 'unload'), the model picked to load and the
// last answer. The load bar is drawn again only when it changes, so the 5 s refresh does not close an open picker.
const aiCtl = { pick: '', busy: {}, note: '', bad: false, bound: false, last: null, starting: false, stopping: false, startNote: '', startBad: false };

// The installed models that are not loaded, as picker choices: [name, label]
export function loadChoices(a) {
  const loaded = new Set((a.models || []).map((m) => m.name));
  return (a.installed || []).filter((m) => !loaded.has(m.name)).map((m) => {
    const about = [[m.params, m.quant].filter(Boolean).join(' '), m.size_mb ? size(m.size_mb) : ''].filter(Boolean).join(', ');
    return [m.name, about ? `${m.name} (${about})` : m.name];
  });
}

function busyOf(a, name) {
  return aiCtl.busy[name] || (a.busy || {})[name] || null;
}

function loadBar(a) {
  if (!a.running) return '';
  const choices = loadChoices(a);
  const loading = Object.entries({ ...(a.busy || {}), ...aiCtl.busy }).filter(([, act]) => act === 'load').map(([n]) => n);
  if (!choices.some(([n]) => n === aiCtl.pick)) aiCtl.pick = choices.length ? choices[0][0] : '';
  let bar;
  if (!(a.installed || []).length) {
    bar = '<span class="muted">No models are installed in Ollama (ollama pull &lt;model&gt; installs one).</span>';
  } else if (!choices.length) {
    bar = '<span class="muted">Every installed model is loaded.</span>';
  } else {
    const opts = choices.map(([n, label]) => `<option value="${esc(n)}"${n === aiCtl.pick ? ' selected' : ''}>${esc(label)}</option>`).join('');
    const busy = loading.includes(aiCtl.pick);
    bar = `<label for="ai-pick">Load a model</label><select id="ai-pick">${opts}</select>
      <button type="button" class="btn small go" data-ai="load"${busy ? ' disabled' : ''}>${busy ? 'Loading...' : 'Load'}</button>
      <span class="muted">Ollama keeps it ${esc(String(a.keep_alive || '30m').replace(/m$/, ' min'))} after its last use, as after a chat in the game.</span>`;
  }
  const lines = loading.map((n) => `<p class="srv-line">Loading ${esc(n)}... a big model can take a minute.</p>`);
  if (aiCtl.note) lines.push(`<p class="srv-line${aiCtl.bad ? ' ai-bad' : ''}">${esc(aiCtl.note)}</p>`);
  return `<div class="ai-load-bar">${bar}</div>${lines.join('')}`;
}

async function modelAction(action, name) {
  if (!name || aiCtl.busy[name]) return;
  aiCtl.busy[name] = action;
  aiCtl.note = '';
  refreshAi();
  let r;
  try {
    const res = await fetch('/api/ai/model', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-World-Monitor': 'ai' }, body: JSON.stringify({ action, name }) });
    r = await res.json();
  } catch {
    r = { ok: false, error: 'the World monitor did not answer' };
  }
  delete aiCtl.busy[name];
  aiCtl.bad = !r.ok;
  aiCtl.note = r.ok
    ? (action === 'load' ? `Loaded ${name}${r.seconds != null ? ` in ${r.seconds} s` : ''}.` : `Unloaded ${name}.`)
    : `${action === 'load' ? 'Not loaded' : 'Not unloaded'}: ${r.error || 'no answer'}`;
  refreshAi();
}

// (2.13.0) Start Ollama: `ollama serve`, waited for until it answers (up to 20 s); (2.14.0) Stop Ollama: waited for
// until it no longer answers
async function ollamaAction(action) {
  if (aiCtl.starting || aiCtl.stopping) return;
  aiCtl[action === 'start' ? 'starting' : 'stopping'] = true;
  aiCtl.startNote = '';
  refreshAi();
  let r;
  try {
    const res = await fetch('/api/ai/model', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-World-Monitor': 'ai' }, body: JSON.stringify({ action }) });
    r = await res.json();
  } catch {
    r = { ok: false, error: 'the World monitor did not answer' };
  }
  aiCtl.starting = false;
  aiCtl.stopping = false;
  aiCtl.startBad = !r.ok;
  const took = r.seconds != null ? ` in ${r.seconds} s` : '';
  aiCtl.startNote = action === 'start'
    ? (r.ok ? `Ollama started${took}.` : `Ollama did not start: ${r.error || 'no answer'}`)
    : (r.ok ? `Ollama stopped${took}: its memory is free again.` : `Ollama was not stopped: ${r.error || 'no answer'}`);
  refreshAi();
}

// The "Ollama running" line, with its Stop button
export function runningLine(a, stopping = false) {
  const busy = stopping || a.stopping;
  const act = busy
    ? ' <button type="button" class="btn small danger" disabled>Stopping...</button>'
    : ' <button type="button" class="btn small danger" data-ai="stop" title="Stop Ollama on this PC (its loaded models leave memory; squad chat and bot chatter use short lines until it runs again)">Stop Ollama</button>';
  return `<p class="sys-state on">Ollama running <span class="muted">${a.version ? `v${esc(a.version)}` : ''}</span>${act}</p>`;
}

// The "Ollama not running" line: its Start button, or why there is none
export function startLine(a, starting = false) {
  const busy = starting || a.starting;
  const why = a.processes ? ' <span class="muted">(its programs are there but not answering yet)</span>' : '';
  let act = '';
  if (busy) act = ' <button type="button" class="btn small go" disabled>Starting...</button>';
  else if (a.installed_exe) act = ' <button type="button" class="btn small go" data-ai="start" title="Start Ollama (ollama serve) on this PC">Start Ollama</button>';
  else act = ' <span class="muted">Ollama is not installed on this PC (ollama.com)</span>';
  return `<p class="sys-state off">Ollama not running${why}${act}</p>`;
}

function bindAi(box) {
  if (aiCtl.bound) return;
  aiCtl.bound = true;
  box.addEventListener('click', (e) => {
    const b = e.target.closest('button[data-ai]');
    if (!b || b.disabled) return;
    if (b.dataset.ai === 'unload') modelAction('unload', b.dataset.name);
    else if (b.dataset.ai === 'start' || b.dataset.ai === 'stop') ollamaAction(b.dataset.ai);
    else modelAction('load', aiCtl.pick);
  });
  box.addEventListener('change', (e) => {
    if (e.target.id === 'ai-pick') {
      aiCtl.pick = e.target.value;
      aiCtl.last = null;    // (the button's Loading... state follows the picked model)
    }
  });
}

function drawAi(a) {
  const box = $('#sys-ai');
  if (!box) return;
  if (!a) {
    box.innerHTML = '<p class="empty">Could not read the local AI.</p>';
    aiCtl.last = null;
    return;
  }
  bindAi(box);
  if (!box.querySelector('.ai-main')) box.innerHTML = '<div class="ai-main"></div><div class="ai-load"></div>';
  const startNote = aiCtl.startNote ? `<p class="srv-line${aiCtl.startBad ? ' ai-bad' : ''}">${esc(aiCtl.startNote)}</p>` : '';
  const state = (a.running ? runningLine(a, aiCtl.stopping) : startLine(a, aiCtl.starting)) + startNote;
  const vramTotal = a.gpus.reduce((t, g) => t + g.total_mb, 0);
  // (2026-12-01) what Windows measures for Ollama's processes; Ollama's own figure can be far too low
  const measured = a.gpu_mb != null;
  const vram = measured ? a.gpu_mb : a.vram_mb;
  const vramNote = measured
    ? `measured by Windows${a.models.length ? `; Ollama says ${size(a.vram_mb)}` : ''}`
    : (a.models.length ? 'as Ollama reports it' : '');
  const tiles = [
    ['Ollama memory', a.processes ? size(a.ram_mb) : '-', a.processes ? `RAM of ${a.processes} Ollama process${a.processes === 1 ? '' : 'es'}` : 'not running'],
    ['Models loaded', fmt(a.models.length), a.models.length ? a.models.map((m) => m.name).join(', ') : (a.running ? 'none: loads at the first chat' : '-')],
    ['Ollama VRAM', a.processes ? size(vram) : '-', a.processes ? `${vramTotal ? `${Math.round((100 * vram) / vramTotal)}% of the card, ` : ''}${vramNote}` : ''],
    ['Models in RAM', a.models.length ? size(a.model_ram_mb) : '-', a.models.length ? (a.model_ram_mb ? 'did not fit in VRAM: slower' : 'none: all on the graphics card') : ''],
  ];
  const tileHtml = tiles.map(([label, value, note]) =>
    `<div class="ptile"><span class="t-label">${esc(label)}</span><span class="t-value">${esc(value)}</span><span class="t-note">${esc(note)}</span></div>`).join('');
  const rows = a.models.map((m) => `<tr>
      <td>${esc(m.name)}${m.params ? ` <span class="muted">${esc(m.params)}${m.quant ? ` ${esc(m.quant)}` : ''}</span>` : ''}</td>
      <td class="num">${size(m.size_mb)}</td>
      <td><span class="split" title="${m.gpu_pct}% on the graphics card"><i style="width:${m.gpu_pct}%"></i></span> ${m.gpu_pct}% GPU</td>
      <td class="num">${m.ctx ? fmt(m.ctx) : '-'}</td>
      <td>${esc(inTime(m.expires_in))}</td>
      <td class="act">${busyOf(a, m.name) === 'unload'
    ? '<button type="button" class="btn small danger" disabled>Unloading...</button>'
    : `<button type="button" class="btn small danger" data-ai="unload" data-name="${esc(m.name)}" title="Drop ${esc(m.name)} from memory now (the next chat loads it again)">Unload</button>`}</td></tr>`).join('');
  const table = a.models.length ? `<table class="grid models"><thead><tr><th>Model</th><th class="num">Size</th><th>Where</th><th class="num">Context</th><th>Unloads in</th><th></th></tr></thead><tbody>${rows}</tbody></table>` : '';
  const gpus = a.gpus.map((g) => gpuBar(g, vram)).join('');
  const autostart = a.autostart ? '<p class="sys-note">Ollama is set to start with Windows (its Startup shortcut). The launcher takes that away when it opens.</p>' : '';
  box.querySelector('.ai-main').innerHTML = `${state}<div class="perf-tiles ai-tiles">${tileHtml}</div>${table}`;
  const bar = `${loadBar(a)}${gpus}${autostart}`;
  if (bar !== aiCtl.last) {
    box.querySelector('.ai-load').innerHTML = bar;
    aiCtl.last = bar;
  }
}

export async function refreshAi() {
  let a = null;
  try {
    const res = await fetch('/api/ai');
    if (res.ok) a = await res.json();
  } catch {
    /* drawn as "could not read" */
  }
  drawAi(a);
}
