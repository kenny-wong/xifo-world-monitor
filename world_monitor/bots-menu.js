// Right click on a party or a bot of the Watch view (2.136.0, user 2027-01-01: "Right click the party can suggest route to
// them and show on world map"): the ways there, its spot on the World map, or the camera. The World map hears 'wm-map-spot'
// (atlas-link.js).
import { YOU, nameOf, spotOf, title } from './bots-core.js';
import { areaOf } from './bots-side.js';
import { watchBot, watchGroup, W } from './bots-watch.js';
import { $, esc } from './me-format.js';

let menu = null;
const close = () => { if (menu) menu.hidden = true; };

// what a right click is on: { zone, ids, name, g, bot } or null
function pickOf(target) {
  const q = (s) => target.closest?.(s);
  const line = q('.bw-party'), who = q('[data-watch]');
  const id = !line && who ? who.dataset.watch : '';
  if (!line && who && !id) return null; // (offline now)
  const g = line ? W.groups.find((x) => x.key === line.dataset.key) : id ? W.groupOf(id) : q('#bw-stage') ? W.groups.find((x) => x.key === W.scene?.key) : null;
  if (!g) return null;
  const p = id && W.all.get(id);
  return { zone: g.zone, g, bot: id, ids: id ? [id] : g.ids.filter((i) => !i.startsWith(YOU)), name: p ? nameOf(p) : title(g, W.all), area: areaOf(W.all.get(g.ids[0])) };
}

async function toMap(pick, route) {
  let rows = [];
  try {
    const res = await fetch(`/api/bots/stage?zone=${pick.zone}`);
    if (res.ok) rows = (await res.json()).bots;
  } catch { /* the area is shown without the spot */ }
  window.dispatchEvent(new CustomEvent('wm-map-spot', { detail: { ...spotOf(pick, rows), ...(route ? { route: true } : {}) } }));
}

export function setupMenu() {
  menu = document.createElement('div');
  menu.className = 'bw-menu';
  menu.hidden = true;
  menu.setAttribute('role', 'menu');
  document.body.append(menu);
  $('#bw').addEventListener('contextmenu', (e) => {
    const pick = pickOf(e.target);
    close();
    if (!pick) return;
    e.preventDefault();
    const withYou = pick.g.ids.some((i) => i.startsWith(YOU)); // (no way to go: you are there)
    const item = (act, text) => `<button type="button" role="menuitem" data-act="${act}">${text}</button>`;
    menu.innerHTML = `<p><b>${esc(pick.name)}</b><br>${esc(pick.area)}</p>${withYou ? '' : item('route', 'Suggest route')}${item('map', 'Show on the World map')}${item('watch', 'Watch')}`;
    menu.hidden = false;
    const r = menu.getBoundingClientRect(), t = e.target.getBoundingClientRect();
    const [x, y] = e.clientX || e.clientY ? [e.clientX, e.clientY] : [t.left + 20, t.top + 20]; // (the keyboard's menu key)
    menu.style.left = `${Math.max(6, Math.min(innerWidth - r.width - 6, x))}px`;
    menu.style.top = `${Math.max(6, Math.min(innerHeight - r.height - 6, y))}px`;
    menu.onclick = (ev) => {
      const act = ev.target.closest('[data-act]')?.dataset.act;
      if (!act) return;
      close();
      if (act !== 'watch') toMap(pick, act === 'route');
      else if (pick.bot) watchBot(pick.bot);
      else watchGroup(W.groups.find((g) => g.key === pick.g.key) || pick.g);
    };
    menu.querySelector('button').focus({ preventScroll: true });
  });
  document.addEventListener('pointerdown', (e) => { if (!menu.hidden && !menu.contains(e.target)) close(); }, true);
  window.addEventListener('keydown', (e) => {
    if (menu.hidden) return;
    const all = [...menu.querySelectorAll('button')], i = all.indexOf(document.activeElement);
    if (e.key === 'Escape') close();
    else if (e.key === 'ArrowDown') all[(i + 1) % all.length].focus();
    else if (e.key === 'ArrowUp') all[(i - 1 + all.length) % all.length].focus();
    else return;
    e.preventDefault();
    e.stopPropagation();
  }, true);
  window.addEventListener('wheel', close, { passive: true });
  window.addEventListener('blur', close);
}
