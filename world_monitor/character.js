// The Character page of My stats: every job's level, gil and rank, fame, the key items and everything in the bags, from
// the program's record of your character. Names follow the EN | JP switch.
import { drawFame, setupFame } from './fame.js';
import { setupItemTip } from './item-tip.js';
import { dual } from './lang.js';
import { KEYS, NO_JOB } from './site.js';

export const JOBS = ['WAR', 'MNK', 'WHM', 'BLM', 'RDM', 'THF', 'PLD', 'DRK', 'BST', 'BRD', 'RNG', 'SAM', 'NIN', 'DRG',
  'SMN', 'BLU', 'COR', 'PUP', 'DNC', 'SCH', 'GEO', 'RUN'];
const BAG_KEY = `${KEYS}bag:v1`;

const $ = (sel) => document.querySelector(sel);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = (n) => Number(n || 0).toLocaleString();

let data = null;      // the character's record
let main = '';        // your jobs now: "WAR", "MNK"
let sub = '';
let bag = '';
try { bag = localStorage.getItem(BAG_KEY) || ''; } catch { /* storage blocked */ }

// ------------------------------------------------------------------ the parts (DOM-free)
// the rows whose English or Japanese name holds every word of `text`
export function findRows(rows, text) {
  const words = String(text || '').toLowerCase().split(/\s+/).filter(Boolean);
  return words.length ? rows.filter((r) => words.every((w) => `${r.en} ${r.ja || ''}`.toLowerCase().includes(w))) : rows;
}

// a bag in the list, with how full it is: "Mog Wardrobe 2 (0 / 80)"
export const bagLabel = (b) => `${b.bag} (${b.size ? `${fmt(b.used)} / ${fmt(b.size)}` : fmt(b.used)})`;

// the items in one bag ('' = every bag), each with its count there
export function inBag(items, name) {
  if (!name) return items;
  return items.flatMap((it) => {
    const there = it.bags.find((b) => b.bag === name);
    return there ? [{ ...it, count: there.n, bags: [there] }] : [];
  });
}

// ------------------------------------------------------------------ drawing
function tile(label, value, note) {
  return `<div class="tile"><span class="t-label">${esc(label)}</span><span class="t-value">${value}</span><span class="t-note">${esc(note)}</span></div>`;
}

function drawTiles() {
  const jobs = Object.entries(data.jobs || {});
  const top = jobs.reduce((best, j) => (j[1] > (best?.[1] || 0) ? j : best), null);
  $('#ch-tiles').innerHTML = [
    tile('Gil', fmt(data.gil), 'in your inventory'),
    tile('Rank', data.rank ? fmt(data.rank) : '-', data.rankpoints != null ? `${fmt(data.rankpoints)} rank points` : 'your nation’s mission rank'),
    tile('Jobs', fmt(jobs.length), top ? `highest ${top[0]}${top[1]}` : 'none yet'),
    tile('Key items', fmt(data.keyitems.length), 'you hold'),
    tile('Items', fmt(data.items.length), `${fmt(data.items.reduce((n, it) => n + it.count, 0))} in all your bags`),
  ].join('');
}

function drawJobs() {
  $('#ch-jobs').innerHTML = JOBS.map((job) => {
    const lvl = data.jobs?.[job] || 0;
    const mine = job === main ? ' main' : job === sub ? ' sub' : '';
    const title = mine === ' main' ? 'Your main job' : mine === ' sub' ? 'Your support job' : lvl ? '' : NO_JOB;
    return `<div class="ch-job${lvl ? '' : ' none'}${mine}" title="${title}"><b>${job}</b><span>${lvl || '-'}</span></div>`;
  }).join('');
}

function drawKeys() {
  const rows = findRows(data.keyitems, $('#ch-keys-q').value);
  $('#ch-keys-count').textContent = `${fmt(data.keyitems.length)}`;
  $('#ch-keys').innerHTML = rows.map((k) => `<li>${dual(k.en, k.ja)}</li>`).join('')
    || `<li class="muted">${data.keyitems.length ? 'No key item by that name' : 'No key items yet'}</li>`;
}

function drawItems() {
  const bags = data.bags || []; // every bag you have open, empty ones too, in the game's order
  const pick = $('#ch-bag');
  if (bag && !bags.some((b) => b.bag === bag)) bag = '';
  const options = `<option value="">Every bag</option>${bags.map((b) => `<option value="${esc(b.bag)}">${esc(bagLabel(b))}</option>`).join('')}`;
  if (pick.dataset.drawn !== options) {
    pick.innerHTML = options;
    pick.dataset.drawn = options;
  }
  pick.value = bag;
  const there = inBag(data.items, bag);
  const rows = findRows(there, $('#ch-items-q').value);
  $('#ch-items-count').textContent = `${fmt(rows.length)}`;
  $('#ch-items tbody').innerHTML = rows.map((it, k) => `<tr data-iid="${it.id}" tabindex="${k ? -1 : 0}"><td><img class="ch-icon" src="/api/item/icon?id=${it.id}" alt="" width="24" height="24" loading="lazy">${dual(it.en, it.ja)}</td>`
    + `<td class="num">${fmt(it.count)}</td><td class="muted">${it.bags.map((b) => `${esc(b.bag)}${it.bags.length > 1 ? ` ${fmt(b.n)}` : ''}`).join(', ')}</td></tr>`).join('')
    || `<tr><td colspan="3" class="muted">${there.length ? 'No item by that name here' : bag ? 'This bag is empty' : 'No items yet'}</td></tr>`;
}

// character: the program's record; job, support: your jobs now. Drawn again only when something changed.
let drawn = '';
export function drawCharacter(character, job = '', support = '') {
  if (!character) return;
  main = job;
  sub = support;
  data = character;
  const sig = JSON.stringify([character, job, support, document.documentElement.dataset.lang]);
  if (sig === drawn) return;
  drawn = sig;
  drawTiles();
  drawJobs();
  drawFame(data.fame);
  drawKeys();
  drawItems();
}

export function setupCharacter() {
  setupFame();
  $('#ch-keys-q').addEventListener('input', () => { if (data) drawKeys(); });
  $('#ch-items-q').addEventListener('input', () => { if (data) drawItems(); });
  $('#ch-bag').addEventListener('change', (e) => {
    bag = e.target.value;
    try { localStorage.setItem(BAG_KEY, bag); } catch { /* storage blocked */ }
    if (data) drawItems();
  });
  setupItemTip($('#ch-items'), (id) => data?.items.find((it) => it.id === id)); // point at an item: what it is
  // an item with no icon in the client leaves no broken picture
  $('#ch-items').addEventListener('error', (e) => { if (e.target.classList.contains('ch-icon')) e.target.style.visibility = 'hidden'; }, true);
}
