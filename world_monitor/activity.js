// "AI activity" panel of the World monitor page: every answer the local AI (Ollama) gave, from its log
// (/api/ai/activity): who asked, how long it took, prompt size, reading and writing speed, model loads and full
// re-reads, as tiles, a chart over time, one bar per helper and a table. Plain SVG, no libraries.
const $ = (sel) => document.querySelector(sel);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = (n) => Number(n || 0).toLocaleString();
const SVG = 'http://www.w3.org/2000/svg';

const state = {
  hours: Number(localStorage.getItem('xifo:wm:aiHours:v1') || 2),
  hidden: localStorage.getItem('xifo:wm:aiHidden:v1') === '1',
  data: null,
};

function store(key, value) {
  try { localStorage.setItem(key, value); } catch { /* storage blocked: keep it for this visit only */ }
}

// one colour per helper (the base name: "town crowd lines (ls)" is a town crowd line)
const SOURCES = [
  ['squad chat', 'src-squad', 'Squad chat'],
  ['town crowd lines', 'src-town', 'Town crowd lines'],
  ['bot players', 'src-bots', 'Bot players'],
];
export function sourceOf(who) {
  const hit = SOURCES.find(([key]) => (who || '').startsWith(key));
  return hit ? { cls: hit[1], label: who.replace(hit[0], hit[2]) } : { cls: 'src-other', label: who && who !== 'other / unknown' ? who : 'Other / unknown' };
}

export function secs(s) {
  if (s == null) return '-';
  if (s < 1) return `${Math.round(s * 1000)} ms`;
  if (s < 60) return `${s.toFixed(s < 10 ? 1 : 0)} s`;
  return `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`;
}

const clock = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });

// ------------------------------------------------------------------ tiles
function drawTiles(s) {
  const tiles = [
    ['Answers', fmt(s.count), s.count ? `busy ${secs(s.busy_s)} in all` : 'none in this time range', ''],
    ['Typical wait', secs(s.median_s), s.max_s != null ? `slowest ${secs(s.max_s)}` : '', s.median_s >= 10 ? 'hot' : ''],
    ['Reading speed', s.read_tps ? `${fmt(s.read_tps)}/s` : '-', s.prompt_median ? `tokens; prompts ~${fmt(s.prompt_median)} tokens` : 'prompt tokens a second', ''],
    ['Writing speed', s.write_tps ? `${s.write_tps}/s` : '-', 'reply tokens a second', ''],
    ['Model loads', fmt(s.loads), s.loads ? `${secs(s.load_s)} each on average` : 'stayed loaded', s.loads > 2 ? 'hot' : ''],
    ['Whole prompt re-read', s.count ? `${fmt(s.reprocessed)} of ${fmt(s.count)}` : '-', s.reuse_pct != null ? `${s.reuse_pct}% of prompt tokens reused on average` : '', ''],
    ['Errors', fmt(s.errors), s.errors ? 'Ollama answered with an error' : 'none', s.errors ? 'hot' : 'good'],
  ];
  $('#act-tiles').innerHTML = tiles.map(([label, value, note, cls]) =>
    `<div class="ptile ${cls}"><span class="t-label">${esc(label)}</span><span class="t-value">${esc(value)}</span><span class="t-note">${esc(note)}</span></div>`).join('');
}

// ------------------------------------------------------------------ chart: each answer's wait over time
function el(name, attrs = {}, parent = null) {
  const node = document.createElementNS(SVG, name);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (parent) parent.appendChild(node);
  return node;
}

