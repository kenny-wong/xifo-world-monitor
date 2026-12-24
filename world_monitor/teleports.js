// (2.100.0, user 2026-12-24: "missing Character and teleports in My stats") The Teleports page of My stats: this server's
// home points, survival guides, outposts, crags, Runic Portals, maws and waypoints by region, and which ones you have
// unlocked, from the "teleports" part of /api/me/character. Names follow the EN | JP switch.
import { areaJa, dual } from './lang.js';

const KIND_KEY = 'xifo:wm:tp-kind:v1';
const SHOW_KEY = 'xifo:wm:tp-show:v1';
export const KINDS = { all: 'All', home: 'Home Points', guide: 'Survival Guides', outpost: 'Outposts', crag: 'Crags', runic: 'Runic Portals', maw: 'Maws', waypoint: 'Waypoints' };
const SHOWS = { all: 'All', missing: 'Missing', have: 'Unlocked' };

const $ = (sel) => document.querySelector(sel);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const read = (key, of) => { try { const v = localStorage.getItem(key); return Object.hasOwn(of, v) ? v : 'all'; } catch { return 'all'; } };
const keep = (key, v) => { try { localStorage.setItem(key, v); } catch { /* storage blocked */ } };

let data = null;       // {lands}
let zone = 0;          // where you are (or were last)
let kind = read(KIND_KEY, KINDS);
let show = read(SHOW_KEY, SHOWS);
const opened = new Map(); // land -> open or not, once you clicked it (else: open)

// ------------------------------------------------------------------ the parts (DOM-free)
export const allPoints = (lands) => lands.flatMap((l) => l.regions.flatMap((r) => r.areas.flatMap((a) => a.points)));

// how many of the points are open: {have, of}
export function tally(points) {
  return { have: points.filter((p) => p.have).length, of: points.length };
}

// the kinds this server has: "all" and each with a point (no waypoints or maws while their expansion is off)
export function kindsOf(lands) {
  const there = new Set(allPoints(lands).map((p) => p.kind));
  return Object.keys(KINDS).filter((k) => k === 'all' || there.has(k));
}

// a point in words, for its hover text: its name, whether you have it, the level it asks for and why it is shut
export function pointTitle(p) {
  const name = p.kind === 'runic' ? `Runic Portal: ${p.name}` : p.name;
  return `${name}: ${p.have ? 'unlocked' : 'not unlocked yet'}${p.level ? `, from level ${p.level}` : ''}${p.note ? ` (${p.note})` : ''}`;
}

// the lands with only the points of the chosen kind ('all' or one), to show ('all', 'missing' or 'have'), whose area,
// region, land or point name holds every word of text; areas, regions and lands left without any go
export function pickTeleports(lands, which, showing, text, jaOf = () => '') {
  const words = String(text || '').toLowerCase().split(/\s+/).filter(Boolean);
  const fits = (land, r, a, p) => (which === 'all' || p.kind === which)
    && (showing === 'all' || p.have === (showing === 'have'))
    && words.every((w) => [land.name, r.name, r.ja, a.area, jaOf(a.zone), p.name, KINDS[p.kind]].join(' ').toLowerCase().includes(w));
  return lands.map((land) => ({
    ...land,
    regions: land.regions.map((r) => ({
      ...r, areas: r.areas.map((a) => ({ ...a, points: a.points.filter((p) => fits(land, r, a, p)) })).filter((a) => a.points.length),
    })).filter((r) => r.areas.length),
  })).filter((land) => land.regions.length);
}

// a point's name as short as it can be beside its area: "Home Point #2" -> "HP #2", "Survival Guide" -> "Guide"
export const shortName = (p) => ({ home: p.name.replace(/^Home Point/, 'HP'), guide: 'Guide', runic: `Portal: ${p.name}`, maw: 'Maw' }[p.kind] || p.name);

// ------------------------------------------------------------------ drawing
function chip(p) {
  const shut = p.have && p.note ? ' shut' : '';
  return `<li class="tp-chip tp-${p.kind}${p.have ? ' done' : ''}${shut}" title="${esc(pointTitle(p))}"><span class="tp-mark" aria-label="${p.have ? 'Unlocked' : 'Not unlocked yet'}">${p.have ? '&#10003;' : ''}</span>${esc(shortName(p))}</li>`;
}

