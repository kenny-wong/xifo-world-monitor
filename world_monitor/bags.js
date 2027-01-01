// The Bags page of My stats: the quests that make your bags bigger (world_monitor_bags.py). A panel for your own bag and
// one for the Mog Safe, each with how big it is now and its quests in order; the one to do next is open, with what to do
// step by step and the items it wants. Asked for on its own, after the overview.
import { followLink, needRow, readyCount, spotLink } from './guide.js';
import { dual } from './lang.js';
import { $, area, esc } from './me-format.js';

const QUIET_MS = 300000;    // while the page is not on screen, only its count on the tab is needed
const TITLE = { bag: 'Your bag', safe: 'Mog Safe' };
const LINE = { bag: 'the Gobbiebag quests, from Bluffnix in Lower Jeuno', safe: 'the Moogle quests, in your own Mog House' };
const STATE = { done: 'Done', now: 'In progress', next: 'Do this next', later: 'Later' };

let last = null;            // the last answer
let asked = 0;              // the newest request: an older answer (another character's) never draws over a newer one
let askedAt = 0;
const opened = new Map();   // the quests opened or closed by hand
const drawn = new Map();    // what each box shows: drawn again only when that changes

// ------------------------------------------------------------------ the parts (DOM-free)
// when midnight in Japan (15:00 UTC) is on this computer's clock
export function japanMidnight(now = new Date()) {
  const d = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate(), 15));
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

// whether the fame asked for is there: true, false, or null when it is not known
export const fameOk = (f) => (f.have == null ? null : f.have >= f.need);

// what a panel says under its bar
export function sizeNote(line) {
  const what = line.key === 'bag' ? 'bag' : 'Mog Safe';
  if (line.size == null) return `How big your ${what} is now is not known yet.`;
  if (line.size >= line.most) {
    return line.done === line.steps.length ? `Your ${what} is as big as these quests make it.`
      : `Your ${what} already has ${line.size} slots, the most there is: these quests would not make it bigger.`;
  }
  return '';
}

// the steps of one quest: [{ ok: true (done), false (not yet), null (nobody can tell), html }]
export function howTo(line, step, before = null) {
  const f = step.fame;
  const begun = step.state === 'now' || step.state === 'done';
  const place = dual(f.en, f.ja);
  const out = [];
  if (step.state === 'later' && before) out.push({ ok: false, html: `Finish <b>${dual(before.name, before.ja)}</b> first.` });
  if (f.need > 1) {
    const who = f.who;
    const yours = f.have != null ? `Yours is ${f.have}.`
      : who ? `Yours is not known yet: talk to <b>${esc(who.name)}</b> in ${area(who.zone, who.area)}${spotLink({ zone: who.zone, map: who.map, c: [who.x, who.y], grid: who.grid, area: who.area }, who.name)}.` : '';
    const rises = f.have != null && f.have < f.need && f.also ? ` <span class="muted">(${esc(f.also)})</span>` : '';
    out.push({ ok: begun || fameOk(f), html: `Have fame rank <b>${f.need}</b> or more in ${place || 'your home nation'}. ${yours}${rises}` });
  }
  const gifts = step.needs.filter((n) => n.type === 'item' && !n.place);
  const ready = readyCount(gifts)[0];
  const have = gifts.length && step.state !== 'done' ? ` <span class="muted">You have ${ready} of ${gifts.length}.</span>` : '';
  const grows = `from ${step.from} to <b>${step.to}</b> slots`;
  if (line.key === 'bag') {
    const w = step.where[0] || {};
    const name = w.name || 'Bluffnix';
    const instead = step.instead.map((n) => `one <b>${dual(n.name, n.ja)}</b>`).join(' or ');
    out.push({ ok: begun, html: `Talk to <b>${esc(name)}</b> in ${area(w.zone, w.area || 'Lower Jeuno')}${spotLink(w, name)} and say yes.` });
    out.push({ ok: step.state === 'done', html: `Give him all ${gifts.length === 4 ? 'four' : gifts.length} items in one trade${instead ? `, or only ${instead} instead` : ''}.${have}` });
    out.push({ ok: step.state === 'done', html: `Your bag grows ${grows}. If you have a Mog Satchel, it grows too.` });
    return out;
  }
  const bed = step.needs.find((n) => n.place);
  const city = f.en ? `, ${place}` : '';
  const waits = line.waits || {};
  if (bed) {
    out.push({ ok: begun, html: `Place a <b>${dual(bed.name, bed.ja)}</b> in the Mog House of your home nation${city}. Then go out and come back in. Leave the bed there until the Moogle has asked you.` });
  }
  out.push({ ok: begun, html: `${waits.bed === 'tally' ? 'Wait for the next conquest tally (once a week)' : 'Wait a minute'}, then talk to the <b>Moogle</b> there and say yes.` });
  out.push({ ok: step.state === 'done', html: `Give the Moogle ${gifts.length === 2 ? 'both' : `all ${gifts.length}`} items in one trade.${have}` });
  out.push({ ok: step.state === 'done', html: `Go out. ${waits.gift === 'midnight' ? `After midnight in Japan (${japanMidnight()} on your clock)` : 'After a minute'}, come back in and talk to the Moogle again. Your Mog Safe grows ${grows}, and Mog Safe 2 too.` });
  return out;
}

