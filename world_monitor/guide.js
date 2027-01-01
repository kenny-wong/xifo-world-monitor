// The guide panel of the My stats tab: a quest's or mission's own log text in English and Japanese, a checklist of the
// items and key items it needs (yours or not, and how to get each), where to go, the reward, and the walkthroughs of
// BG Wiki and FF11用語辞典. /api/guide gives the first parts at once; each wiki comes from /api/guide/wiki when the panel
// opens (the program keeps the pages, and serves their pictures). The ways to get things come from the game data the program has.
import { areaJa, dual, lang } from './lang.js';
import { bigPictures } from './guide-pics.js';
import { closeMapPop, mapPopOpen, showMapPop, showPicture } from './map-pop.js';
import { KEYS } from './site.js';

const $ = (sel) => document.querySelector(sel);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = (n) => Number(n || 0).toLocaleString();
const area = (zone, en) => (en ? dual(en, areaJa(zone)) : '');

// the panel's width (a share of the window) and text size, kept per browser
const WIDTH_KEY = `${KEYS}guide-width:v1`;
const ZOOM_KEY = `${KEYS}guide-zoom:v1`;
const WIDTH_DEFAULT = 2 / 3;
const ZOOMS = [0.7, 0.8, 0.9, 1, 1.1, 1.2, 1.35, 1.5, 1.7];
const load = (key, fallback) => { try { const v = Number(localStorage.getItem(key)); return v || fallback; } catch { return fallback; } };
const keep = (key, value) => { try { localStorage.setItem(key, String(value)); } catch { /* storage blocked */ } };
let width = load(WIDTH_KEY, WIDTH_DEFAULT);
let zoom = load(ZOOM_KEY, 1);
// the log text and the walkthrough in the top bar's language only; "+ 日本語" /
// "+ English" in the panel adds the other one beside it (kept per browser, like the width)
const BOTH_KEY = `${KEYS}guide-both:v1`;
let both = load(BOTH_KEY, 0) === 1;

let open = null;     // {kind, log, id, char, wikis: Set of the languages asked for}
let shown = null;    // the local part on screen, drawn again when the languages change
let asked = 0;       // the newest request, so an older answer never draws over a newer one

// ------------------------------------------------------------------ the parts (DOM-free)
// The width share a drag to x (from the window's left) gives: between a fifth of the window (360 px at least) and
// all of it
export function widthAt(x, windowWidth) {
  const px = Math.min(windowWidth, Math.max(Math.min(360, windowWidth), windowWidth - x));
  return Math.round((px / windowWidth) * 1000) / 1000;
}

// The next text size up (step 1), down (-1) or back to 100% (0)
export function nextZoom(current, step) {
  if (!step) return 1;
  const i = ZOOMS.findIndex((z) => z >= current - 0.001);
  const at = i < 0 ? ZOOMS.length - 1 : i;
  return ZOOMS[Math.min(ZOOMS.length - 1, Math.max(0, at + step))];
}

// Google searches for a quest or mission: its English name with "FFXI", its Japanese one with "FF11"
export function googleLinks(name, ja, kind) {
  const q = (text) => `https://www.google.com/search?q=${encodeURIComponent(text)}`;
  const out = [];
  if (name) out.push({ label: name, url: q(`"${name}" FFXI ${kind === 'm' ? 'mission' : 'quest'}`) });
  if (ja) out.push({ label: ja, url: q(`${ja} FF11`) });
  return out;
}

// The languages the log text and walkthrough show, in order: the chosen one, then the other when both are on
export function guideLangs(chosen, withOther) {
  const first = chosen === 'ja' ? 'ja' : 'en';
  return withOther ? [first, first === 'ja' ? 'en' : 'ja'] : [first];
}

const LANG_NAME = { en: 'English', ja: '日本語' };

// A spot's map square ("(H-8)"; "(map)" off the lettered grid) as a link that pops up the area's map there; nothing
// where no map of the area has it
export function spotLink(p, name) {
  if (!p || p.map == null || !Array.isArray(p.c)) return '';
  return ` <a href="#" class="g-map" data-zone="${Number(p.zone)}" data-map="${Number(p.map)}" data-x="${Number(p.c[0])}"`
    + ` data-y="${Number(p.c[1])}" data-grid="${esc(p.grid)}" data-name="${esc(name)}"`
    + ` data-area="${esc(p.area)}" title="Show it on the map">(${esc(p.grid || 'map')})</a>`;
}

