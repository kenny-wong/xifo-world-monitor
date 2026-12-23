// (2.96.0, user 2026-12-23: "show which map I have and where can I buy them or get them? group those map with region")
// The Maps page of the My stats tab: the magical maps (key items) by region, which ones you hold, and for the others
// where to buy or find them on this server. All of it comes from /api/me/maps (world_monitor_magic_maps.py reads it from
// the server's own scripts); this file only draws. Names follow the EN | JP switch.
import { areaJa, dual, lang } from './lang.js';
import { followLink, howLine, spotLink } from './guide.js';

const SHOW_KEY = 'xifo:wm:maps-show:v1';
const SHOWS = { all: 'All', missing: 'Missing', have: 'Have' };

const $ = (sel) => document.querySelector(sel);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = (n) => Number(n || 0).toLocaleString();
const area = (zone, en) => dual(en, areaJa(zone));
const townName = (s) => dual(s.town, s.town_ja ?? areaJa(s.zone));

let data = null;       // {char, gil, lands, shops, none, off}
let zone = 0;          // where you are (or were last)
let show = 'all';
try { show = Object.hasOwn(SHOWS, localStorage.getItem(SHOW_KEY)) ? localStorage.getItem(SHOW_KEY) : 'all'; } catch { /* storage blocked */ }
const opened = new Map(); // land -> open or not, once you clicked it (else: open)

// ------------------------------------------------------------------ the parts (DOM-free)
export const allMaps = (lands) => lands.flatMap((l) => l.regions.flatMap((r) => r.maps));

// what the missing maps the towns' map shops sell cost together: {n, gil}
export function shopping(maps) {
  const buy = maps.filter((m) => !m.have).flatMap((m) => m.how.filter((h) => h.group === 'town').slice(0, 1));
  return { n: buy.length, gil: buy.reduce((sum, h) => sum + h.price, 0) };
}

// the lands with only the maps to show ('all', 'missing' or 'have') whose name, region or areas hold every word of text;
// regions and lands left without any go
export function pickMaps(lands, which, text) {
  const words = String(text || '').toLowerCase().split(/\s+/).filter(Boolean);
  const fits = (land, r, m) => (which === 'all' || m.have === (which === 'have'))
    && words.every((w) => [land.name, r.name, r.ja, m.en, m.ja, m.covers_en, m.covers_ja].join(' ').toLowerCase().includes(w));
  return lands.map((land) => ({
    ...land, regions: land.regions.map((r) => ({ ...r, maps: r.maps.filter((m) => fits(land, r, m)) })).filter((r) => r.maps.length),
  })).filter((land) => land.regions.length);
}

// "A, B or C"
export const orList = (parts) => (parts.length < 2 ? parts.join('') : `${parts.slice(0, -1).join(', ')} or ${parts.at(-1)}`);

// One way to get a map, as HTML
export function wayText(h, shops) {
  const price = h.price ? `<span class="mm-price">${fmt(h.price)} ${esc(h.cur)}</span>` : '<span class="mm-price">free</span>';
  switch (h.kind) {
    case 'shop': {
      const at = h.shops.map((i) => shops[i]);
      if (h.group === 'standing') return `${price} from the <b>Imperial Standing</b> traders`;
      if (h.group === 'dynamis') return `${price} from the <b>goblin traders</b>`;
      if (at.length === 1) return `${price} in <b>${townName(at[0])}</b>: ${orList(at[0].npcs.map((n) => esc(n.npc) + spotLink(n, n.npc)))}`;
      if (at.length === shops.filter((s) => s.kind === 'town').length) return `${price} at <b>any map shop</b>`;
      return `${price} at the map shops of ${orList(at.map((s) => `<b>${townName(s)}</b>`))}`;
    }
    case 'npc': return h.price == null ? howLine(h).replace(/^From/, 'from') : `${price} to <b>${esc(h.npc)}</b>, ${area(h.zone, h.area)}${spotLink(h, h.npc)}`;
    case 'box': return `a treasure ${esc(h.box)} there <span class="muted">(the key drops from its monsters)</span>`;
    case 'note': return esc(h.text) + spotLink(h, h.npc);
    default: return howLine(h).replace(/^From/, 'from');
  }
}