// ------------------------------------------------------------------ drawing
const tick = (ok) => `<span class="g-box ${ok ? 'ok' : 'wait'}" aria-label="${ok ? 'Done' : 'Not yet'}">${ok ? '&#10003;' : ''}</span>`;

function icons(step) {
  if (step.state === 'done') return '';
  return step.needs.filter((n) => n.id).map((n) => `<img class="bg-item${n.owned ? ' ok' : ''}" src="/api/item/icon?id=${n.id}" alt="" title="${esc(n.name)}: ${n.owned ? 'you have it' : 'not yet'}" width="20" height="20" loading="lazy">`).join('');
}

const need = (n) => needRow(n, false, false, 'quest', 3);

function stepHtml(line, step, before) {
  const key = `${step.log}:${step.id}`;
  const open = opened.has(key) ? opened.get(key) : step.state === 'now' || step.state === 'next';
  const needs = step.state === 'done' ? '' : `<div class="bg-needs">${step.needs.map(need).join('')}</div>`
    + (step.instead.length ? `<p class="bg-or">Or instead of all of these</p><div class="bg-needs">${step.instead.map(need).join('')}</div>` : '');
  return `<li><details class="bg-step ${step.state}" data-step="${key}"${open ? ' open' : ''}>`
    + `<summary>${tick(step.state === 'done')}<span class="bg-name">${dual(step.name, step.ja)}</span><span class="bg-items">${icons(step)}</span>`
    + `<span class="bg-size">${step.from} &rarr; <b>${step.to}</b></span><span class="me-state ${step.state === 'next' ? 'now' : step.state}">${step.state === 'next' && !step.adds ? 'Next' : STATE[step.state]}</span></summary>`
    + `<div class="bg-body"><ol class="bg-how">${howTo(line, step, before).map((h) => `<li>${tick(h.ok)}<span>${h.html}</span></li>`).join('')}</ol>${needs}`
    + `<button type="button" class="btn small g-link" data-g-kind="q" data-g-log="${step.log}" data-g-id="${step.id}">Open the full guide</button></div></details></li>`;
}

function lineHtml(line) {
  const full = line.steps.map((s) => `<i class="${line.size != null && line.size >= s.to ? 'on' : ''}" title="${s.to} slots"></i>`).join('');
  const note = sizeNote(line);
  return `<section class="panel bg-line" aria-label="${TITLE[line.key]}"><div class="panel-head"><h2>${TITLE[line.key]}</h2><span class="hint">${LINE[line.key]}</span></div>`
    + `<div class="bg-now"><p><b>${line.size ?? '?'}</b> of ${line.most} slots <span class="muted">${line.done} of ${line.steps.length} quests done</span></p>`
    + `<div class="bg-bar" style="grid-template-columns:repeat(${line.steps.length},1fr)">${full}</div>${note ? `<p class="bg-note">${note}</p>` : ''}</div>`
    + `<div class="bg-scroll"><ol class="bg-steps">${line.steps.map((s, i) => stepHtml(line, s, line.steps[i - 1])).join('')}</ol></div></section>`;
}

export function drawBags() {
  const lines = last?.lines;
  if (!lines) return;
  $('#me-pg-bags').textContent = `${lines.reduce((n, l) => n + l.done, 0)} / ${lines.reduce((n, l) => n + l.steps.length, 0)}`;
  for (const line of lines) {
    const box = $(`#bg-${line.key}`);
    const text = lineHtml(line);
    if (drawn.get(line.key) === text) continue;
    drawn.set(line.key, text);
    const at = box.querySelector('.bg-scroll')?.scrollTop || 0;
    box.innerHTML = text;
    box.querySelector('.bg-scroll').scrollTop = at;
  }
}

// ------------------------------------------------------------------ asking
export async function refreshBags(char, force = false) {
  const hidden = $('.bg-page').hidden;
  if (!force && hidden && last?.char === char && Date.now() - askedAt < QUIET_MS) return;
  const n = ++asked;
  askedAt = Date.now();
  const note = $('#bg-note');
  try {
    const res = await fetch(`/api/me/bags?char=${char}`, { signal: AbortSignal.timeout(60000) });
    const body = await res.json();
    if (n !== asked) return;
    if (res.status === 404) throw new Error('restart the monitor, it is older than this page');
    if (!res.ok || body.error) throw new Error(body.error || `HTTP ${res.status}`);
    last = body;
    note.hidden = true;
    drawBags();
  } catch (e) {
    if (n !== asked || last?.char === char) return;
    note.textContent = `Could not read the bag quests: ${e.message || e}`;
    note.hidden = false;
  }
}

export function setupBags(currentChar) {
  const root = $('.bg-page');
  root.addEventListener('click', (e) => { followLink(e, currentChar); });
  // (only what a click opens or closes is kept: drawing sets "open" too, and that fires "toggle")
  root.addEventListener('click', (e) => {
    const box = e.target.closest('summary')?.parentElement;
    if (box?.dataset.step) opened.set(box.dataset.step, !box.open);
  });
  $('[data-me-page="bags"]').addEventListener('click', () => { if (currentChar()) refreshBags(currentChar(), true); });
}
