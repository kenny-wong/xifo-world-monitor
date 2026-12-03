// "Server and local AI" parts of the World monitor page: which server programs run and whether the database
// answers (from /api/world, chips in the top bar), and the local AI (/api/ai): Ollama running or not, the models it holds in memory and
// the RAM and VRAM they use. Plain DOM, no libraries.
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

function drawAi(a) {
  const box = $('#sys-ai');
  if (!box) return;
  if (!a) {
    box.innerHTML = '<p class="empty">Could not read the local AI.</p>';
    return;
  }
  const state = a.running
    ? `<p class="sys-state on">Ollama running <span class="muted">${a.version ? `v${esc(a.version)}` : ''}</span></p>`
    : `<p class="sys-state off">Ollama not running${a.processes ? ' <span class="muted">(its programs are there but not answering yet)</span>' : ''}</p>`;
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
      <td>${esc(inTime(m.expires_in))}</td></tr>`).join('');
  const table = a.models.length ? `<table class="grid models"><thead><tr><th>Model</th><th class="num">Size</th><th>Where</th><th class="num">Context</th><th>Unloads in</th></tr></thead><tbody>${rows}</tbody></table>` : '';
  const gpus = a.gpus.map((g) => gpuBar(g, vram)).join('');
  const autostart = a.autostart ? '<p class="sys-note">Ollama is set to start with Windows (its Startup shortcut). The launcher takes that away when it opens.</p>' : '';
  box.innerHTML = `${state}<div class="perf-tiles ai-tiles">${tileHtml}</div>${table}${gpus}${autostart}`;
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
