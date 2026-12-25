// My stats, "How fast you level": each job's level against the hours played on it (a steeper line = faster), and a row
// per job with how long each level took. The sums are plain functions (tests/test_world_monitor_levels.py); the drawing
// is below them. The numbers are job_levels of /api/me (world_monitor_stats.job_levels).
import { esc, hours, when } from './me-format.js';

// a line colour per job in the order the jobs were first seen, so a job keeps its colour; more jobs than colours: grey
// (each line has its name at its end and in its row)
const HUES = ['#338ced', '#e76624', '#00a888', '#d28e05', '#e24d8b', '#0aac23', '#9887ef', '#eb6263'];
export const GREY = '#8b93a7';

// ------------------------------------------------------------------ the sums
// job_levels -> [{job, hue, play, pts: [{lvl, t, s, took}], from, to, ups, avg}]. s: seconds played on the job until
// then. took: seconds for that level, null for the first one seen and after a jump of levels nobody saw (the line
// breaks there). avg: seconds a level, null without a level-up.
export function jobSeries(rows) {
  return (rows || []).map((r, i) => {
    let steps = r.steps;
    // a first level far under the next one was a level cap, not where the job stood
    while (steps.length > 1 && steps[1][0] - steps[0][0] > 1) steps = steps.slice(1);
    const pts = steps.map(([lvl, t, s], k) => ({ lvl, t, s, took: k && lvl - steps[k - 1][0] === 1 ? s - steps[k - 1][2] : null }));
    const took = pts.filter((p) => p.took !== null).map((p) => p.took);
    return {
      job: r.job, hue: HUES[i] || GREY, play: r.play, pts, from: pts[0]?.lvl, to: pts[pts.length - 1]?.lvl, ups: took.length,
      avg: took.length ? took.reduce((a, b) => a + b, 0) / took.length : null,
    };
  }).filter((j) => j.pts.length);
}

// round steps for an axis from lo to hi, at most `most` of them apart
export function ticks(lo, hi, most, steps) {
  const step = steps.find((s) => (hi - lo) / s <= most) || steps[steps.length - 1];
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step / 1e6; v += step) out.push(Math.round(v * 100) / 100);
  return out;
}

// the level a job had after s seconds of play on it, null once its line has ended
export function pointAt(series, s) {
  const { pts } = series;
  if (s > pts[pts.length - 1].s) return null;
  let at = pts[0];
  for (const p of pts) if (p.s <= s) at = p;
  return at;
}

// how high its line is after s seconds: between two level-ups, part of the way
export function heightAt(series, s) {
  const p = pointAt(series, s);
  const next = p && series.pts[series.pts.indexOf(p) + 1];
  return !next || next.took === null ? p?.lvl : p.lvl + (s - p.s) / (next.s - p.s || 1);
}

// where everything stands on a chart of this size
export function layout(list, w, h) {
  const m = { l: 26, r: 50, t: 10, b: 20 };
  const all = list.flatMap((j) => j.pts);
  const maxS = Math.max(1800, ...all.map((p) => p.s));
  const lo = Math.floor((Math.min(...all.map((p) => p.lvl)) - 1) / 5) * 5;
  const hi = Math.max(lo + 5, Math.ceil(Math.max(...all.map((p) => p.lvl)) / 5) * 5);
  const x = (s) => m.l + ((w - m.l - m.r) * s) / maxS;
  const y = (lvl) => h - m.b - ((h - m.t - m.b) * (lvl - lo)) / (hi - lo);
  return {
    m, w, h, maxS, x, y,
    xt: ticks(0, maxS / 3600, Math.max(3, Math.floor((w - m.l - m.r) / 55)), [0.1, 0.25, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000]),
    yt: ticks(lo, hi, Math.max(3, Math.floor((h - m.t - m.b) / 22)), [5, 10, 20, 25, 50]),
  };
}

// a job's line; it breaks where levels were not seen
export function linePath(series, at) {
  return series.pts.map((p, k) => `${k && p.took !== null ? 'L' : 'M'}${at.x(p.s).toFixed(1)} ${at.y(p.lvl).toFixed(1)}`).join('');
}

// the names at the line ends: one that would lie on another is left out (its row has it)
export function endLabels(list, at) {
  const out = [];
  for (const j of [...list].sort((a, b) => b.to - a.to)) {
    const p = j.pts[j.pts.length - 1];
    const spot = { job: j.job, lvl: p.lvl, x: at.x(p.s) + 8, y: at.y(p.lvl) + 4 };
    if (!out.some((o) => Math.abs(o.x - spot.x) < 48 && Math.abs(o.y - spot.y) < 13)) out.push(spot);
  }
  return out;
}

