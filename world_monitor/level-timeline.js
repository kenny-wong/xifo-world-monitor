// My stats, Timeline: every job's level by date from the day the character was made, and under it the hours played each
// day by job. Solid lines: level-ups the travel log saw. Dashed: before that log, between what the backups say
// (/api/me timeline.early), or straight up from level 1 when there is none. The sums are plain functions
// (tests/test_world_monitor_levels.py); a job's colour is the one it has on the overview's graph.
import { GREY, jobSeries, showTip, ticks, tipBox } from './level-chart.js';
import { esc, hours, when } from './me-format.js';

const DAY = 86400;

// ------------------------------------------------------------------ the sums
// -> {start, now, logged, jobs: [{job, hue, early: [{t, lvl}], pts: [{t, lvl}], to}]}. early leads up to the first
// point of pts: from the last time the job was known to be level 1. logged: when the travel log begins (null: never).
export function jobDates(rows, line, now) {
  const early = line?.early || [];
  const start = line?.start || null;
  const jobs = jobSeries(rows).map((j) => ({ job: j.job, hue: j.hue, to: j.to, pts: j.pts.map(({ t, lvl }) => ({ t, lvl })) }));
  // jobs levelled before the travel log only
  const last = early[early.length - 1];
  for (const [job, lvl] of Object.entries(last?.[1] || {})) {
    if (lvl > 1 && !jobs.some((j) => j.job === job)) jobs.push({ job, hue: GREY, to: lvl, pts: [{ t: last[0], lvl }] });
  }
  for (const j of jobs) {
    const first = j.pts[0];
    const known = early.filter(([t, levels]) => t < first.t && levels[j.job] && levels[j.job] <= first.lvl).map(([t, levels]) => ({ t, lvl: levels[j.job] }));
    const one = Math.max(start || 0, ...known.filter((p) => p.lvl <= 1).map((p) => p.t));
    j.early = first.lvl > 1 && one ? [{ t: one, lvl: 1 }] : [];
    for (const p of known) if (p.lvl > 1 && p.lvl >= (j.early[j.early.length - 1]?.lvl || 0)) j.early.push(p);
  }
  const firsts = jobs.map((j) => j.pts[0].t);
  const day = line?.days?.length ? dayStart(line.days[0][0]) : null;
  return { start: Math.min(start || Infinity, day || Infinity, ...firsts), now, logged: day, jobs };
}

// a job's level at a time: {lvl, about}. about: before the travel log, so somewhere on the way there. null: not begun
export function levelAt(j, t) {
  const seen = [...j.early, ...j.pts].filter((p) => p.t <= t);
  if (!seen.length) return null;
  const p = seen[seen.length - 1];
  return { lvl: p.lvl, about: t < j.pts[0].t, t: p.t };
}

export const dayStart = (key) => { const [y, m, d] = key.split('-').map(Number); return new Date(y, m - 1, d).getTime() / 1000; };

// midnights for the date axis, `most` at most: every day, 2 days, week, ... then months
export function dateTicks(from, to, most) {
  const days = (to - from) / DAY;
  const step = [1, 2, 3, 7, 14].find((s) => days / s <= most);
  const out = [];
  const d = new Date(from * 1000);
  d.setHours(0, 0, 0, 0);
  if (step) {
    for (; d.getTime() / 1000 <= to; d.setDate(d.getDate() + step)) out.push(d.getTime() / 1000);
  } else {
    const months = [1, 2, 3, 6, 12].find((s) => days / 30 / s <= most) || 24;
    for (d.setDate(1); d.getTime() / 1000 <= to; d.setMonth(d.getMonth() + months)) out.push(d.getTime() / 1000);
  }
  return out.filter((t) => t >= from);
}

// steps: a level holds until the next one is reached
export const stepPath = (pts, end, x, y) => `M${x(pts[0].t).toFixed(1)} ${y(pts[0].lvl).toFixed(1)}`
  + pts.slice(1).map((p) => `H${x(p.t).toFixed(1)}V${y(p.lvl).toFixed(1)}`).join('') + `H${x(end).toFixed(1)}`;

