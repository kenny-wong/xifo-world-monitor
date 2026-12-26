// The popup that introduces new features after an update (2.92.0 for Live Players; since 2.119.0 for every feature in
// features.js, user 2026-12-26: "it will check user from which version to the latest"). The program knows which version
// you came from (/api/intro): only what is newer than that is introduced, each feature once, oldest first, one step
// each with a moving example. It turns nothing on by itself. Closing it is the end of all of them; opening a feature from
// it leaves the ones not looked at yet for the next time the page opens. The Live Players tab's "See an example" shows
// that one again. newer() and pending() are DOM-free (tested).
import { FEATURES } from './features.js';
import { viewOnly } from './lan.js';

const KEY = 'xifo:wm:news:v1'; // the ids introduced in this browser (since 2.92.0; the program keeps its own list)

const parts = (v) => String(v).split('.').map(Number);
export function newer(a, b) {
  const x = parts(a), y = parts(b);
  for (let i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] > y[i];
  return false;
}

// What to introduce to someone who came from version `from` (null: not known) and now runs `version`; seen: ids
// introduced before. (The page's files can be newer than the program that runs: what it does not have yet waits.)
export const pending = (features, { version, from, seen }) => features
  .filter((f) => (!from || newer(f.since, from)) && !newer(f.since, version) && !seen.includes(f.id));

function readSeen() {
  try {
    const list = JSON.parse(localStorage.getItem(KEY) || '[]');
    return Array.isArray(list) ? list : [];
  } catch {
    return [];
  }
}
function markSeen(ids) {
  try {
    localStorage.setItem(KEY, JSON.stringify([...new Set([...readSeen(), ...ids])]));
  } catch { /* storage blocked: the program keeps them */ }
}

const getJson = (url) => fetch(url, { cache: 'no-store' }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
const tell = (body) => fetch('/api/intro', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-World-Monitor': 'intro' }, body: JSON.stringify(body) }).catch(() => null);

// The popup itself, not shown yet. items: [{ f: a feature, d: the answer to its ask }]; head: the line above.
// onGo(feature, ids looked at) for its Open button, onClose() for Close / Done.
export function buildPopup(items, { head, onGo, onClose }) {
  const box = document.createElement('dialog');
  const many = items.length > 1;
  const looked = new Set();
  box.className = 'news-pop';
  box.setAttribute('aria-label', head);
  box.innerHTML = `
    <div class="news-map"><iframe loading="lazy"></iframe></div>
    <div class="news-side">
      <div class="news-head"><p class="news-new">${head}</p><button type="button" class="news-x" aria-label="Close" title="Close">&times;</button></div>
      ${many ? `<div class="news-steps">${items.map(({ f }, i) => `<button type="button" data-step="${i}"><i>${i + 1}</i>${f.name}</button>`).join('')}</div>` : ''}
      <div class="news-text" aria-live="polite"></div>
      <div class="news-acts"></div>
    </div>`;
  const $ = (sel) => box.querySelector(sel);
  let at = 0;

  function show(i, focus) {
    at = i;
    const { f, d } = items[i], val = (x) => (typeof x === 'function' ? x(d) : x);
    const last = i === items.length - 1;
    looked.add(f.id);
    const frame = $('iframe');
    frame.title = `Example: ${f.name}`;
    frame.src = f.example; // (one frame: the example before stops)
    $('.news-text').innerHTML = `<h2>${val(f.title)}</h2><p>${val(f.lead)}</p><h3>${val(f.howTitle) || 'How to use it'}</h3>
      <ol>${val(f.how).map((s) => `<li>${s}</li>`).join('')}</ol>${f.note ? `<p class="news-note">${val(f.note)}</p>` : ''}`;
    $('.news-text').scrollTop = 0;
    $('.news-acts').innerHTML = `<button type="button" class="btn news-go">${f.go.label}</button><span></span>`
      + (many ? `<button type="button" class="btn news-back"${i ? '' : ' disabled'}>Back</button><button type="button" class="btn news-next">${last ? 'Done' : 'Next'}</button>`
        : '<button type="button" class="btn news-next">Close</button>');
    $(many ? '.news-next' : '.news-go').classList.add('main');
    box.querySelectorAll('[data-step]').forEach((b, n) => {
      b.setAttribute('aria-current', n === i ? 'step' : 'false');
      b.classList.toggle('looked', looked.has(items[n].f.id));
    });
    if (focus) $('.news-acts .main').focus();
  }

  box.addEventListener('click', (e) => {
    if (e.target === box || e.target.closest('.news-x')) onClose(); // (a click beside it)
    else if (e.target.closest('[data-step]')) show(Number(e.target.closest('[data-step]').dataset.step));
    else if (e.target.closest('.news-back')) show(at - 1, true);
    else if (e.target.closest('.news-next')) {
      if (at < items.length - 1) show(at + 1, true);
      else onClose();
    } else if (e.target.closest('.news-go')) onGo(items[at].f, [...looked]);
  });
  box.addEventListener('cancel', (e) => { e.preventDefault(); onClose(); }); // (Esc)
  show(0);
  return box;
}

export const headFor = (from) => (from ? `New since your version ${from}` : 'New in the World monitor');

let box = null;

// done(ids or null): what was introduced; null: all of it
function open(items, head, openTab, done) {
  if (box) return;
  const shut = () => {
    box.remove(); // (its example stops moving)
    box = null;
  };
  box = buildPopup(items, {
    head,
    onClose() {
      shut();
      done(null);
    },
    onGo(f, looked) {
      shut();
      done(looked);
      if (f.go.tab) openTab(f.go.tab);
      else document.querySelector(f.go.press)?.click();
    },
  });
  document.body.append(box);
  box.showModal();
  box.querySelector('.news-acts .main').focus();
}

async function introduce(openTab) {
  const now = await getJson('/api/intro');
  if (!now) return; // (a program from before it: after its restart)
  const list = pending(FEATURES, { ...now, seen: [...now.seen, ...readSeen()] });
  const answers = await Promise.all(list.map((f) => (f.ask ? getJson(f.ask) : {})));
  if (answers.includes(null)) return; // (the next page load tries again)
  const items = list.map((f, i) => ({ f, d: answers[i] })).filter(({ f, d }) => !f.skip?.(d));
  if (!items.length) {
    if (now.from !== now.version) tell({ done: true });
    return;
  }
  const ids = items.map(({ f }) => f.id);
  open(items, headFor(now.from), openTab, (looked) => {
    const all = !looked || ids.every((id) => looked.includes(id));
    markSeen(all ? ids : looked);
    tell(all ? { done: true } : { seen: looked });
  });
}

// openTab(name): shows a tab. Returns show(id): that feature's popup again.
export function setupNews(openTab) {
  if (!viewOnly) introduce(openTab);
  return async (id) => {
    const f = FEATURES.find((x) => x.id === id);
    open([{ f, d: f.ask ? await getJson(f.ask) : {} }], 'In the World monitor', openTab, () => markSeen([id]));
  };
}