// ------------------------------------------------------------------ the drawing
function chartHtml(list, at) {
  const grid = at.yt.map((v) => `<line class="lvc-grid" x1="${at.m.l}" x2="${at.w - at.m.r}" y1="${at.y(v)}" y2="${at.y(v)}"/>`
    + `<text class="lvc-tick" x="${at.m.l - 6}" y="${at.y(v) + 4}" text-anchor="end">${v}</text>`).join('');
  const xs = at.xt.map((v) => `<text class="lvc-tick" x="${at.x(v * 3600)}" y="${at.h - 5}" text-anchor="middle">${v}${v ? ' h' : ''}</text>`).join('');
  const lines = list.map((j) => {
    const p = j.pts[j.pts.length - 1];
    return `<g class="lvc-job" data-job="${esc(j.job)}"><path d="${linePath(j, at)}" stroke="${j.hue}"/>`
      + `<circle cx="${at.x(p.s)}" cy="${at.y(p.lvl)}" r="4.5" fill="${j.hue}"/></g>`;
  }).join('');
  const names = endLabels(list, at).map((l) => `<text class="lvc-name" x="${l.x}" y="${l.y}">${esc(l.job)} ${l.lvl}</text>`).join('');
  return `<svg class="lvc" width="${at.w}" height="${at.h}" viewBox="0 0 ${at.w} ${at.h}" tabindex="0" role="img" `
    + `aria-label="Level by hours played: ${esc(list.map((j) => `${j.job} ${j.from} to ${j.to} in ${hours(j.pts[j.pts.length - 1].s)}`).join(', '))}. Arrow keys move along it.">`
    + `${grid}${xs}<line class="lvc-cross" y1="${at.m.t}" y2="${at.h - at.m.b}" hidden/>${lines}${names}<g class="lvc-dots"></g></svg>`;
}

function rowsHtml(list, open) {
  const ups = list.flatMap((j) => j.pts.filter((p) => p.took !== null));
  const lo = Math.min(...ups.map((p) => p.lvl));
  const cols = Math.max(...ups.map((p) => p.lvl)) - lo + 1;
  const most = Math.max(1, ...ups.map((p) => p.took));
  const head = ups.length ? '<div class="lvj-head"><span>Job</span><span>Levels</span><span>Time each level took</span><span>A level takes</span></div>' : '';
  // the jobs you levelled last come first
  return head + [...list].sort((a, b) => b.pts[b.pts.length - 1].t - a.pts[a.pts.length - 1].t).map((j) => {
    const bars = j.pts.filter((p) => p.took !== null).map((p) => `<span class="lvj-bar" data-lvl="${p.lvl}" style="grid-column:${p.lvl - lo + 1}">`
      + `<i style="height:${Math.max(6, (100 * p.took) / most)}%;background:${j.hue}"></i></span>`).join('');
    const table = [...j.pts].reverse().map((p) => `<tr><td class="num">${p.lvl}</td><td class="num">${p.took === null ? '<span class="muted">first seen</span>' : hours(p.took)}</td>`
      + `<td class="num">${hours(p.s)}</td><td class="me-when">${when(p.t)}</td></tr>`).join('');
    return `<details class="lvj" data-job="${esc(j.job)}"${open.has(j.job) ? ' open' : ''}><summary>`
      + `<span class="lvj-name"><i style="background:${j.hue}"></i><b>${esc(j.job)}</b></span>`
      + `<span class="lvj-lv">${j.from === j.to ? j.to : `${j.from} &rarr; ${j.to}`}</span>`
      + `<span class="lvj-bars" style="grid-template-columns:repeat(${ups.length ? cols : 1}, minmax(0, 24px))">${bars}</span>`
      + `<span class="lvj-avg">${j.avg === null ? '<span class="muted">no level-up yet</span>' : hours(j.avg)}</span></summary>`
      + `<table class="grid me-table"><thead><tr><th class="num">Level</th><th class="num">Took</th><th class="num">Played by then</th><th>Reached</th></tr></thead><tbody>${table}</tbody></table>`
      + `<p class="muted lvj-play">${hours(j.play)} played as ${esc(j.job)} in the travel log</p></details>`;
  }).join('');
}

const HEIGHT = 150;
let list = [];
let shown = '';         // what is drawn, so a refresh with nothing new leaves the page (and what you point at) alone
let at = null;
const open = new Set(); // the jobs whose list of levels is unfolded

export function tipBox() {
  let tip = document.querySelector('#lvc-tip');
  if (!tip) {
    tip = document.createElement('div');
    tip.id = 'lvc-tip';
    tip.hidden = true;
    document.body.append(tip);
  }
  return tip;
}

// beside the point x, y: above it, or below
export function showTip(html, x, y, below = false) {
  const tip = tipBox();
  tip.innerHTML = html;
  tip.hidden = false;
  const r = tip.getBoundingClientRect();
  tip.style.left = `${Math.max(4, x + 14 + r.width > window.innerWidth ? x - 14 - r.width : x + 14)}px`;
  tip.style.top = `${Math.max(4, Math.min(window.innerHeight - r.height - 4, below ? y : y - r.height - 10))}px`;
}