// One way to get a need, as a line of HTML
export function howLine(h, story = 'quest') {
  const where = h.area ? ` in ${area(h.zone, h.area)}` : '';
  switch (h.kind) {
    case 'here': return h.npc
      ? `Get it from <b>${esc(h.npc)}</b>${where}${spotLink(h, h.npc)}`
      : `Handed to you during this ${story}${where}`;
    case 'combine': return `Made from ${h.parts} key items, found as below; they join into the item by themselves`;
    case 'drop': return `Drops from <b>${esc(h.mob)}</b>${where} <span class="muted">${h.rate}%</span>`;
    case 'steal': return `Steal from <b>${esc(h.mob)}</b>${where}`;
    case 'despoil': return `Despoil from <b>${esc(h.mob)}</b>${where}`;
    case 'shop': return `Sold by <b>${esc(h.npc)}</b>${where}${spotLink(h, h.npc)} <span class="muted">${fmt(h.price)} gil</span>`;
    case 'craft': return `Craft: <b>${esc(h.craft)}</b> <span class="muted">level ${h.level}</span>`;
    case 'ah': return `Auction house: <b>${fmt(h.count)}</b> for sale now <span class="muted">from ${fmt(h.min)} gil</span>`;
    case 'quest':
    case 'mission': return `From the ${h.kind} <a href="#" class="g-link" data-g-kind="${h.kind === 'quest' ? 'q' : 'm'}" data-g-log="${h.log}" data-g-id="${h.id}">${dual(h.story, h.story_ja)}</a>`
      + `${h.npc ? `: ${esc(h.npc)}${where}${spotLink(h, h.npc)}` : where}`;
    case 'npc': return `From <b>${esc(h.npc)}</b>${where}${spotLink(h, h.npc)}`;
    case 'mob': return `From defeating <b>${esc(h.mob || h.npc)}</b>${where}`;
    default: return esc(h.kind);
  }
}

// The ways to get a need with at most so many of its drops, and how many were left out
export function fewerDrops(how, most) {
  let drops = 0;
  const ways = how.filter((h) => h.kind !== 'drop' || !most || ++drops <= most);
  return [ways, how.length - ways.length];
}

// most: how many places to list that drop it, the rest left to the full guide (0: all)
export function needRow(n, done, nested = false, story = 'quest', most = 0) {
  const ok = n.owned;
  const box = `<span class="g-box ${ok ? 'ok' : done ? 'gone' : 'no'}" aria-label="${ok ? 'You have it' : 'You do not have it'}">${ok ? '&#10003;' : done ? '' : '&#10007;'}</span>`;
  const icon = n.type === 'item' && n.id ? `<img class="g-icon" src="/api/item/icon?id=${n.id}" alt="" width="20" height="20" loading="lazy">`
    : `<span class="g-kind">${n.type === 'ki' ? 'KEY' : 'GIL'}</span>`;
  const count = n.type === 'gil' ? ` <span class="muted">${fmt(n.count)}</span>` : (n.count > 1 ? ` &times;${n.count}` : '');
  let have = '';
  if (n.type === 'item') have = n.have ? `You have ${fmt(n.have)}${n.bags.length ? ` (${n.bags.map((b) => `${esc(b.bag)} ${b.count}`).join(', ')})` : ''}` : 'Not in any of your bags';
  else if (n.type === 'gil') have = `You have ${fmt(n.have)} gil`;
  else have = ok ? 'You have it' : (n.taken && done ? 'Taken back when the quest was done' : 'Not yet');
  const desc = n.desc || n.desc_ja ? `<div class="g-desc" title="${esc(n.desc_ja)}">${esc(n.desc)}</div>` : '';
  const [ways, more] = fewerDrops(n.how, most);
  const how = n.how.length && !(done && ok)
    ? `<ul class="g-how">${ways.map((h) => `<li>${howLine(h, story)}</li>`).join('')}${more ? `<li class="muted">${more} more ${more === 1 ? 'place' : 'places'} to hunt it: see the full guide</li>` : ''}</ul>`
    : (n.how.length ? '' : (n.type === 'gil' ? '' : '<ul class="g-how"><li class="muted">No source found: see the walkthrough below</li></ul>'));
  const parts = (n.parts || []).length ? `<ol class="g-parts">${n.parts.map((p) => `<li>${needRow(p, done, true, story)}</li>`).join('')}</ol>` : '';
  return `<div class="g-need${ok ? ' ok' : ''}${nested ? ' nested' : ''}">${box}${icon}<div class="g-need-body">`
    + `<div class="g-need-name">${dual(n.name, n.ja)}${count}${n.place ? ' <span class="muted">to place in your Mog House</span>' : ''}<span class="g-have">${have}</span></div>${desc}${how}${parts}</div></div>`;
}