function drawChart(d) {
  const box = $('#act-chart');
  box.innerHTML = '';
  const W = box.clientWidth || 500;
  const H = box.clientHeight || 180;
  const pad = { l: 44, r: 10, t: 14, b: 20 };
  const svg = el('svg', { width: W, height: H, viewBox: `0 0 ${W} ${H}`, class: 'svgchart' }, box);
  el('text', { x: pad.l, y: 10, class: 'c-title' }, svg).textContent = 'Wait for each answer';
  const rows = d.requests;
  const t1 = Math.floor(Date.now() / 1000);
  const t0 = t1 - d.hours * 3600;
  if (!rows.length) {
    el('text', { x: W / 2, y: H / 2 + 6, class: 'c-empty', 'text-anchor': 'middle' }, svg).textContent = 'No answers in this time range';
    return;
  }
  const top = Math.max(2, ...rows.map((r) => r.seconds));
  const yMax = top <= 5 ? 5 : top <= 10 ? 10 : top <= 30 ? 30 : Math.ceil(top / 30) * 30;
  const x = (t) => pad.l + ((t - t0) / (t1 - t0)) * (W - pad.l - pad.r);
  const y = (v) => H - pad.b - (Math.min(v, yMax) / yMax) * (H - pad.t - pad.b);
  for (const v of [0, yMax / 2, yMax]) {
    el('line', { x1: pad.l, x2: W - pad.r, y1: y(v), y2: y(v), class: v ? 'c-grid' : 'c-zero' }, svg);
    el('text', { x: pad.l - 6, y: y(v) + 4, class: 'c-axis', 'text-anchor': 'end' }, svg).textContent = `${v} s`;
  }
  const ticks = 5;
  for (let i = 0; i <= ticks; i++) {
    const t = t0 + ((t1 - t0) * i) / ticks;
    el('text', { x: x(t), y: H - 4, class: 'c-axis', 'text-anchor': i === 0 ? 'start' : i === ticks ? 'end' : 'middle' }, svg)
      .textContent = new Date(t * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  }
  for (const r of rows.slice().reverse()) {
    const src = sourceOf(r.who);
    const dot = el('circle', { cx: x(r.t), cy: y(r.seconds), r: r.load_s ? 5 : 3.2, class: `c-dot ${src.cls} ${r.load_s ? 'load' : ''} ${r.status >= 400 ? 'err' : ''}` }, svg);
    const tip = `${clock(r.t)}  ${src.label}: ${secs(r.seconds)}${r.load_s ? ` (loaded the model: ${secs(r.load_s)})` : ''}${r.status >= 400 ? `, error ${r.status}` : ''}`;
    el('title', {}, dot).textContent = tip;
  }
}

// ------------------------------------------------------------------ one bar per helper
function drawSources(s) {
  const max = Math.max(1, ...s.sources.map((x) => x.busy));
  $('#act-sources').innerHTML = s.sources.map((x) => {
    const src = sourceOf(x.who);
    return `<div class="bar" title="${esc(src.label)}: ${x.n} answers, ${secs(x.avg)} on average, slowest ${secs(x.max)}">
      <span class="b-label"><i class="sw ${src.cls}"></i>${esc(src.label)}</span>
      <span class="b-track"><i class="${src.cls}" style="width:${(100 * x.busy) / max}%"></i></span>
      <span class="b-value">${fmt(x.n)} <span class="muted">${secs(x.avg)}</span></span></div>`;
  }).join('') || '<p class="empty">No answers</p>';
}

// ------------------------------------------------------------------ warnings and the table
function drawWarnings(s) {
  const lines = [];
  if (s.dupes) {
    lines.push(`<li class="warn"><b>A second Ollama tried to start ${fmt(s.dupes)} times</b> while one was running (usually Ollama's own app
      opened twice, or started with Windows next to the launcher's). It wastes a little CPU and fills Ollama's log; closing the
      Ollama app from the tray stops it, and the launcher now stops every Ollama when it closes.</li>`);
  }
  for (const p of s.problems) {
    lines.push(`<li class="${p.level === 'ERROR' ? 'err' : ''}"><time>${esc(clock(p.last))}</time> Ollama ${esc(p.level === 'ERROR' ? 'error' : 'warning')}: ${esc(p.msg)}${p.n > 1 ? ` <span class="muted">(${fmt(p.n)} times)</span>` : ''}</li>`);
  }
  const box = $('#act-warn');
  box.hidden = !lines.length;
  box.innerHTML = lines.join('');
}

function drawTable(d) {
  const rows = d.requests.map((r) => {
    const src = sourceOf(r.who);
    const notes = [];
    if (r.load_s) notes.push(`<span class="tag k-quest">loaded the model ${esc(secs(r.load_s))}</span>`);
    if (r.reprocessed) notes.push('<span class="tag k-idle" title="Nothing of the last prompt could be reused">whole prompt re-read</span>');
    if (r.status >= 400) notes.push(`<span class="tag k-hunt">error ${r.status}</span>`);
    const reused = r.prompt && r.read != null && r.prompt > r.read ? ` <span class="muted">(${fmt(r.prompt - r.read)} reused)</span>` : '';
    return `<tr><td>${esc(clock(r.t))}</td>
      <td><i class="sw ${src.cls}"></i>${esc(src.label)}</td>
      <td class="num ${r.seconds >= 10 ? 'slow' : ''}">${esc(secs(r.seconds))}</td>
      <td class="num">${r.prompt != null ? fmt(r.prompt) : '-'}${reused}</td>
      <td class="num">${r.wrote != null ? fmt(r.wrote) : '-'}</td>
      <td class="num">${r.read_tps ? fmt(r.read_tps) : '-'}</td>
      <td class="num">${r.write_tps ?? '-'}</td>
      <td>${esc(r.model || '')}</td>
      <td>${notes.join(' ')}</td></tr>`;
  }).join('');
  $('#act-table tbody').innerHTML = rows || '<tr><td colspan="9" class="empty">No answers in this time range</td></tr>';
  $('#act-count').textContent = d.total > d.shown ? `newest ${fmt(d.shown)} of ${fmt(d.total)}` : `${fmt(d.total)}`;
  $('#act-log').textContent = d.log ? `from ${d.log}` : 'Ollama\'s log was not found';
}

// ------------------------------------------------------------------ refresh and controls
function drawAll() {
  $('#act-body').hidden = state.hidden;
  $('#act-toggle').textContent = state.hidden ? 'Show' : 'Hide';
  $('#activity').classList.toggle('collapsed', state.hidden);
  document.querySelectorAll('#act-range button').forEach((b) => b.classList.toggle('on', Number(b.dataset.hours) === state.hours));
  if (state.hidden || !state.data) return;
  drawTiles(state.data.summary);
  drawChart(state.data);
  drawSources(state.data.summary);
  drawWarnings(state.data.summary);
  drawTable(state.data);
}

export async function refreshActivity() {
  if (state.hidden) { drawAll(); return; }
  try {
    const res = await fetch(`/api/ai/activity?hours=${state.hours}`);
    if (!res.ok) throw new Error();
    state.data = await res.json();
  } catch {
    return;
  }
  drawAll();
}

export function setupActivity() {
  $('#act-range').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-hours]');
    if (!b) return;
    state.hours = Number(b.dataset.hours);
    store('xifo:wm:aiHours:v1', String(state.hours));
    refreshActivity();
  });
  $('#act-toggle').addEventListener('click', () => {
    state.hidden = !state.hidden;
    store('xifo:wm:aiHidden:v1', state.hidden ? '1' : '0');
    refreshActivity();
  });
  let timer = null;
  window.addEventListener('resize', () => {
    clearTimeout(timer);
    timer = setTimeout(drawAll, 150);
  });
  drawAll();
}
