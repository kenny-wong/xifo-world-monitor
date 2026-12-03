// Server performance strip of the World monitor page: a table of every server program and the database (CPU, memory,
// how long it has run, the last 10 minutes of CPU), then xi_map's tiles, two small time charts sharing one time axis
// (bots online, CPU), and average CPU by bots online. Plain SVG, no libraries.
const $ = (sel) => document.querySelector(sel);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = (n) => Number(n || 0).toLocaleString();
const SVG = 'http://www.w3.org/2000/svg';
const LIMIT_CPU = 95;

const state = {
  hours: Number(localStorage.getItem('xifo:wm:perfHours:v1') || 2),
  data: null,
  hoverT: null,
};

function store(key, value) {
  try { localStorage.setItem(key, value); } catch { /* storage blocked: keep it for this visit only */ }
}

const timeOf = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

// ------------------------------------------------------------------ tooltip
const tip = () => $('#tip');
function showTip(html, x, y) {
  const el = tip();
  el.innerHTML = html;
  el.hidden = false;
  const w = el.offsetWidth;
  const h = el.offsetHeight;
  el.style.left = `${Math.min(window.innerWidth - w - 8, x + 14)}px`;
  el.style.top = `${Math.max(8, y - h - 10)}px`;
}
function hideTip() { tip().hidden = true; }

// ------------------------------------------------------------------ tiles
// ------------------------------------------------------------------ every server program (2026-12-03)
// An SVG path for a sparkline of `values` in a w x h box, 0 at the bottom and `top` (at least 10) at the top. DOM-free
// (tested).
export function sparkPath(values, w, h, top = 0) {
  if (!values || values.length < 2) return '';
  const most = Math.max(10, top, ...values);
  const step = w / (values.length - 1);
  return values.map((v, i) => `${i ? 'L' : 'M'}${(i * step).toFixed(1)} ${(h - (h * Math.max(0, v)) / most).toFixed(1)}`).join(' ');
}

// How long a program has run, in words: "45 s", "12 min", "3 h 5 min", "2 d 4 h". DOM-free (tested).
export function upText(s) {
  if (s == null) return '-';
  if (s < 60) return `${s} s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m} min`;
  const h = Math.floor(m / 60);
  if (h < 48) return `${h} h ${m % 60} min`;
  return `${Math.floor(h / 24)} d ${h % 24} h`;
}

function drawPrograms(d) {
  const box = $('#perf-programs');
  if (!box) return;
  const rows = d.programs || [];
  const running = rows.filter((r) => r.running && r.readable);
  const total = { cpu: running.reduce((a, r) => a + (r.cpu || 0), 0), mem: running.reduce((a, r) => a + (r.mem || 0), 0) };
  const body = rows.map((r) => {
    const state = !r.running ? '<span class="pg-off">stopped</span>' : '';
    const cpu = !r.running ? '' : !r.readable ? '<span class="muted" title="Windows does not give out the numbers of this program (it runs as a service with other rights)">not readable</span>'
      : r.cpu == null ? '<span class="muted">reading...</span>' : `${r.cpu.toFixed(1)}%`;
    const path = r.running && r.readable ? sparkPath(r.spark, 120, 22) : '';
    return `<tr class="${r.running ? 'on' : 'off'}">
      <td><span class="pg-dot"></span><b>${esc(r.label)}</b> <span class="muted">${esc(r.key === 'db' ? 'MariaDB' : r.key)}</span><div class="pg-what">${esc(r.what)}</div></td>
      <td class="num">${cpu}${state}</td><td class="num">${r.running && r.readable && r.mem != null ? `${fmt(r.mem)} MB` : ''}</td>
      <td class="num">${r.running ? upText(r.up) : ''}</td>
      <td class="pg-spark">${path ? `<svg viewBox="0 -1 120 24" preserveAspectRatio="none" aria-label="CPU over the last 10 minutes"><path d="${path}"/></svg>` : ''}</td></tr>`;
  }).join('');
  box.innerHTML = `<table class="grid pg-table"><thead><tr><th>Program</th><th class="num" title="Share of one core (100% = one core full)">CPU</th>
    <th class="num">Memory</th><th class="num">Running for</th><th>CPU, last 10 min</th></tr></thead><tbody>${body}</tbody>
    <tfoot><tr><td>All readable programs</td><td class="num">${total.cpu.toFixed(1)}%</td><td class="num">${fmt(total.mem)} MB</td><td></td><td></td></tr></tfoot></table>`;
}