function clear(box) {
  tipBox().hidden = true;
  box.querySelector('.lvc-cross')?.setAttribute('hidden', '');
  const dots = box.querySelector('.lvc-dots');
  if (dots) dots.innerHTML = '';
}

// one job's line stands out, the others fade (none: all as usual)
function pick(box, job) {
  box.querySelectorAll('.lvc-job').forEach((g) => g.classList.toggle('dim', !!job && g.dataset.job !== job));
}

// the line down the chart at the level-up nearest to s, and every job's level at that hour
function cross(box, s) {
  const svg = box.querySelector('.lvc');
  const near = list.flatMap((j) => j.pts).reduce((a, p) => (Math.abs(p.s - s) < Math.abs(a.s - s) ? p : a));
  const line = svg.querySelector('.lvc-cross');
  line.setAttribute('x1', at.x(near.s));
  line.setAttribute('x2', at.x(near.s));
  line.removeAttribute('hidden');
  const rows = list.map((j) => ({ j, p: pointAt(j, near.s) })).filter((r) => r.p);
  svg.querySelector('.lvc-dots').innerHTML = rows.map(({ j }) => `<circle cx="${at.x(near.s)}" cy="${at.y(heightAt(j, near.s))}" r="4.5" fill="${j.hue}"/>`).join('');
  const r = svg.getBoundingClientRect();
  showTip(`<div class="muted">After ${hours(near.s)} on the job</div>`
    + rows.map(({ j, p }) => `<div><i style="background:${j.hue}"></i><b>Lv ${p.lvl}</b> ${esc(j.job)} <span class="muted">${when(p.t)}</span></div>`).join(''),
  r.left + at.x(near.s), r.top + Math.max(...rows.map(({ p }) => at.y(p.lvl))) + 14, true);
  return near.s;
}

function setup(box) {
  let here = null;      // seconds: where the arrow keys stand
  box.addEventListener('pointermove', (e) => {
    const svg = e.target.closest('.lvc');
    const bar = e.target.closest('.lvj-bar');
    const row = e.target.closest('.lvj');
    pick(box, row?.dataset.job);
    if (svg) {
      const x = e.clientX - svg.getBoundingClientRect().left;
      here = cross(box, ((x - at.m.l) / (at.w - at.m.l - at.m.r)) * at.maxS);
    } else if (bar) {
      const j = list.find((k) => k.job === row.dataset.job);
      const p = j.pts.find((q) => q.lvl === Number(bar.dataset.lvl));
      showTip(`<div><i style="background:${j.hue}"></i><b>${hours(p.took)}</b> ${esc(j.job)} ${p.lvl - 1} &rarr; ${p.lvl}</div><div class="muted">reached ${when(p.t)}</div>`, e.clientX, e.clientY);
    } else {
      clear(box);
    }
  });
  const leave = () => { here = null; clear(box); pick(box, null); };
  box.addEventListener('pointerleave', leave);
  box.addEventListener('focusout', leave);
  box.addEventListener('keydown', (e) => {
    if (!e.target.closest('.lvc') || !['ArrowLeft', 'ArrowRight', 'Escape'].includes(e.key)) return;
    e.preventDefault();
    if (e.key === 'Escape') { leave(); return; }
    const spots = [...new Set(list.flatMap((j) => j.pts.map((p) => p.s)))].sort((a, b) => a - b);
    const next = e.key === 'ArrowRight' ? spots.find((s) => here === null || s > here) : [...spots].reverse().find((s) => here === null || s < here);
    here = cross(box, next ?? here);
  });
  box.addEventListener('toggle', (e) => {
    const { job } = e.target.dataset;
    if (e.target.open) open.add(job); else open.delete(job);
  }, true);
  new ResizeObserver(() => draw(box)).observe(box);
}

function draw(box) {
  const pad = getComputedStyle(box);
  const w = Math.floor(box.clientWidth - parseFloat(pad.paddingLeft) - parseFloat(pad.paddingRight));
  if (w < 60) return;           // the page is not showing: the ResizeObserver draws it when it does
  const key = `${w} ${JSON.stringify(list)}`;
  if (key === shown) return;
  shown = key;
  clear(box);
  if (!list.length) {
    box.innerHTML = '<p class="muted">No levels in the travel log yet</p>';
    return;
  }
  at = layout(list, w, HEIGHT);
  box.innerHTML = (list.some((j) => j.ups) ? chartHtml(list, at) : '') + rowsHtml(list, open);
}

// rows: job_levels of /api/me; missing from a program older than this page
export function drawLevelChart(box, rows) {
  if (!rows) {
    box.innerHTML = '<p class="muted">Restart the monitor to see this graph: it is older than this page</p>';
    return;
  }
  list = jobSeries(rows);
  if (!box.dataset.ready) {
    box.dataset.ready = '1';
    setup(box);
  }
  draw(box);
}
