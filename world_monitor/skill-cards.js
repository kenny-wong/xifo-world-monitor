// My stats, Timeline: the switch between the jobs' levels and the skills, and the skills' page: crafts, fishing, weapon,
// defence and magic skills, gil, fame and so on, a small graph each, all over the same dates (/api/me skills,
// world_monitor_skills.py). Dashed: from backups, before the monitor kept every change itself. The sums are plain
// functions (tests/test_world_monitor_skills.py).
import { showTip, tipBox } from './level-chart.js';
import { dual } from './lang.js';
import { esc, when } from './me-format.js';
import { KEYS } from './site.js';

const WEEK = 7 * 86400;
const GROUPS = [
  { id: 'craft', name: 'Crafts and fishing', hue: '#00a888', none: '' },
  { id: 'combat', name: 'Weapon and defence skills', hue: '#338ced', none: 'None yet' },
  { id: 'magic', name: 'Magic skills', hue: '#9887ef', none: 'None yet: they start with your first spell in a fight' },
  { id: 'other', name: 'Gil, fame and battles', hue: '#d28e05', none: 'None yet' },
];

// ------------------------------------------------------------------ the sums
// what it was at a time: the last value before it (null: not known yet)
export function valueAt(pts, t) {
  let v = null;
  for (const p of pts) if (p[0] <= t) [, v] = p;
  return v;
}

// how much it changed in the last week, null when it was not known a week ago
export function weekGain(pts, now) {
  const was = valueAt(pts, now - WEEK);
  return was === null ? null : Math.round((pts[pts.length - 1][1] - was) * 10) / 10;
}

// whole numbers as they are, a skill's tenths kept
export const num = (v) => Number(v).toLocaleString(undefined, { maximumFractionDigits: 1 });

// the lines on a 100 x 100 plot. early: straight from backup to backup until the monitor's first look (live); late:
// steps, as each change was seen, on to now
export function plot(card, live, from, now) {
  const { pts } = card;
  const top = Math.max(1, card.cap || 0, ...pts.map((p) => p[1])) * 1.04;
  const x = (t) => Math.round((10000 * (t - from)) / Math.max(1, now - from)) / 100;
  const y = (v) => Math.round((100 - (100 * v) / top) * 100) / 100;
  const before = pts.filter((p) => live === null || p[0] < live);
  const after = pts.slice(before.length);
  const early = before.length > 1 ? `M${before.map((p) => `${x(p[0])} ${y(p[1])}`).join('L')}` : '';
  const first = before[before.length - 1] || after[0];
  const rest = before.length ? after : after.slice(1);
  const late = first ? `M${x(first[0])} ${y(first[1])}${rest.map((p) => `H${x(p[0])}V${y(p[1])}`).join('')}H100` : '';
  const area = first ? `${early || `M${x(first[0])} ${y(first[1])}`}${late.replace(/^M[^HV]*/, '')}V100H${x(pts[0][0])}Z` : '';
  return { early, late, area, cap: card.cap ? y(card.cap) : null, x, y };
}

// ------------------------------------------------------------------ the drawing
let shown = '';
let cards = new Map();
let model = null;

function cardHtml(c, hue) {
  const { live, from, now } = model;
  const gain = c.pts.length ? weekGain(c.pts, now) : null;
  const full = c.cap && c.v >= c.cap;
  const cap = c.cap ? (full ? '<b>at its cap</b>' : `cap ${num(c.cap)}`) + (c.for ? ` (${esc(c.for)})` : '') : '';
  const sub = c.pts.length ? `<span>${cap}</span><span>${gain ? `<b>${gain > 0 ? '+' : ''}${num(gain)}</b> in 7 days` : ''}</span>` : '<span>not started</span>';
  if (!c.pts.length) {
    return `<div class="skc-card none"><div class="skc-top"><span class="skc-name">${dual(c.en, c.ja)}</span><span class="skc-v">0</span></div><div class="skc-sub">${sub}</div></div>`;
  }
  const p = plot(c, live, from, now);
  return `<div class="skc-card" data-key="${c.key}"><div class="skc-top"><span class="skc-name">${dual(c.en, c.ja)}</span><span class="skc-v">${num(c.v)}</span></div>`
    + `<div class="skc-sub">${sub}</div><div class="skc-plot" tabindex="0" role="img" aria-label="${esc(c.en)} ${num(c.v)}, from ${num(c.pts[0][1])} on ${when(c.pts[0][0], false)}. Arrow keys move along it.">`
    + `<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><path class="skc-area" style="fill:${hue}" d="${p.area}"/>`
    + `${p.cap === null || full ? '' : `<line class="skc-cap" x1="0" x2="100" y1="${p.cap}" y2="${p.cap}"/>`}`
    + `${p.early ? `<path class="skc-line dash" stroke="${hue}" d="${p.early}"/>` : ''}<path class="skc-line" stroke="${hue}" d="${p.late}"/></svg></div>`
    + `<div class="skc-axis"><span>${when(from, false)}</span><span>now</span></div></div>`;
}

function clear(box) {
  tipBox().hidden = true;
  box.querySelectorAll('.skc-at').forEach((d) => d.remove());
}