// ------------------------------------------------------------------ the drawing
const M = { l: 30, r: 64, t: 12, gap: 44, bars: 84, b: 22 };
let model = null;
let days = [];
let at = null;
let shown = '';
let listOpen = false;

function svgHtml(w, h) {
  const { jobs, start, now, logged } = model;
  const top = Math.max(10, Math.ceil(Math.max(...jobs.map((j) => j.to)) / 10) * 10);
  const plotB = h - M.b - M.bars - M.gap;
  const x = (t) => M.l + ((w - M.l - M.r) * (t - start)) / Math.max(1, now - start);
  const y = (lvl) => plotB - ((plotB - M.t) * lvl) / top;
  at = { x, y, w, h, plotB };
  const grid = ticks(0, top, Math.max(3, Math.floor((plotB - M.t) / 32)), [5, 10, 20, 25, 50])
    .map((v) => `<line class="lvc-grid" x1="${M.l}" x2="${w - M.r}" y1="${y(v)}" y2="${y(v)}"/><text class="lvc-tick" x="${M.l - 6}" y="${y(v) + 4}" text-anchor="end">${v}</text>`).join('');
  const dates = dateTicks(start, now, Math.max(2, Math.floor((w - M.l - M.r) / 62)))
    .map((t) => `<text class="lvc-tick" x="${x(t)}" y="${plotB + 17}" text-anchor="middle">${when(t, false)}</text>`).join('');
  const lines = jobs.map((j) => {
    const p = j.pts[j.pts.length - 1];
    const way = [...j.early, j.pts[0]];
    return `<g class="lvc-job" data-job="${esc(j.job)}">`
      + (way.length > 1 ? `<path class="dash" stroke="${j.hue}" d="M${way.map((q) => `${x(q.t).toFixed(1)} ${y(q.lvl).toFixed(1)}`).join('L')}"/>` : '')
      + `<path stroke="${j.hue}" d="${stepPath(j.pts, p.t, x, y)}"/><path class="lead" stroke="${j.hue}" d="M${x(p.t)} ${y(p.lvl)}H${x(now)}"/>`
      + `<circle cx="${x(p.t)}" cy="${y(p.lvl)}" r="4.5" fill="${j.hue}"/></g>`;
  }).join('');
  const names = [];
  for (const j of [...jobs].sort((a, b) => b.to - a.to)) {
    const ny = y(j.to) + 4;
    if (names.every((n) => Math.abs(n.ny - ny) >= 13)) names.push({ ny, text: `${j.job} ${j.to}` });
  }
  // the hours of each day, one block per job
  const base = h - M.b;
  const most = Math.max(3600, ...days.map((d) => d.sum));
  const bh = (s) => (M.bars * s) / most;
  const mark = [0.5, 1, 2, 4, 5, 10, 20].filter((v) => v * 3600 <= most).pop() || 0.5;
  const bars = days.map((d) => {
    const x0 = Math.max(M.l, x(d.t));
    const wide = Math.max(2, Math.min(24, (x(d.t + DAY) - x(d.t)) - 2));
    const mid = (x0 + Math.min(w - M.r, x(d.t + DAY))) / 2 - wide / 2;
    let up = base;
    return d.parts.map(([job, s, hue]) => {
      up -= bh(s);
      return `<rect class="lvt-day lvc-job" data-job="${esc(job)}" x="${mid.toFixed(1)}" y="${up.toFixed(1)}" width="${wide.toFixed(1)}" height="${Math.max(1, bh(s) - 1).toFixed(1)}" rx="1.5" fill="${hue}"/>`;
    }).join('');
  }).join('');
  const blank = logged && logged - start > DAY / 2
    ? `<rect class="lvt-none" x="${M.l}" y="${base - M.bars}" width="${Math.max(0, x(logged) - M.l)}" height="${M.bars}" rx="4"/>`
      + (x(logged) - M.l > 120 ? `<text class="lvt-title" x="${(M.l + x(logged)) / 2}" y="${base - M.bars / 2 + 4}" text-anchor="middle">no play log yet</text>` : '') : '';
  return `<svg class="lvc" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" tabindex="0" role="img" aria-label="Level of each job by date: ${esc(jobs.map((j) => `${j.job} ${j.to}`).join(', '))}. Arrow keys move along it; the list below has every date.">`
    + `${grid}${dates}<text class="lvt-title" x="${M.l}" y="${base - M.bars - 7}">Hours played each day</text>${blank}`
    + `<line class="lvc-grid" x1="${M.l}" x2="${w - M.r}" y1="${base - bh(mark * 3600)}" y2="${base - bh(mark * 3600)}"/><text class="lvc-tick" x="${M.l - 6}" y="${base - bh(mark * 3600) + 4}" text-anchor="end">${mark} h</text>`
    + `<line class="lvc-grid" x1="${M.l}" x2="${w - M.r}" y1="${base}" y2="${base}"/>${bars}`
    + `<line class="lvc-cross" y1="${M.t}" y2="${base}" hidden/>${lines}${names.map((n) => `<text class="lvc-name" x="${w - M.r + 8}" y="${n.ny}">${esc(n.text)}</text>`).join('')}<g class="lvc-dots"></g></svg>`;
}

