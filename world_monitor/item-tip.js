// The item box of the Character page: point at an item in your bags and see it as the game shows it (name, slot, races,
// the game's own text, level and jobs), what it is used for, the crafts it goes into and where you have it. A click keeps
// the box open, so its links can be used: a name opens its wiki page, an NM its card on the NMs tab. From /api/item/box
// (world_monitor_item_book.py), asked once per item. Names follow the EN | JP switch.
import { lang, order } from './lang.js';

const USE_MAX = 8;       // lines of uses while you only point at it
const PAD = 16;
const EAR = ['Ear', '耳'];
const RING = ['Ring', '指'];
const SHELL = ['Linkshell', 'リンクシェル'];
const SLOTS = [[1, 'Main', 'メイン'], [2, 'Sub', 'サブ'], [4, 'Ranged', 'レンジ'], [8, 'Ammo', '矢弾'], [16, 'Head', '頭'],
  [32, 'Body', '胴'], [64, 'Hands', '両手'], [128, 'Legs', '両脚'], [256, 'Feet', '両足'], [512, 'Neck', '首'],
  [1024, 'Waist', '腰'], [6144, ...EAR], [24576, ...RING], [32768, 'Back', '背']];
// the equipment slots by number, as you wear them
const WORN = [...SLOTS.slice(0, 11).map((s) => s.slice(1)), EAR, EAR, RING, RING, ['Back', '背'], SHELL, SHELL];
const ALL_RACES = 0x1fe; // bit n = race n
const RACES = [[0x02, 'Hume ♂', 'ヒューム♂'], [0x04, 'Hume ♀', 'ヒューム♀'], [0x08, 'Elvaan ♂', 'エルヴァーン♂'], [0x10, 'Elvaan ♀', 'エルヴァーン♀'],
  [0x20, 'Tarutaru ♂', 'タルタル♂'], [0x40, 'Tarutaru ♀', 'タルタル♀'], [0x80, 'Mithra', 'ミスラ'], [0x100, 'Galka', 'ガルカ']];

const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = (n) => Number(n || 0).toLocaleString();
const pick = (pair, which) => pair[which === 'ja' ? 1 : 0];

// ------------------------------------------------------------------ the parts (DOM-free)
export const slotsText = (mask, which = 'en') => SLOTS.filter(([bits]) => mask & bits).map((s) => pick(s.slice(1), which)).join('/');

// "All Races", "Hume Mithra", "Elvaan ♂"; both sexes of a race are just the race
export function racesText(mask, which = 'en') {
  if (!mask) return '';
  if ((mask & ALL_RACES) === ALL_RACES) return which === 'ja' ? '全種族' : 'All Races';
  const out = [];
  for (let k = 0; k < RACES.length; k++) {
    const [bit, ...names] = RACES[k];
    const name = pick(names, which);
    if (!(mask & bit)) continue;
    if (k < 6 && k % 2 === 0 && mask & RACES[k + 1][0]) { out.push(name.slice(0, -1).trim()); k++; } else out.push(name);
  }
  return out.join(' ');
}

const WIKI_EN = (name) => `https://www.bg-wiki.com/index.php?search=${encodeURIComponent(name)}&title=Special%3ASearch&go=Go`;
const WIKI_JA = (name) => `https://wiki.ffo.jp/search.cgi?CCC=%E6%84%9B&Command=Search&qf=${encodeURIComponent(name)}&order=match&ffotype=title&type=title`;
// a name as a link to its wiki page: a Japanese one to FF11用語辞典, any other to BG Wiki
export function wikiLink(name) {
  if (!name || name === '???' || name === 'a door') return esc(name);
  const url = /[^\x00-\x7f]/.test(name) && lang() === 'ja' ? WIKI_JA(name) : WIKI_EN(name);
  return `<a class="itip-wiki" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(name)}</a>`;
}