export function readyCount(needs) {
  let ready = 0;
  for (const n of needs) if (n.owned) ready += 1;
  return [ready, needs.length];
}

const LOG_HEAD = { en: "In the game's log", ja: 'ゲーム内のログ' };

function logHtml(text, langs) {
  if (!(text.en || text.ja)) return '';
  const cols = langs.map((l) => `<div lang="${l}"><h4>${LOG_HEAD[l]}</h4>`
    + (text[l] ? `<p class="g-pre">${esc(text[l])}</p>` : `<p class="muted">No ${LANG_NAME[l]} text in the game's log</p>`) + '</div>');
  return `<div class="${langs.length > 1 ? 'g-two' : 'g-one'}">${cols.join('')}</div>`;
}

// Show the languages now chosen: the log text, the wiki boxes (asking a wiki the first time it shows) and the button
function drawLangs() {
  const langs = guideLangs(lang(), both);
  const log = $('#g-log');
  if (log && shown) log.innerHTML = logHtml(shown.log_text, langs);
  const wikis = $('#g-wikis');
  wikis.className = langs.length > 1 ? 'g-two g-wikis' : 'g-one g-wikis';
  for (const l of ['en', 'ja']) {
    const box = $(`#g-wiki-${l}`);
    box.hidden = !langs.includes(l);
    box.style.order = String(langs.indexOf(l));
    if (!box.hidden && open && !open.wikis.has(l)) askWiki(l);
  }
  const btn = $('#me-guide [data-g-both]');
  if (btn) {
    const other = LANG_NAME[lang() === 'ja' ? 'en' : 'ja'];
    btn.setAttribute('aria-pressed', String(both));
    btn.textContent = both ? `Hide ${other}` : `+ ${other}`;
    btn.title = both ? `Show only ${LANG_NAME[lang()]}` : `Show the ${other} text beside it`;
  }
}

function drawLocal(g) {
  const st = g.state || {};
  const chip = st.done ? '<span class="me-state done">Done</span>' : st.current ? '<span class="me-state now">In progress</span>' : '<span class="me-state">Not done</span>';
  const kindName = g.kind === 'q' ? 'Quest' : 'Mission';
  shown = g;
  const logText = '<div id="g-log"></div>';
  const [ready, all] = readyCount(g.needs);
  const needs = g.needs.length
    ? `<section class="g-sec"><h3>What you need <span class="muted">${st.done ? 'done: not needed any more' : `${ready} of ${all} ready`}</span></h3>`
      + g.needs.map((n) => needRow(n, st.done, false, g.kind === 'q' ? 'quest' : 'mission')).join('') + '</section>'
    : (g.scripted ? '<section class="g-sec"><h3>What you need</h3><p class="muted">No items or key items are needed: talking to the people below is enough.</p></section>' : '');
  const instead = (g.instead || []).length
    ? `<section class="g-sec"><h3>Taken instead <span class="muted">${g.needs.length > 1 ? 'of the items above' : 'of the one above'}</span></h3>${g.instead.map((n) => needRow(n, st.done)).join('')}</section>` : '';
  const where = g.where.length
    ? `<section class="g-sec"><h3>Where to go</h3><ul class="g-where">${g.where.map((p) => `<li><b>${esc(p.name)}</b> ${area(p.zone, p.area)}${spotLink(p, p.name)}</li>`).join('')}</ul></section>`
    : '';
  const r = g.reward || {};
  const rewards = [
    ...(r.items || []).map((i) => `<li><img class="g-icon" src="/api/item/icon?id=${i.id}" alt="" width="20" height="20" loading="lazy">${dual(i.name, i.ja)}</li>`),
    ...(r.ki || []).map((k) => `<li><span class="g-kind">KEY</span>${dual(k.name, k.ja)}</li>`),
    r.gil ? `<li>${fmt(r.gil)} gil</li>` : '', r.exp ? `<li>${fmt(r.exp)} EXP</li>` : '', r.fame ? `<li>Fame +${r.fame}</li>` : '',
    r.title ? `<li>Title: ${esc(r.title)}</li>` : '',
  ].join('');
  const reward = rewards ? `<section class="g-sec"><h3>Reward</h3><ul class="g-reward">${rewards}</ul></section>` : '';
  const doneAt = st.done && st.at ? ` <span class="muted">${new Date(st.at * 1000).toLocaleString()}</span>` : '';
  const google = googleLinks(g.name, g.ja, g.kind)
    .map((l) => `<a class="g-google" href="${esc(l.url)}" target="_blank" rel="noopener noreferrer" title="Search Google for it">Google: ${esc(l.label)}</a>`).join('');
  $('#g-head').innerHTML = `<div class="g-title"><span class="muted">${kindName}</span>${chip}${doneAt}<h2>${dual(g.name, g.ja)}</h2>`
    + `<div class="g-google-row">${google}</div></div>${controls()}`;
  $('#g-local').innerHTML = logText + needs + instead + where + reward
    + (g.scripted ? '' : '<p class="muted g-note">No steps found for this one: the walkthroughs below say what to do.</p>');
  drawLangs();
}

