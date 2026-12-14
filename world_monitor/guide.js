// (2.73.0, user 2026-12-14: "When I click on the mission/quests, it directly show me how to do the quest/mission with
// detail text (jp and english) and images. And if the key item and item I need. Show it as checklist that I own or
// not, and show how to get it.") The guide panel of the My stats tab: a quest's or mission's own log text in English
// and Japanese, a checklist of the items and key items it needs (yours or not, and how to get each), where to go,
// the reward, and the walkthroughs of BG Wiki and FF11用語辞典 side by side. /api/guide gives the first parts at once;
// each wiki comes from /api/guide/wiki when the panel opens (the monitor keeps the pages, and serves their pictures).
import { areaJa, dual } from './lang.js';

const $ = (sel) => document.querySelector(sel);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = (n) => Number(n || 0).toLocaleString();
const area = (zone, en) => (en ? dual(en, areaJa(zone)) : '');

let open = null;     // {kind, log, id, char}
let asked = 0;       // the newest request, so an older answer never draws over a newer one

// ------------------------------------------------------------------ the parts (DOM-free)
export function posText(pos) {
  return Array.isArray(pos) && pos.length === 3 ? `(${pos.map((v) => Math.round(v)).join(', ')})` : '';
}

// One way to get a need, as a line of HTML
export function howLine(h, story = 'quest') {
  const where = h.area ? ` in ${area(h.zone, h.area)}` : '';
  switch (h.kind) {
    case 'here': return h.npc
      ? `Get it from <b>${esc(h.npc)}</b>${where} <span class="muted">${posText(h.pos)}</span>`
      : `Handed to you during this ${story}${where}`;
    case 'combine': return `Made from ${h.parts} key items, found as below; they join into the item by themselves`;
    case 'drop': return `Drops from <b>${esc(h.mob)}</b>${where} <span class="muted">${h.rate}%</span>`;
    case 'steal': return `Steal from <b>${esc(h.mob)}</b>${where}`;
    case 'despoil': return `Despoil from <b>${esc(h.mob)}</b>${where}`;
    case 'shop': return `Sold by <b>${esc(h.npc)}</b>${where} <span class="muted">${fmt(h.price)} gil</span>`;
    case 'craft': return `Craft: <b>${esc(h.craft)}</b> <span class="muted">level ${h.level}</span>`;
    case 'ah': return `Auction house: <b>${fmt(h.count)}</b> for sale now <span class="muted">from ${fmt(h.min)} gil</span>`;
    case 'quest':
    case 'mission': return `From the ${h.kind} <a href="#" class="g-link" data-g-kind="${h.kind === 'quest' ? 'q' : 'm'}" data-g-log="${h.log}" data-g-id="${h.id}">${dual(h.story, h.story_ja)}</a>`
      + `${h.npc ? ` (${esc(h.npc)}${where})` : where}`;
    case 'npc': return `From <b>${esc(h.npc)}</b>${where}`;
    case 'mob': return `From defeating <b>${esc(h.mob || h.npc)}</b>${where}`;
    default: return esc(h.kind);
  }
}

function needRow(n, done, nested = false, story = 'quest') {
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
  const how = n.how.length && !(done && ok)
    ? `<ul class="g-how">${n.how.map((h) => `<li>${howLine(h, story)}</li>`).join('')}</ul>`
    : (n.how.length ? '' : (n.type === 'gil' ? '' : '<ul class="g-how"><li class="muted">No source found in the server\'s data: see the walkthrough below</li></ul>'));
  const parts = (n.parts || []).length ? `<ol class="g-parts">${n.parts.map((p) => `<li>${needRow(p, done, true, story)}</li>`).join('')}</ol>` : '';
  return `<div class="g-need${ok ? ' ok' : ''}${nested ? ' nested' : ''}">${box}${icon}<div class="g-need-body">`
    + `<div class="g-need-name">${dual(n.name, n.ja)}${count}<span class="g-have">${have}</span></div>${desc}${how}${parts}</div></div>`;
}

export function readyCount(needs) {
  let ready = 0;
  for (const n of needs) if (n.owned) ready += 1;
  return [ready, needs.length];
}