// the crafts an item goes into (world_monitor_item_book.py craft_uses), one line each
export function craftLines(crafts, which = 'en') {
  const tag = (label) => `<span class="iuse-k">${label}</span>`;
  return (crafts || []).map((u) => {
    if (u.k === 'crystal') return `${tag('Craft')} the crystal of ${fmt(u.n)} recipe${u.n === 1 ? '' : 's'}`;
    if (u.k === 'guild') return `${tag('Guild')} the ${esc(u.name)} guild takes it for points (${esc(u.rank)} and up, ${fmt(u.points)} each)`;
    const levels = u.lv[0] === u.lv[1] ? `Lv ${u.lv[0]}` : `Lv ${u.lv[0]}-${u.lv[1]}`;
    const made = u.eg.map((x) => esc(order(x.en, x.ja, which)[0])).join(', ') + (u.more ? ` +${u.more} more` : '');
    return u.k === 'synth' ? `${tag('Craft')} ${esc(u.name)} ${levels}, ${fmt(u.n)} recipe${u.n === 1 ? '' : 's'}: ${made}`
      : `${tag('Desynth')} ${esc(u.name)} ${levels}, gives ${made}`;
  });
}

// where you have it: "Mog Safe × 3, Inventory · equipped (Head)"
export function whereText(row, which = 'en') {
  const bags = (row?.bags || []).map((b) => `${b.bag}${b.n > 1 ? ` × ${fmt(b.n)}` : ''}`).join(', ');
  const worn = (row?.worn || []).map((slot) => pick(WORN[slot] || ['?', '?'], which));
  return bags + (worn.length ? `${bags ? ' · ' : ''}equipped (${[...new Set(worn)].join(', ')})` : '');
}

// box: the answer of /api/item/box; row: the item as the bag list has it; names: the World map's typeText and jobsText and the
// NMs tab's usesLines;
// kept: the box a click keeps open, with every use and its links
export function boxHtml(box, row, names, kept = false, which = lang()) {
  const [first, second] = order(box.en, box.ja, which);
  const tags = `${box.rare ? '<span class="ib ib-rare">Rare</span>' : ''}${box.ex ? '<span class="ib ib-ex">Ex</span>' : ''}`;
  const slot = box.s ? [`[${slotsText(box.s, which)}]`, racesText(box.races, which)].filter(Boolean).join(' ') : '';
  const text = which === 'ja' ? box.desc_ja || box.desc : box.desc || box.desc_ja;
  const jobs = box.s ? [box.lv ? `Lv ${box.lv}` : '', names.jobsText(box.j, which)].filter(Boolean).join(' ') : '';
  const uses = [...names.usesLines(box.uses, wikiLink), ...craftLines(box.crafts, which)];
  const shown = kept ? uses : uses.slice(0, USE_MAX);
  const left = uses.length - shown.length;
  const more = [box.t ? names.typeText(box, which) : '', box.stack > 1 ? `stacks to ${box.stack}` : ''].filter(Boolean).join(' · ');
  const where = whereText(row, which);
  return `${kept ? '<button type="button" class="itip-x" data-close title="Close (Esc)" aria-label="Close">×</button>' : ''}`
    + `<div class="itip">${box.icon ? `<img class="itip-icon" src="/api/item/icon?id=${box.id}" alt="" width="40" height="40">` : '<span></span>'}`
    + `<div><b class="itip-name">${wikiLink(first)}</b>${tags}${second ? `<div class="itip-kind">${esc(second)}</div>` : ''}</div></div>`
    + (slot ? `<div class="itip-slot">${esc(slot)}</div>` : '')
    + (text ? `<div class="itip-text">${esc(text)}</div>` : '')
    + (jobs ? `<div class="itip-slot">${esc(jobs)}</div>` : '')
    + (uses.length ? `<div class="itip-uses"><div class="itip-head">Used for</div>${shown.map((l) => `<div class="iuse">${l}</div>`).join('')}`
      + `${left ? `<div class="iuse muted">+${left} more (click the item)</div>` : ''}</div>` : '')
    + `<div class="itip-foot">${more ? `<div>${esc(more)}</div>` : ''}${where ? `<div>${esc(where)}</div>` : ''}`
    + `<div class="itip-hint">${kept ? 'A name opens its wiki page in a new tab.' : 'Click the item to keep this open and use its links.'}</div></div>`;
}

// ------------------------------------------------------------------ the box on the page
const asked = new Map(); // item id -> its answer, asked once
let helpers = null;      // the names boxHtml needs, read when the first box opens
let tip = null;          // the box
let shown = 0;           // the item it is (or will be) about
let kept = false;        // a click keeps it open
let at = { x: 0, y: 0 };