function drawTiles(d) {
  const now = d.now;
  const limit = d.limit;
  const tiles = [
    ['CPU now', now ? `${Math.round(now.cpu)}%` : '-', now ? (now.warmup ? 'warming up (loading the world)' : 'of one core') : 'map server not running', now && now.cpu >= 90 ? 'hot' : ''],
    ['Bots online', now ? fmt(now.bots) : '-', now ? `memory ${fmt(now.mem)} MB` : '', ''],
    ['Overload warnings', fmt(d.warnings), d.warnings ? 'the server fell behind' : 'none: never fell behind', d.warnings ? 'hot' : 'good'],
    ['Estimated limit', limit ? `~${fmt(limit.bots)}` : '-', limit
      ? `bots online at ${limit.cpu}% avg CPU (+${limit.per100}% per 100 bots${limit.bots > limit.highest_seen ? `; seen up to ${fmt(limit.highest_seen)}` : ''})`
      : 'needs more readings at different bot counts', ''],
  ];
  $('#perf-tiles').innerHTML = tiles.map(([label, value, note, cls]) =>
    `<div class="ptile ${cls}"><span class="t-label">${esc(label)}</span><span class="t-value">${esc(value)}</span><span class="t-note">${esc(note)}</span></div>`).join('');
}

// ------------------------------------------------------------------ the two time charts
function el(name, attrs = {}, parent = null) {
  const node = document.createElementNS(SVG, name);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (parent) parent.appendChild(node);
  return node;
}

function niceMax(v, step) {
  return Math.max(step, Math.ceil((v * 1.1) / step) * step);
}

function timeChart(box, points, key, { yMax, step, unit, cls, refLine, showAxis }) {
  box.innerHTML = '';
  const W = box.clientWidth || 400;
  const H = box.clientHeight || 70;
  const pad = { l: 44, r: 10, t: 14, b: showAxis ? 18 : 4 };
  const svg = el('svg', { width: W, height: H, viewBox: `0 0 ${W} ${H}`, class: 'svgchart' }, box);
  el('text', { x: pad.l, y: 10, class: 'c-title' }, svg).textContent = box.dataset.label;
  if (points.length < 2) {
    el('text', { x: W / 2, y: H / 2 + 6, class: 'c-empty', 'text-anchor': 'middle' }, svg).textContent = 'No readings in this time range';
    return null;
  }
  const t0 = points[0].t;
  const t1 = points[points.length - 1].t;
  const x = (t) => pad.l + ((t - t0) / Math.max(1, t1 - t0)) * (W - pad.l - pad.r);
  const y = (v) => H - pad.b - (Math.min(v, yMax) / yMax) * (H - pad.t - pad.b);

  // recessive grid: zero line and the top value
  for (const v of [0, yMax / 2, yMax]) {
    el('line', { x1: pad.l, x2: W - pad.r, y1: y(v), y2: y(v), class: v === 0 ? 'c-base' : 'c-grid' }, svg);
    el('text', { x: pad.l - 6, y: y(v) + 4, class: 'c-axis', 'text-anchor': 'end' }, svg).textContent = `${fmt(v)}${unit}`;
  }
  if (refLine != null && refLine <= yMax) {
    el('line', { x1: pad.l, x2: W - pad.r, y1: y(refLine), y2: y(refLine), class: 'c-ref' }, svg);
    el('text', { x: W - pad.r, y: y(refLine) - 3, class: 'c-axis', 'text-anchor': 'end' }, svg).textContent = `${refLine}% limit`;
  }
  if (showAxis) {
    const ticks = 6;
    for (let i = 0; i <= ticks; i += 1) {
      const t = t0 + ((t1 - t0) * i) / ticks;
      el('text', { x: x(t), y: H - 4, class: 'c-axis', 'text-anchor': i === 0 ? 'start' : (i === ticks ? 'end' : 'middle') }, svg).textContent = timeOf(t);
    }
  }

  // the line, broken where the server was not running (a gap longer than 4 steps)
  const gapAfter = Math.max(60, ((t1 - t0) / points.length) * 4);
  let d = '';
  points.forEach((p, i) => {
    const jump = i === 0 || p.t - points[i - 1].t > gapAfter;
    d += `${jump ? 'M' : 'L'}${x(p.t).toFixed(1)},${y(p[key]).toFixed(1)}`;
  });
  el('path', { d, class: `c-line ${cls}` }, svg);
  // overload warnings: a marker on the CPU line where they happened
  if (key === 'cpu') {
    for (const p of points.filter((q) => q.warn > 0)) {
      el('circle', { cx: x(p.t), cy: y(p.cpu), r: 4, class: 'c-warn' }, svg);
    }
  }
  const cross = el('line', { y1: pad.t, y2: H - pad.b, class: 'c-cross', visibility: 'hidden' }, svg);
  const dot = el('circle', { r: 4, class: `c-dot ${cls}`, visibility: 'hidden' }, svg);
  return { svg, x, y, pad, W, cross, dot, key };
}