// ------------------------------------------------------------------ drawing
function mapRow(m) {
  const covers = (lang() === 'ja' && m.covers_ja) || m.covers_en;
  const ways = m.have ? '' : `<ul class="mm-how">${m.how.map((h) => `<li>${wayText(h, data.shops)}</li>`).join('')}</ul>`;
  return `<li class="mm-row${m.have ? ' done' : ''}"><span class="me-tick${m.have ? ' done' : ''}" role="img" aria-label="${m.have ? 'You have it' : 'Missing'}">${m.have ? '&#10003;' : ''}</span>`
    + `<div class="mm-body"><span class="mm-name">${dual(m.en, m.ja)}</span>${covers ? `<div class="mm-covers">${esc(covers)}</div>` : ''}${ways}</div></li>`;
}

function landCard(land, whole) {
  const all = allMaps([whole]);
  const have = all.filter((m) => m.have).length;
  return `<details class="me-story" data-land="${esc(land.name)}"><summary title="Click to open or close"><h3>${esc(land.name)}</h3>`
    + `<div class="me-sum"><span class="me-prog"><i style="width:${(100 * have) / all.length}%"></i></span><span class="me-count">${have} / ${all.length}</span></div></summary>`
    + `${land.regions.map((r) => `<h4>${dual(r.name, r.ja)}</h4><ul class="me-ticks">${r.maps.map(mapRow).join('')}</ul>`).join('')}</details>`;
}

function drawList() {
  const text = $('#mm-q').value.trim();
  const lands = pickMaps(data.lands, show, text);
  $('#mm-list').innerHTML = lands.map((l) => landCard(l, data.lands.find((w) => w.name === l.name))).join('')
    || `<p class="muted">${text ? 'No map by that name here' : show === 'have' ? 'No maps yet' : data.lands.length ? 'You have every map' : ''}</p>`;
  document.querySelectorAll('#mm-list details').forEach((box) => { box.open = text ? true : opened.get(box.dataset.land) ?? true; });
  drawShow();
}

function drawShow() {
  document.querySelectorAll('#mm-show button').forEach((b) => {
    b.classList.toggle('on', b.dataset.show === show);
    b.setAttribute('aria-pressed', String(b.dataset.show === show));
  });
}

const seller = (s) => `<li class="${s.zone === zone ? 'here' : ''}"><span>${area(s.zone, s.area)}${spotLink(s, s.npc)}`
  + `${s.zone === zone ? ' <span class="me-state now">you are here</span>' : ''}</span><b>${esc(s.npc)}</b></li>`;

// One town's map shops: who sells there, and what you have not bought yet
function shopHtml(s, byId) {
  const stock = Object.entries(s.sells).map(([id, price]) => ({ m: byId.get(Number(id)), price })).filter((x) => x.m);
  const missing = stock.filter((x) => !x.m.have);
  const state = missing.length ? `${missing.length} of ${stock.length} missing` : `you have all ${stock.length}`;
  return `<h3>${townName(s)} <span class="me-pg-n">${state}</span></h3><ul class="mm-sellers">${s.npcs.map(seller).join('')}</ul>`
    + (missing.length ? `<ul class="mm-stock">${missing.map((x) => `<li><span>${esc((lang() === 'ja' && x.m.ja) || x.m.en)}</span><span class="mm-price">${fmt(x.price)}</span></li>`).join('')}</ul>` : '');
}