function wikiPart(lang, w) {
  const site = lang === 'ja' ? 'FF11用語辞典' : 'BG Wiki';
  if (!w) return `<p class="muted">Reading ${site}...</p>`;
  if (w.error) return `<p class="muted">${esc(w.error)}</p>`;
  return `<div class="g-wiki-head"><a href="${esc(w.url)}" target="_blank" rel="noopener noreferrer">${esc(w.title)} on ${site}</a>`
    + `${w.stale ? ' <span class="muted">(kept copy: the wiki did not answer)</span>' : ''}`
    + `<button type="button" class="btn small g-refresh" data-lang="${lang}" title="Read the page again">Refresh</button></div>`
    + `<div class="g-wiki-body">${bigPictures(w.html)}</div>`;
}

// A table row that holds only maps, two or more, flows like a gallery: side by side only as far as they stay readable
function flowMaps(box) {
  for (const row of box.querySelectorAll('tr:has(.g-bigmap)')) {
    const cells = [...row.children].filter((c) => c.textContent.trim() || c.querySelector('img'));
    if (cells.length < 2 || !cells.every((c) => c.querySelector('.g-bigmap') && !c.querySelector('table, ul'))) continue;
    row.classList.add('g-maprow');
    row.closest('table').classList.add('g-maptable');
  }
}

async function askWiki(lang, refresh = false) {
  const me = open;
  me.wikis.add(lang);
  const box = $(`#g-wiki-${lang}`);
  box.innerHTML = wikiPart(lang, null);
  try {
    const q = new URLSearchParams({ kind: me.kind, log: me.log, id: me.id, lang });
    if (refresh) q.set('refresh', '1');
    const w = await (await fetch(`/api/guide/wiki?${q}`, { signal: AbortSignal.timeout(30000) })).json();
    if (open !== me) return;
    box.innerHTML = wikiPart(lang, w);
    flowMaps(box);
  } catch (e) {
    if (open === me) box.innerHTML = `<p class="muted">Could not read the wiki: ${esc(e.message || e)}</p>`;
  }
}

// ------------------------------------------------------------------ width and text size
function controls() {
  return '<div class="g-controls"><button type="button" class="btn small g-both" data-g-both aria-pressed="false"></button>'
    + '<div class="seg g-zoom" role="group" aria-label="Text size">'
    + '<button type="button" data-g-zoom="-1" title="Smaller text">A&minus;</button>'
    + `<button type="button" data-g-zoom="0" title="Text size back to 100%">${Math.round(zoom * 100)}%</button>`
    + '<button type="button" data-g-zoom="1" title="Bigger text">A+</button></div>'
    + '<button type="button" class="btn small" id="g-close" title="Close (Esc)">Close</button></div>';
}

function applySize() {
  const panel = $('#me-guide');
  panel.style.setProperty('--g-width', `${(width * 100).toFixed(1)}vw`);
  panel.style.setProperty('--g-zoom', String(zoom));
  const label = panel.querySelector('[data-g-zoom="0"]');
  if (label) label.textContent = `${Math.round(zoom * 100)}%`;
}