function nearest(points, t) {
  let best = points[0];
  for (const p of points) if (Math.abs(p.t - t) < Math.abs(best.t - t)) best = p;
  return best;
}

function drawTimeline(d) {
  const points = d.timeline || [];
  const bots = timeChart($('#chart-bots'), points, 'bots', {
    yMax: niceMax(Math.max(0, ...points.map((p) => p.bots)), 100), unit: '', cls: 's-bots', showAxis: false,
  });
  const cpu = timeChart($('#chart-cpu'), points, 'cpu', {
    yMax: Math.max(100, niceMax(Math.max(0, ...points.map((p) => p.cpu)), 25)), unit: '%', cls: 's-cpu', refLine: LIMIT_CPU, showAxis: true,
  });
  if (!bots || !cpu) return;
  const charts = [bots, cpu];
  const t0 = points[0].t;
  const t1 = points[points.length - 1].t;
  const move = (e) => {
    const box = e.currentTarget.getBoundingClientRect();
    const frac = (e.clientX - box.left - bots.pad.l) / (bots.W - bots.pad.l - bots.pad.r);
    const p = nearest(points, t0 + Math.max(0, Math.min(1, frac)) * (t1 - t0));
    for (const c of charts) {
      const px = c.x(p.t);
      c.cross.setAttribute('x1', px);
      c.cross.setAttribute('x2', px);
      c.cross.setAttribute('visibility', 'visible');
      c.dot.setAttribute('cx', px);
      c.dot.setAttribute('cy', c.y(p[c.key]));
      c.dot.setAttribute('visibility', 'visible');
    }
    showTip(`<b>${timeOf(p.t)}</b><br><i class="sw s-bots"></i>${fmt(p.bots)} bots online<br><i class="sw s-cpu"></i>${p.cpu}% CPU${p.warmup ? ' (warm-up)' : ''}<br>${fmt(p.mem)} MB${p.warn ? `<br><b class="warn">${p.warn} overload warning${p.warn === 1 ? '' : 's'}</b>` : ''}`, e.clientX, e.clientY);
  };
  const leave = () => {
    for (const c of charts) {
      c.cross.setAttribute('visibility', 'hidden');
      c.dot.setAttribute('visibility', 'hidden');
    }
    hideTip();
  };
  for (const c of charts) {
    c.svg.addEventListener('mousemove', move);
    c.svg.addEventListener('mouseleave', leave);
  }
}

