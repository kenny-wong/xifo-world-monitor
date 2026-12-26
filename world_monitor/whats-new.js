// (2.92.0, user 2026-12-23: "When someone is updated to this new version. Guide him that there is new function added and
// how to turn it on and what is look like with demo page in the center as popup") A popup about a big new feature, shown
// once per browser at the first page after the update: what it does, how to turn it on, and a moving example of it (the
// feature's own page with made-up players). It turns nothing on by itself; its button opens the tab. The tab's "See an
// example" opens it again. shouldShow() is DOM-free (tested).
// (2.93.0) Never by itself once sharing was turned on or off on this PC (/api/online "chosen"): another browser, or a
// cleared one, does not ask again.
import { viewOnly } from './lan.js';

export const NEWS_ID = 'live-players';
const KEY = 'xifo:wm:news:v1';

// Once per browser, and only when the program running has the feature (its files may be newer than it is).
// seen: the ids kept in the browser (null: storage is blocked, so "once" can't be kept: never by itself).
export const shouldShow = (seen, ready) => Boolean(ready) && Array.isArray(seen) && !seen.includes(NEWS_ID);

function readSeen() {
  try {
    const list = JSON.parse(localStorage.getItem(KEY) || '[]');
    return Array.isArray(list) ? list : [];
  } catch {
    return null;
  }
}
function markSeen() {
  try {
    localStorage.setItem(KEY, JSON.stringify([...new Set([...(readSeen() || []), NEWS_ID])]));
  } catch { /* storage blocked */ }
}

let box = null;

function build(openTab, sharing) {
  box = document.createElement('dialog');
  box.className = 'news-pop';
  box.setAttribute('aria-labelledby', 'news-title');
  box.innerHTML = `
    <div class="news-map"><iframe title="Example of the Live Players map, with made-up players" src="/atlas/players.html?example"></iframe></div>
    <div class="news-text">
      <p class="news-new">New in the World monitor</p>
      <h2 id="news-title">Live Players: see who else is playing</h2>
      <p>Other people who play XI: Forever Offline show up on a map, with their job, level, area and what they are doing. Everyone stays in their own world: you can see each other, but you can't meet or trade.</p>
      <h3>${sharing ? 'Where to find it' : 'How to turn it on'}</h3>
      <ol>${sharing ? '<li>Open the <b>Live Players</b> tab, the first one at the top. You are sharing already.</li>'
    : '<li>Open the <b>Live Players</b> tab, the first one at the top.</li><li>Choose <b>On, show me</b>.</li><li>Log in to the game. Your character and everyone else who shares appear on the map.</li>'}</ol>
      <p class="news-privacy">${sharing ? '' : '<b>It is off until you turn it on.</b> '}Only people who share can see each other. They see your name (or Anonymous), job, level, area, rough position and what you are doing. After you log out, your last place stays on their map in grey for up to a day. You can turn it off at any time, here or in the top bar: then you are taken off at once.</p>
      <div class="news-acts"><button type="button" class="btn news-go">Open Live Players</button> <button type="button" class="btn news-later">Not now</button></div>
    </div>`;
  document.body.append(box);
  box.querySelector('.news-later').addEventListener('click', () => box.close());
  box.querySelector('.news-go').addEventListener('click', () => {
    box.close();
    openTab();
  });
  box.addEventListener('click', (e) => { if (e.target === box) box.close(); }); // (a click beside it)
  box.addEventListener('close', () => {
    markSeen();
    box.remove();       // (its example stops moving)
    box = null;
  });
}

function open(openTab, sharing) {
  if (box) return;
  build(openTab, sharing);
  box.showModal();
  box.querySelector('.news-go').focus();
}

// openTab(): shows the Live Players tab. Returns show(): opens the popup again.
export function setupNews(openTab) {
  const state = () => fetch('/api/online', { cache: 'no-store' }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  const seen = readSeen();
  if (!viewOnly && shouldShow(seen, true)) state().then((d) => { if (shouldShow(readSeen(), d && d.here && d.state !== 'none' && !d.chosen)) open(openTab, d.share); });
  return async () => open(openTab, (await state())?.share);
}