function drawShops() {
  const byId = new Map(allMaps(data.lands).map((m) => [m.id, m]));
  const of = (kind) => data.shops.filter((s) => s.kind === kind);
  const names = (rows) => rows.map((m) => esc((lang() === 'ja' && m.ja) || m.en)).join(', ');
  const group = (kind, title, hint) => (of(kind).length
    ? `<h3>${title}</h3><p class="hint">${hint}</p><ul class="mm-sellers">${of(kind).flatMap((s) => s.npcs).map(seller).join('')}</ul>` : '');
  $('#mm-shops').innerHTML = of('town').map((s) => shopHtml(s, byId)).join('')
    + group('standing', 'Imperial Standing traders', 'Mamook, Halvung and Arrapago Reef, once you are a mercenary of the Empire.')
    + group('dynamis', 'Goblin traders', 'The Dynamis maps, once you hold the vial of shrouded sand.')
    + (data.none.length ? `<h3>No way to get them</h3><p class="hint">Not counted: nothing in this server's scripts gives these.</p><p class="mm-none">${names(data.none)}</p>` : '')
    + (data.off.length ? `<h3>Left out</h3><p class="hint">The maps of expansions that are off on this server: ${esc(data.off.join(', '))}.</p>` : '');
}

function drawSum() {
  const maps = allMaps(data.lands);
  if (!maps.length) {
    $('#me-pg-maps').textContent = '';
    $('#mm-sum').textContent = 'No maps found in the game server\'s scripts: is its folder right?';
    return;
  }
  const have = maps.filter((m) => m.have).length;
  const buy = shopping(maps);
  $('#me-pg-maps').textContent = `${have} / ${maps.length}`;
  $('#mm-sum').innerHTML = `You have <b>${have}</b> of ${maps.length} maps.`
    + (buy.n ? ` The map shops sell <b>${buy.n}</b> you are missing, <b>${fmt(buy.gil)} gil</b> for all of them (you carry ${fmt(data.gil)}).` : '');
}

// Drawn again only when something changed, so that what you read does not jump every half a minute
let drawn = '';
export function drawMaps() {
  if (!data) return;
  const sig = JSON.stringify([data, zone, lang(), areaJa(230)]);
  if (sig === drawn) return;
  drawn = sig;
  drawSum();
  drawList();
  drawShops();
}

// ------------------------------------------------------------------ asking
let asked = 0;      // the newest request, so an older answer (another character's) never draws over a newer one
let waiting = null; // the character asked for now: the first look reads the server's scripts and can take a while
export async function refreshMaps(char, at) {
  zone = at || 0;
  if (waiting === char) return;
  waiting = char;
  const n = ++asked;
  try {
    const res = await fetch(`/api/me/maps?char=${char}`, { signal: AbortSignal.timeout(60000) });
    const body = await res.json();
    if (n !== asked) return;
    if (res.status === 404) throw new Error('restart the monitor, it is older than this page');
    if (!res.ok || body.error) throw new Error(body.error || `HTTP ${res.status}`);
    if (!body.lands) return;
    data = body;
    drawMaps();
  } catch (e) {
    if (n === asked && data?.char !== char) $('#mm-sum').textContent = `Could not read your maps: ${e.message || e}`;
  } finally {
    if (n === asked) waiting = null;
  }
}

export function setupMaps(currentChar) {
  $('#mm-show').innerHTML = Object.entries(SHOWS).map(([k, name]) => `<button type="button" data-show="${k}">${name}</button>`).join('');
  drawShow();
  $('#mm-show').addEventListener('click', (e) => {
    const b = e.target.closest('[data-show]');
    if (!b) return;
    show = b.dataset.show;
    try { localStorage.setItem(SHOW_KEY, show); } catch { /* storage blocked */ }
    if (data) drawList(); else drawShow();
  });
  $('#mm-q').addEventListener('input', () => { if (data) drawList(); });
  $('.view-me .mm-page').addEventListener('click', (e) => followLink(e, currentChar));
  // a land opened or closed by hand stays so when the list draws again (not what a find opens)
  $('#mm-list').addEventListener('toggle', (e) => {
    if (e.target.dataset?.land && !$('#mm-q').value.trim()) opened.set(e.target.dataset.land, e.target.open);
  }, true);
}