function areaRow(a) {
  return `<div class="tp-area${a.zone === zone ? ' here' : ''}"><h5>${dual(a.area, areaJa(a.zone))}${a.zone === zone ? ' <span class="me-state now">you are here</span>' : ''}</h5>`
    + `<ul class="tp-chips">${a.points.map(chip).join('')}</ul></div>`;
}

// the points of the chosen kind, of a land or of everything
const chosen = (lands) => allPoints(lands).filter((p) => kind === 'all' || p.kind === kind);

function landCard(land, whole) {
  const t = tally(chosen([whole]));
  return `<details class="me-story" data-land="${esc(land.name)}"><summary title="Click to open or close"><h3>${esc(land.name)}</h3>`
    + `<div class="me-sum"><span class="me-prog"><i style="width:${(100 * t.have) / t.of}%"></i></span><span class="me-count">${t.have} / ${t.of}</span></div></summary>`
    + `${land.regions.map((r) => `<h4>${dual(r.name, r.ja)}</h4>${r.areas.map(areaRow).join('')}`).join('')}</details>`;
}

function drawList() {
  const text = $('#tp-q').value.trim();
  const lands = pickTeleports(data.lands, kind, show, text, areaJa);
  $('#tp-list').innerHTML = lands.map((l) => landCard(l, data.lands.find((w) => w.name === l.name))).join('')
    || `<p class="muted">${text ? 'Nothing by that name here' : show === 'have' ? 'None unlocked yet' : show === 'missing' ? 'Nothing missing' : ''}</p>`;
  document.querySelectorAll('#tp-list details').forEach((box) => { box.open = text ? true : opened.get(box.dataset.land) ?? true; });
  for (const [sel, value, attr] of [['#tp-kind', kind, 'kind'], ['#tp-show', show, 'show']]) {
    document.querySelectorAll(`${sel} button`).forEach((b) => {
      b.classList.toggle('on', b.dataset[attr] === value);
      b.setAttribute('aria-pressed', String(b.dataset[attr] === value));
    });
  }
}

function drawSum() {
  const points = allPoints(data.lands);
  const all = tally(points);
  $('#me-pg-teleports').textContent = all.of ? `${all.have} / ${all.of}` : '';
  $('#tp-sum').innerHTML = kindsOf(data.lands).filter((k) => k !== 'all').map((k) => {
    const t = tally(points.filter((p) => p.kind === k));
    return `${KINDS[k]} <b>${t.have}</b> / ${t.of}`;
  }).join(' &middot; ') || 'No teleports found in the game server\'s scripts: is its folder right?';
}

// character: the answer of /api/me/character; at: the area you are in. Drawn again only when something changed.
let drawn = '';
export function drawTeleports(character, at = 0) {
  if (!character?.teleports) return;
  const sig = JSON.stringify([character.teleports, at, document.documentElement.dataset.lang, areaJa(230)]);
  if (sig === drawn) return;
  drawn = sig;
  data = character.teleports;
  zone = at;
  const kinds = kindsOf(data.lands);
  if (!kinds.includes(kind)) kind = 'all';
  document.querySelectorAll('#tp-kind button').forEach((b) => { b.hidden = !kinds.includes(b.dataset.kind); });
  drawSum();
  drawList();
}

export function setupTeleports() {
  const buttons = (of, attr) => Object.entries(of).map(([k, name]) => `<button type="button" data-${attr}="${k}">${name}</button>`).join('');
  $('#tp-kind').innerHTML = buttons(KINDS, 'kind');
  $('#tp-show').innerHTML = buttons(SHOWS, 'show');
  $('#tp-kind').addEventListener('click', (e) => {
    const b = e.target.closest('[data-kind]');
    if (!b) return;
    kind = b.dataset.kind;
    keep(KIND_KEY, kind);
    if (data) drawList();
  });
  $('#tp-show').addEventListener('click', (e) => {
    const b = e.target.closest('[data-show]');
    if (!b) return;
    show = b.dataset.show;
    keep(SHOW_KEY, show);
    if (data) drawList();
  });
  $('#tp-q').addEventListener('input', () => { if (data) drawList(); });
  // a land opened or closed by hand stays so when the list draws again (not what a find opens)
  $('#tp-list').addEventListener('toggle', (e) => {
    if (e.target.dataset?.land && !$('#tp-q').value.trim()) opened.set(e.target.dataset.land, e.target.open);
  }, true);
}