// ------------------------------------------------------------------ CPU by bots online
function drawBuckets(d) {
  const box = $('#chart-buckets');
  box.innerHTML = '';
  const rows = d.buckets || [];
  $('#buckets-note').textContent = d.since ? `(${fmt(d.samples)} readings since ${new Date(d.since * 1000).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })})` : '';
  const W = box.clientWidth || 400;
  const H = box.clientHeight || 150;
  const pad = { l: 44, r: 10, t: 8, b: 30 };
  const svg = el('svg', { width: W, height: H, viewBox: `0 0 ${W} ${H}`, class: 'svgchart' }, box);
  if (!rows.length) {
    el('text', { x: W / 2, y: H / 2, class: 'c-empty', 'text-anchor': 'middle' }, svg).textContent = 'No readings yet';
    return;
  }
  const yMax = Math.max(100, niceMax(Math.max(...rows.map((r) => r.avg)), 25));
  const y = (v) => H - pad.b - (Math.min(v, yMax) / yMax) * (H - pad.t - pad.b);
  for (const v of [0, 50, 100].filter((q) => q <= yMax)) {
    el('line', { x1: pad.l, x2: W - pad.r, y1: y(v), y2: y(v), class: v === 0 ? 'c-base' : 'c-grid' }, svg);
    el('text', { x: pad.l - 6, y: y(v) + 4, class: 'c-axis', 'text-anchor': 'end' }, svg).textContent = `${v}%`;
  }
  el('line', { x1: pad.l, x2: W - pad.r, y1: y(LIMIT_CPU), y2: y(LIMIT_CPU), class: 'c-ref' }, svg);
  const slot = (W - pad.l - pad.r) / rows.length;
  const gap = 2;
  const bw = Math.max(2, slot - gap);
  const labelEvery = Math.ceil(rows.length / Math.max(1, Math.floor((W - pad.l - pad.r) / 44)));
  rows.forEach((r, i) => {
    const x0 = pad.l + i * slot + gap / 2;
    const top = y(r.avg);
    const h = Math.max(1, y(0) - top);
    const rad = Math.min(4, bw / 2, h);
    // rounded top, square at the baseline
    el('path', {
      d: `M${x0},${y(0)}V${top + rad}Q${x0},${top} ${x0 + rad},${top}H${x0 + bw - rad}Q${x0 + bw},${top} ${x0 + bw},${top + rad}V${y(0)}Z`,
      class: `c-bar ${r.warn ? 'has-warn' : ''} ${r.n < 10 ? 'thin' : ''}`,
    }, svg);
    if (i % labelEvery === 0) {
      el('text', { x: x0 + bw / 2, y: H - pad.b + 14, class: 'c-axis', 'text-anchor': 'middle' }, svg).textContent = fmt(r.from);
    }
    const hit = el('rect', { x: pad.l + i * slot, y: pad.t, width: slot, height: H - pad.t - pad.b, class: 'c-hit' }, svg);
    hit.addEventListener('mousemove', (e) => showTip(
      `<b>${fmt(r.from)}-${fmt(r.to)} bots online</b><br>CPU avg ${r.avg}%, 90% of readings under ${r.p90}%, max ${r.max}%<br>${fmt(r.mem)} MB<br>${fmt(r.n)} readings${r.n < 10 ? ' (few: rough)' : ''}${r.warn ? `<br><b class="warn">${r.warn} overload warnings</b>` : ''}`,
      e.clientX, e.clientY));
    hit.addEventListener('mouseleave', hideTip);
  });
  el('text', { x: W - pad.r, y: H - 2, class: 'c-axis', 'text-anchor': 'end' }, svg).textContent = 'bots online';
}

// ------------------------------------------------------------------ refresh and controls
function drawAll() {
  document.querySelectorAll('#perf-range button').forEach((b) => b.classList.toggle('on', Number(b.dataset.hours) === state.hours));
  if (!state.data || !$('#perf').offsetParent) return; // (another tab is open: drawn when it is shown)
  drawPrograms(state.data);
  drawTiles(state.data);
  drawTimeline(state.data);
  drawBuckets(state.data);
}

export async function refreshPerf() {
  try {
    const res = await fetch(`/api/perf?hours=${state.hours}`);
    if (!res.ok) throw new Error();
    state.data = await res.json();
  } catch {
    return;
  }
  drawAll();
}

export function setupPerf() {
  $('#perf-range').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-hours]');
    if (!b) return;
    state.hours = Number(b.dataset.hours);
    store('xifo:wm:perfHours:v1', String(state.hours));
    refreshPerf();
  });
  let resizeTimer = null;
  window.addEventListener('resize', () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(drawAll, 150);
  });
  drawAll();
}