function ask(id) {
  if (!asked.has(id)) {
    asked.set(id, fetch(`/api/item/box?id=${id}`).then((r) => {
      if (!r.ok) throw new Error(`item ${id}: ${r.status}`);
      return r.json();
    }).catch((e) => { asked.delete(id); throw e; }));
  }
  return asked.get(id);
}

function hide() {
  shown = 0;
  kept = false;
  if (tip) { tip.hidden = true; tip.classList.remove('kept'); }
}

function place() {
  const w = tip.offsetWidth;
  const h = tip.offsetHeight;
  const x = at.x + PAD + w > window.innerWidth - 8 ? at.x - w - PAD : at.x + PAD;
  const y = Math.min(at.y + PAD, window.innerHeight - h - 8);
  tip.style.left = `${Math.max(8, x)}px`;
  tip.style.top = `${Math.max(8, y)}px`;
}

// table: the bag list (rows with data-iid); itemOf(id): the item as the list has it
export function setupItemTip(table, itemOf) {
  tip = document.createElement('div');
  tip.id = 'item-tip';
  tip.className = 'tip item-tip';
  tip.hidden = true;
  document.body.append(tip);
  const rowAt = (e) => e.target.closest?.('tr[data-iid]');
  const beside = (row) => { const b = row.getBoundingClientRect(); return { x: b.left + Math.min(b.width / 2, 260), y: b.top + b.height / 2 }; };

  async function show(id, keep) {
    shown = id;
    kept = keep;
    let parts;
    try {
      helpers ||= Promise.all([import('/atlas/js/items.js'), import('./nms.js')])
        .then(([items, nms]) => ({ typeText: items.typeText, jobsText: items.jobsText, usesLines: nms.usesLines }));
      parts = await Promise.all([ask(id), helpers]);
    } catch {
      if (shown === id) hide(); // (an older program, or an item the game's files do not have: no box)
      return;
    }
    if (shown !== id || kept !== keep || !itemOf(id)) return;
    tip.innerHTML = boxHtml(parts[0], itemOf(id), parts[1], keep);
    tip.classList.toggle('kept', keep);
    tip.hidden = false;
    tip.scrollTop = 0;
    place();
  }
  const keepOpen = (row, spot) => {
    const id = Number(row.dataset.iid);
    if (kept && shown === id) { hide(); return; } // the same item again: closed
    at = spot;
    show(id, true);
  };

  table.addEventListener('mousemove', (e) => {
    if (kept) return;
    at = { x: e.clientX, y: e.clientY };
    const id = Number(rowAt(e)?.dataset.iid || 0);
    if (!id) hide();
    else if (id !== shown) show(id, false);
    else if (!tip.hidden) place();
  });
  table.addEventListener('mouseleave', () => { if (!kept) hide(); });
  table.addEventListener('click', (e) => { const row = rowAt(e); if (row) keepOpen(row, { x: e.clientX, y: e.clientY }); });
  // the keyboard: Tab reaches the list, up and down move through it, Enter keeps the box open
  table.addEventListener('focusin', (e) => {
    const row = rowAt(e);
    if (!row || kept || !row.matches(':focus-visible')) return;
    at = beside(row);
    show(Number(row.dataset.iid), false);
  });
  table.addEventListener('focusout', () => { if (!kept) hide(); });
  table.addEventListener('keydown', (e) => {
    const row = rowAt(e);
    if (!row) return;
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); keepOpen(row, beside(row)); return; }
    const next = e.key === 'ArrowDown' ? row.nextElementSibling : e.key === 'ArrowUp' ? row.previousElementSibling : null;
    if (!next?.dataset.iid) return;
    e.preventDefault();
    row.tabIndex = -1;
    next.tabIndex = 0;
    if (kept) hide();
    next.focus();
  });
  tip.addEventListener('click', (e) => {
    if (e.target.closest('[data-close]')) { hide(); return; }
    const nm = e.target.closest('[data-goto-i]');
    if (!nm) return;
    e.preventDefault();
    hide();
    window.dispatchEvent(new CustomEvent('wm-open-nm', { detail: { zone: Number(nm.dataset.gotoZone), i: Number(nm.dataset.gotoI) } }));
  });
  document.addEventListener('pointerdown', (e) => { if (kept && !tip.contains(e.target) && !table.contains(e.target)) hide(); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !tip.hidden) hide(); });
  window.addEventListener('hashchange', hide);
  window.addEventListener('wm-lang', () => { if (kept) show(shown, true); else hide(); });
}