// the value at a time on one card's graph, with a dot there
function point(box, el, t) {
  clear(box);
  const card = cards.get(el.closest('.skc-card').dataset.key);
  const time = Math.max(card.pts[0][0], Math.min(model.now, t));
  const last = card.pts.filter((p) => p[0] <= time).pop();
  const early = model.live === null || last[0] < model.live;
  const next = card.pts[card.pts.indexOf(last) + 1];
  const p = plot(card, model.live, model.from, model.now);
  // on a straight line between two backups the dot stands on the nearer one: what lies between is not known
  const at = early && next && next[0] < model.live ? (time - last[0] < next[0] - time ? last : next) : [time, last[1]];
  const dot = document.createElement('i');
  dot.className = 'skc-at';
  dot.style.cssText = `left:${p.x(at[0])}%;top:${p.y(at[1])}%;background:${card.hue}`;
  el.append(dot);
  const r = el.getBoundingClientRect();
  showTip(`<div><b>${num(at[1])}</b> ${dual(card.en, card.ja)}</div><div class="muted">${when(at[0])}${at === last || at === next ? ', from a backup' : ''}</div>`,
    r.left + (r.width * p.x(at[0])) / 100, r.top + (r.height * p.y(at[1])) / 100);
  return at[0];
}

function setup(box) {
  let here = null;
  const leave = () => { here = null; clear(box); };
  box.addEventListener('pointermove', (e) => {
    const el = e.target.closest('.skc-plot');
    if (!el) { clear(box); return; }
    const r = el.getBoundingClientRect();
    point(box, el, model.from + ((e.clientX - r.left) / r.width) * (model.now - model.from));
  });
  box.addEventListener('pointerleave', leave);
  box.addEventListener('focusout', leave);
  box.addEventListener('keydown', (e) => {
    const el = e.target.closest('.skc-plot');
    if (!el || !['ArrowLeft', 'ArrowRight', 'Escape'].includes(e.key)) return;
    e.preventDefault();
    if (e.key === 'Escape') { leave(); return; }
    const spots = cards.get(el.closest('.skc-card').dataset.key).pts.map((p) => p[0]);
    const next = e.key === 'ArrowRight' ? spots.find((s) => here === null || s > here) : [...spots].reverse().find((s) => here === null || s < here);
    here = next ?? here;
    point(box, el, here);
  });
}

// skills: /api/me skills; start: when the character was made (null: not known); none: what to say without any
export function drawSkills(box, skills, start, now, none) {
  if (!skills) {
    shown = '';
    box.innerHTML = `<p class="muted">${esc(none)}</p>`;
    return;
  }
  const firsts = skills.cards.flatMap((c) => (c.pts.length ? [c.pts[0][0]] : []));
  model = { live: skills.live, now, from: start || Math.min(now - 3600, ...firsts) };
  cards = new Map();
  const html = GROUPS.map((g) => {
    const list = skills.cards.filter((c) => c.group === g.id);
    for (const c of list) cards.set(c.key, { ...c, hue: g.hue });
    return `<h3>${g.name}</h3>${list.length ? `<div class="skc-grid">${list.map((c) => cardHtml(c, g.hue)).join('')}</div>` : `<p class="muted">${g.none}</p>`}`;
  }).join('') + (skills.live ? `<p class="muted">${firsts.some((t) => t < skills.live) ? `Dashed: from backups, until ${when(skills.live)}. Since then every change is kept.`
    : `Every change is kept since ${when(skills.live)}.`}</p>` : '');
  // (time alone moves the lines by less than a pixel in a quarter of an hour)
  const key = `${Math.floor(now / 900)} ${JSON.stringify([skills, start])} ${dual('a', 'b')}`;
  if (key === shown) return;
  shown = key;
  if (!box.dataset.ready) {
    box.dataset.ready = '1';
    setup(box);
  }
  clear(box);
  box.innerHTML = html;
}

// ------------------------------------------------------------------ the page's switch
const VIEW_KEY = `${KEYS}timeline-view:v1`;
const VIEWS = [
  { id: 'jobs', name: 'Jobs', title: "Every job's level from the beginning", box: '#me-timeline' },
  { id: 'skills', name: 'Skills, crafts and more', title: 'Your skills over time', box: '#me-skills' },
];

export function setupTimelineViews(seg) {
  let view = VIEWS[0];
  try { view = VIEWS.find((v) => v.id === localStorage.getItem(VIEW_KEY)) || view; } catch { /* storage blocked */ }
  const show = () => {
    document.querySelector('#lvt-title').textContent = view.title;
    document.querySelector('#lvt-hint').hidden = view !== VIEWS[0]; // (since when the jobs' levels are known)
    for (const v of VIEWS) document.querySelector(v.box).hidden = v !== view;
    seg.innerHTML = VIEWS.map((v) => `<button type="button" data-view-id="${v.id}" aria-pressed="${v === view}"${v === view ? ' class="on"' : ''}>${v.name}</button>`).join('');
  };
  seg.addEventListener('click', (e) => {
    const b = e.target.closest('[data-view-id]');
    if (!b) return;
    view = VIEWS.find((v) => v.id === b.dataset.viewId);
    try { localStorage.setItem(VIEW_KEY, view.id); } catch { /* storage blocked */ }
    show();
    seg.querySelector('.on').focus();
  });
  show();
}