function listHtml() {
  const rows = model.jobs.flatMap((j) => [...j.early.map((p) => ({ ...p, j, about: true })), ...j.pts.map((p) => ({ ...p, j }))]).sort((a, b) => b.t - a.t);
  return `<details${listOpen ? ' open' : ''}><summary>Every date as a list</summary><table class="grid me-table"><thead><tr><th>When</th><th>Job</th><th class="num">Level</th><th></th></tr></thead><tbody>`
    + rows.map((p) => `<tr><td class="me-when">${when(p.t)}</td><td>${esc(p.j.job)}</td><td class="num">${p.lvl}</td><td class="muted">${p.about ? (p.lvl === 1 ? 'still level 1' : 'from a backup') : ''}</td></tr>`).join('')
    + '</tbody></table></details>';
}

function clear(box) {
  tipBox().hidden = true;
  box.querySelector('.lvc-cross')?.setAttribute('hidden', '');
  const dots = box.querySelector('.lvc-dots');
  if (dots) dots.innerHTML = '';
}

const pick = (box, job) => box.querySelectorAll('.lvc-job').forEach((g) => g.classList.toggle('dim', !!job && g.dataset.job !== job));

function cross(box, t) {
  const svg = box.querySelector('.lvc');
  const time = Math.max(model.start, Math.min(model.now, t));
  const line = svg.querySelector('.lvc-cross');
  line.setAttribute('x1', at.x(time));
  line.setAttribute('x2', at.x(time));
  line.removeAttribute('hidden');
  const rows = model.jobs.map((j) => ({ j, p: levelAt(j, time) })).filter((r) => r.p).sort((a, b) => b.p.lvl - a.p.lvl);
  svg.querySelector('.lvc-dots').innerHTML = rows.filter((r) => !r.p.about)
    .map(({ j, p }) => `<circle cx="${at.x(time)}" cy="${at.y(p.lvl)}" r="4.5" fill="${j.hue}"/>`).join('');
  const day = days.find((d) => time >= d.t && time < d.t + DAY);
  const r = svg.getBoundingClientRect();
  showTip(`<div class="muted">${when(time)}</div>`
    + rows.map(({ j, p }) => `<div><i style="background:${j.hue}"></i><b>${p.about ? `Lv ${p.lvl}+` : `Lv ${p.lvl}`}</b> ${esc(j.job)} <span class="muted">${p.about ? 'not logged yet' : `since ${when(p.t)}`}</span></div>`).join('')
    + (day ? `<div class="muted">Played that day: ${day.parts.map(([job, s]) => `${esc(job)} ${hours(s)}`).join(', ')}</div>` : ''),
  r.left + at.x(time), r.top + at.plotB * 0.45, true);
  return time;
}