function setupSize() {
  const panel = $('#me-guide');
  const grip = $('#g-resize');
  applySize();
  grip.addEventListener('pointerdown', (e) => {
    e.preventDefault();
    grip.setPointerCapture(e.pointerId);
    panel.classList.add('g-dragging');
    const move = (ev) => { width = widthAt(ev.clientX, window.innerWidth); applySize(); };
    const up = () => {
      grip.removeEventListener('pointermove', move);
      grip.removeEventListener('pointerup', up);
      grip.removeEventListener('pointercancel', up);
      panel.classList.remove('g-dragging');
      keep(WIDTH_KEY, width);
    };
    grip.addEventListener('pointermove', move);
    grip.addEventListener('pointerup', up);
    grip.addEventListener('pointercancel', up);
  });
  grip.addEventListener('dblclick', () => { width = WIDTH_DEFAULT; applySize(); keep(WIDTH_KEY, width); });
  grip.addEventListener('keydown', (e) => {
    const step = e.key === 'ArrowLeft' ? 0.05 : e.key === 'ArrowRight' ? -0.05 : 0;
    if (!step) return;
    e.preventDefault();
    width = Math.min(1, Math.max(0.2, Math.round((width + step) * 100) / 100));
    applySize();
    keep(WIDTH_KEY, width);
  });
}

// ------------------------------------------------------------------ open and close
export async function openGuide(kind, log, id, char) {
  open = { kind, log: Number(log), id: Number(id), char, wikis: new Set() };
  shown = null;
  const n = ++asked;
  const panel = $('#me-guide');
  panel.hidden = false;
  document.body.classList.add('g-open');
  $('#g-head').innerHTML = `<div class="g-title"><h2 class="muted">Reading...</h2></div>${controls()}`;
  $('#g-local').innerHTML = '';
  panel.scrollTop = 0;
  drawLangs();
  try {
    const q = new URLSearchParams({ kind, log, id });
    if (char) q.set('char', char);
    const res = await fetch(`/api/guide?${q}`, { signal: AbortSignal.timeout(30000) });
    const g = await res.json();
    if (n !== asked) return;
    if (!res.ok || g.error) throw new Error(g.error || `HTTP ${res.status}`);
    drawLocal(g);
  } catch (e) {
    if (n === asked) $('#g-local').innerHTML = `<p class="notice">Could not read this one: ${esc(e.message || e)}</p>`;
  }
}

export function closeGuide() {
  closeMapPop();
  open = null;
  shown = null;
  asked += 1;
  $('#me-guide').hidden = true;
  document.body.classList.remove('g-open');
}

// A click on a map square (pops up the map) or on a quest's or mission's name (opens its guide): true when it was one
export function followLink(e, currentChar) {
  const spot = e.target.closest('.g-map');
  const link = e.target.closest('.g-link');
  if (!spot && !link) return false;
  e.preventDefault();
  if (spot) {
    const d = spot.dataset;
    showMapPop({ zone: Number(d.zone), map: Number(d.map), x: Number(d.x), y: Number(d.y), grid: d.grid, name: d.name, area: d.area });
  } else openGuide(link.dataset.gKind, link.dataset.gLog, link.dataset.gId, currentChar());
  return true;
}

export function setupGuide(currentChar) {
  const panel = $('#me-guide');
  setupSize();
  panel.addEventListener('click', (e) => {
    if (e.target.closest('#g-close')) return closeGuide();
    if (e.target.closest('[data-g-both]')) {
      both = !both;
      keep(BOTH_KEY, both ? 1 : 0);
      drawLangs();
      return undefined;
    }
    const z = e.target.closest('[data-g-zoom]');
    if (z) {
      zoom = nextZoom(zoom, Number(z.dataset.gZoom));
      applySize();
      keep(ZOOM_KEY, zoom);
      return undefined;
    }
    if (followLink(e, currentChar)) return undefined;
    // a walkthrough's picture opens in the popup; with Ctrl, Shift or the middle button its link still opens the wiki
    const pic = e.target.closest('.g-pic');
    if (pic && !e.ctrlKey && !e.metaKey && !e.shiftKey) {
      e.preventDefault();
      showPicture({ src: pic.dataset.full, small: pic.dataset.small, name: pic.dataset.name });
      return undefined;
    }
    const again = e.target.closest('.g-refresh');
    if (again) askWiki(again.dataset.lang, true);
    return undefined;
  });
  // a full-size map that cannot be read: the wiki's thumbnail instead (an image's error does not bubble)
  panel.addEventListener('error', (e) => {
    const small = e.target.dataset?.small;
    if (!small || e.target.getAttribute('src') === small) return;
    e.target.src = small;
  }, true);
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && open && !mapPopOpen()) closeGuide(); // Esc closes the map popup first
  });
  // the top bar's EN | JP: the open guide follows it
  window.addEventListener('wm-lang', () => { if (open) drawLangs(); });
}