function drawLocal(g) {
  const st = g.state || {};
  const chip = st.done ? '<span class="me-state done">Done</span>' : st.current ? '<span class="me-state now">In progress</span>' : '<span class="me-state">Not done</span>';
  const kindName = g.kind === 'q' ? 'Quest' : 'Mission';
  const logText = (g.log_text.en || g.log_text.ja)
    ? `<div class="g-two"><div><h4>In the game's log</h4><p class="g-pre">${esc(g.log_text.en)}</p></div>`
      + `<div lang="ja"><h4>ゲーム内のログ</h4><p class="g-pre">${esc(g.log_text.ja)}</p></div></div>`
    : '';
  const [ready, all] = readyCount(g.needs);
  const needs = g.needs.length
    ? `<section class="g-sec"><h3>What you need <span class="muted">${st.done ? 'done: not needed any more' : `${ready} of ${all} ready`}</span></h3>`
      + g.needs.map((n) => needRow(n, st.done, false, g.kind === 'q' ? 'quest' : 'mission')).join('') + '</section>'
    : (g.scripted ? '<section class="g-sec"><h3>What you need</h3><p class="muted">No items or key items in the server\'s script: talking to the people below is enough.</p></section>' : '');
  const where = g.where.length
    ? `<section class="g-sec"><h3>Where to go</h3><ul class="g-where">${g.where.map((p) => `<li><b>${esc(p.name)}</b> ${area(p.zone, p.area)} <span class="muted">${posText(p.pos)}</span></li>`).join('')}</ul></section>`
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
  $('#g-head').innerHTML = `<div class="g-title"><span class="muted">${kindName}</span>${chip}${doneAt}<h2>${dual(g.name, g.ja)}</h2></div>`
    + '<button type="button" class="btn small" id="g-close" title="Close (Esc)">Close</button>';
  $('#g-local').innerHTML = logText + needs + where + reward
    + (g.scripted ? '' : '<p class="muted g-note">This one has no script of its own on the server (a chapter, or a quest written into its NPCs): the walkthroughs below say what to do.</p>');
}

function wikiPart(lang, w) {
  const site = lang === 'ja' ? 'FF11用語辞典' : 'BG Wiki';
  if (!w) return `<p class="muted">Reading ${site}...</p>`;
  if (w.error) return `<p class="muted">${esc(w.error)}</p>`;
  return `<div class="g-wiki-head"><a href="${esc(w.url)}" target="_blank" rel="noopener noreferrer">${esc(w.title)} on ${site}</a>`
    + `${w.stale ? ' <span class="muted">(kept copy: the wiki did not answer)</span>' : ''}`
    + `<button type="button" class="btn small g-refresh" data-lang="${lang}" title="Read the page again">Refresh</button></div>`
    + `<div class="g-wiki-body">${w.html}</div>`;
}

async function askWiki(lang, refresh = false) {
  const me = open;
  const box = $(`#g-wiki-${lang}`);
  box.innerHTML = wikiPart(lang, null);
  try {
    const q = new URLSearchParams({ kind: me.kind, log: me.log, id: me.id, lang });
    if (refresh) q.set('refresh', '1');
    const w = await (await fetch(`/api/guide/wiki?${q}`, { signal: AbortSignal.timeout(30000) })).json();
    if (open !== me) return;
    box.innerHTML = wikiPart(lang, w);
  } catch (e) {
    if (open === me) box.innerHTML = `<p class="muted">Could not read the wiki: ${esc(e.message || e)}</p>`;
  }
}

// ------------------------------------------------------------------ open and close
export async function openGuide(kind, log, id, char) {
  open = { kind, log: Number(log), id: Number(id), char };
  const n = ++asked;
  const panel = $('#me-guide');
  panel.hidden = false;
  document.body.classList.add('g-open');
  $('#g-head').innerHTML = '<div class="g-title"><h2 class="muted">Reading...</h2></div><button type="button" class="btn small" id="g-close">Close</button>';
  $('#g-local').innerHTML = '';
  panel.scrollTop = 0;
  askWiki('en');
  askWiki('ja');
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
  open = null;
  asked += 1;
  $('#me-guide').hidden = true;
  document.body.classList.remove('g-open');
}

export function setupGuide(currentChar) {
  const panel = $('#me-guide');
  panel.addEventListener('click', (e) => {
    if (e.target.closest('#g-close')) return closeGuide();
    const link = e.target.closest('.g-link');
    if (link) {
      e.preventDefault();
      return openGuide(link.dataset.gKind, link.dataset.gLog, link.dataset.gId, currentChar());
    }
    const again = e.target.closest('.g-refresh');
    if (again) askWiki(again.dataset.lang, true);
    return undefined;
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && open) closeGuide();
  });
}