function setup(box) {
  let here = null;
  box.addEventListener('pointermove', (e) => {
    const svg = e.target.closest('.lvc');
    pick(box, e.target.closest('.lvt-keys [data-job]')?.dataset.job);
    if (!svg) { clear(box); return; }
    const px = e.clientX - svg.getBoundingClientRect().left;
    here = cross(box, model.start + ((px - M.l) / (at.w - M.l - M.r)) * (model.now - model.start));
  });
  const leave = () => { here = null; clear(box); pick(box, null); };
  box.addEventListener('pointerleave', leave);
  box.addEventListener('focusout', leave);
  box.addEventListener('keydown', (e) => {
    if (!e.target.closest('.lvc') || !['ArrowLeft', 'ArrowRight', 'Escape'].includes(e.key)) return;
    e.preventDefault();
    if (e.key === 'Escape') { leave(); return; }
    const spots = [...new Set(model.jobs.flatMap((j) => [...j.early, ...j.pts].map((p) => p.t)))].sort((a, b) => a - b);
    const next = e.key === 'ArrowRight' ? spots.find((s) => here === null || s > here) : [...spots].reverse().find((s) => here === null || s < here);
    here = cross(box, next ?? here);
  });
  box.addEventListener('toggle', (e) => { listOpen = e.target.open; }, true);
  new ResizeObserver(() => draw(box)).observe(box);
}

function draw(box) {
  const pad = getComputedStyle(box);
  const w = Math.floor(box.clientWidth - parseFloat(pad.paddingLeft) - parseFloat(pad.paddingRight));
  if (w < 60 || !model) return;     // the page is not showing: the ResizeObserver draws it when it does
  const h = Math.max(360, Math.min(1000, Math.floor(box.clientHeight - 90)));
  // (now moves on all the time: a quarter of an hour is a pixel or so)
  const key = `${w} ${h} ${Math.floor(model.now / 900)} ${JSON.stringify([model.jobs, days])}`;
  if (key === shown) return;
  shown = key;
  clear(box);
  if (!model.jobs.length) {
    box.innerHTML = '<p class="muted">No levels in the travel log yet</p>';
    return;
  }
  const dashed = model.jobs.some((j) => j.early.length);
  box.innerHTML = `<div class="lvt-keys">${model.jobs.map((j) => `<span data-job="${esc(j.job)}"><i style="background:${j.hue}"></i>${esc(j.job)}</span>`).join('')}`
    + `${dashed ? '<span class="muted" title="Levels from backups, or a straight line from level 1 where there are none"><i class="dash"></i>before the travel log: the way between known levels is a guess</span>' : ''}</div>`
    + svgHtml(w, h) + listHtml();
}

// d: /api/me; without timeline from a program older than this page
export function drawTimeline(box, d) {
  if (!d.timeline) {
    box.innerHTML = '<p class="muted">Restart the monitor to see the timeline: it is older than this page</p>';
    return;
  }
  model = jobDates(d.job_levels, d.timeline, d.now);
  const hue = new Map(model.jobs.map((j) => [j.job, j.hue]));
  const order = model.jobs.map((j) => j.job);
  days = d.timeline.days.map(([key, jobs]) => ({
    t: dayStart(key), sum: Object.values(jobs).reduce((a, b) => a + b, 0),
    parts: Object.entries(jobs).sort((a, b) => order.indexOf(a[0]) - order.indexOf(b[0])).map(([job, s]) => [job, s, hue.get(job) || GREY]),
  })).filter((r) => r.sum);
  document.querySelector('#lvt-hint').textContent = d.timeline.start ? `since you made ${d.char.name}, ${when(d.timeline.start, false)}` : (model.jobs.length ? `since ${when(model.start, false)}, when the travel log began` : '');
  if (!box.dataset.ready) {
    box.dataset.ready = '1';
    setup(box);
  }
  draw(box);
}
