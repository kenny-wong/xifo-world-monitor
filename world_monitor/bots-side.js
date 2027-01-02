// Watch view: the panels round the camera. Parties and their monsters, your favourites, the stories, the boards of the day,
// who grew while you were away, fishing and crafting, and who is on the stage. The sums and words: bots-core.js.
import { byArea, craftRows, few, levels, linkshells, nameOf, poss, race, say, storyLines, title } from './bots-core.js';
import { itemName, itemPic, watchBot, watchGroup, W } from './bots-watch.js';
import { favList, star } from './favs.js';
import { jobPic } from './job-pics.js';
import { areaEn, areaJa, order } from './lang.js';
import { $, esc, fmt } from './me-format.js';
import { KEYS } from './site.js';

const CRAFTS = ['', 'woodworking', 'smithing', 'goldsmithing', 'clothcraft', 'leathercraft', 'bonecraft', 'alchemy', 'cooking']; // (the server's numbers; pictures: crafts/)
const PARTY_KEY = `${KEYS}bots-parties:v1`; // 'area' or 'busy'
const AWAY_KEY = `${KEYS}bots-away:v1`; // the return whose line was closed
const clock = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
const day = (t) => new Date(t * 1000).toLocaleDateString([], { day: 'numeric', month: 'short' });
const hpCls = (v) => (v < 35 ? 'low' : v < 65 ? 'mid' : '');
const bar = (v, cls = hpCls(v)) => `<span class="bw-hp ${cls}"><i style="width:${v}%"></i></span>`;
const put = (el, html) => { if (el.drawn !== html) { el.innerHTML = html; el.drawn = html; } };
const byName = () => {
  if (byName.of !== W.world) { byName.of = W.world; byName.map = new Map(W.world.bots.map((b) => [b.name, b])); }
  return byName.map;
};
// an area's name, as the game writes it (the database leaves out some apostrophes), in the language picked
export const areaOf = (p) => { const en = areaEn(p.zone); return order(/^Area \d+$/.test(en) ? p.area : en, areaJa(p.zone))[0]; };
const areaHtml = (p) => esc(areaOf(p));

// ------------------------------------------------------------------ the numbers on top
function drawNums() {
  const t = W.world.totals, k = t.kinds || {}, sum = (...names) => names.reduce((a, n) => a + (k[n] || 0), 0);
  put($('#bw-nums'), [[t.online, 'online', 'on'], [t.fighting, 'fighting now', 'hunt'], [sum('party hunt'), 'in bot parties', 'party'], [sum('town', 'idle', 'market'), 'in town', 'town'],
    [sum('quest', 'battlefield', 'turnin'), 'on quests', 'quest'], [sum('craft', 'fish', 'gather'), 'crafting, fishing, gathering', 'craft']]
    .map(([v, label, c]) => `<span class="bw-num"><i style="background:var(--${c})"></i><b>${fmt(v)}</b>${label}</span>`).join(''));
}

// ------------------------------------------------------------------ who is on the stage
const member = (p) => `<div class="bw-mem ${p.hpp <= 0 ? 'ko' : ''}" data-watch="${esc(p.id)}"><img src="${jobPic(p.job)}" alt="${esc(p.job)}"><b>${esc(p.name)}</b>`
  + `<span class="l">Lv ${p.lvl} ${esc(p.job)}${p.sub ? `/${esc(p.sub)}` : ''}</span><div class="bars">${bar(p.hpp ?? 100)}<span>${p.hpp ?? 100}%</span>${bar(p.mpp ?? 100, 'mp')}<span>${p.mpp ?? 100}%</span></div>${p.you ? '' : star(p.id)}</div>`;
let lifeOf = null, lifeRows = []; // one bot's own stories, asked when it is alone on the stage
async function askLife(id) {
  lifeOf = id;
  lifeRows = [];
  try {
    const b = await (await fetch(`/api/bot?id=${id}`)).json();
    if (lifeOf !== id) return;
    lifeRows = (b.story || []).slice(0, 4);
    drawMembers(drawMembers.g, drawMembers.one);
  } catch { /* the stories stay away */ }
}
export function drawMembers(g, one) {
  Object.assign(drawMembers, { g, one });
  if (!g) return put($('#bw-members'), '');
  const id = one || (g.ids.length === 1 ? g.ids[0] : null), p = id && W.all.get(id);
  if (!p) return put($('#bw-members'), g.ids.slice(0, 6).map((i) => W.all.get(i)).filter(Boolean).map(member).join('') + '<div class="bw-none"></div>'.repeat(Math.max(0, 6 - g.ids.length)));
  if (!p.you && lifeOf !== id) askLife(id);
  put($('#bw-members'), `${member(p)}<div class="bw-life"><h3>${esc(poss(p.name))} life so far${p.you ? '' : ` <button type="button" class="bw-go" data-open="${esc(id)}">All of it</button>`}</h3>${p.you ? '<p>That is you.</p>'
    : lifeRows.map((s) => `<p><time>${day(s.t)} ${clock(s.t)}</time> ${esc(say(s.text))}</p>`).join('') || '<p>Nothing written down yet</p>'}</div>`);
}

// ------------------------------------------------------------------ parties and what they fight
let lineUp = [], ordered = -99, grouped = true;
try { grouped = localStorage.getItem(PARTY_KEY) !== 'busy'; } catch { /* storage blocked: by area */ }
function groupParties(on) {
  grouped = on;
  try { localStorage.setItem(PARTY_KEY, on ? 'area' : 'busy'); } catch { /* storage blocked: until the page closes */ }
  drawParties();
  $('#bw-parties').scrollTop = 0;
}
function drawParties() {
  const ps = W.groups.filter((g) => (g.type === 'party' || g.type === 'you') && g.ids.length > 1);
  const t = performance.now() / 1000;
  const heat = (g) => g.fights * 3 + (W.foeOf(g) ? 20 : 0) + (g.minHp < 70 ? (70 - g.minHp) * 0.3 : 0) + (g.type === 'you' ? 60 : 0);
  if (t - ordered > 12) { lineUp = ps.slice().sort((a, b) => heat(b) - heat(a)).map((g) => g.key); ordered = t; } // (not at every answer: a line must not run from under the mouse)
  ps.sort((a, b) => (lineUp.indexOf(a.key) + 1 || 999) - (lineUp.indexOf(b.key) + 1 || 999));
  $('#bw-p-count').textContent = ps.length ? `${few(ps.length, 'party', 'parties')}, ${ps.filter((g) => g.fights).length} fighting` : '';
  for (const b of document.querySelectorAll('[data-parties]')) b.setAttribute('aria-pressed', String((b.dataset.parties === 'area') === grouped));
  const line = (g) => {
    const [text, cls] = W.statusOf(g), foe = W.foeOf(g);
    return `<button type="button" class="bw-party ${W.scene?.key === g.key ? 'now' : ''}" data-key="${esc(g.key)}" title="Click: watch. Right-click: route there, or the World map"><span class="a">${g.type === 'you' ? `<em>Your party</em> <small>led by ${esc(g.lead)}</small>` : esc(title(g, W.all))}${grouped ? '' : `${g.type === 'you' ? '<small>,</small>' : ''} <small>${areaHtml(W.all.get(g.ids[0]))}</small>`}</span>`
      + `<span class="m">${g.ids.slice(0, 6).map((i) => W.all.get(i)).map((p) => `<span class="bw-mm ${p.hpp <= 0 ? 'ko' : ''}" title="${esc(nameOf(p))}, Lv ${p.lvl} ${esc(p.job)}"><img src="${jobPic(p.job)}" alt="">${bar(p.hpp ?? 100)}</span>`).join('')}</span>`
      + `<span class="bw-foe ${foe ? (foe.down ? 'down' : '') : 'none'}"${foe ? ` title="${esc(foe.name)} Lv ${foe.lvl}, ${esc(foe.tough)}"` : ''}>${foe?.pic ? `<img src="${esc(foe.pic)}" alt="">` : ''}${foe && !foe.down ? bar(foe.hpp, 'foe') : ''}</span>`
      + `<span class="s ${cls}">${levels(g)} &middot; ${esc(text)}</span></button>`;
  };
  put($('#bw-parties'), (grouped ? byArea(ps, (g) => areaOf(W.all.get(g.ids[0]))).map(({ name, rows }) => {
    const n = rows.filter((g) => g.fights).length;
    return `<h3 class="bw-area">${esc(name)}<span>${few(rows.length, 'party', 'parties')}${n ? `, ${n} fighting` : ''}</span></h3>${rows.map(line).join('')}`;
  }).join('') : ps.map(line).join('')) || '<p class="empty">No party is out now</p>');
}

// ------------------------------------------------------------------ your favourites
function spark(curve, lvl, job) {
  const L = (curve || []).slice(-26);
  if (L.length < 2) return '<svg viewBox="0 0 96 38"></svg>';
  const pts = [...L.map((p) => p[1]), lvl], lo = Math.min(...pts), hi = Math.max(...pts, lo + 1);
  const X = (k) => 3 + k / (pts.length - 1) * 88, Y = (v) => 33 - (v - lo) / (hi - lo) * 20;
  return `<svg viewBox="0 0 96 38"><title>Level ${lo} to ${hi} on ${esc(job)}</title><path d="M${pts.map((v, k) => `${X(k).toFixed(1)} ${Y(v).toFixed(1)}`).join('L')}"/><circle cx="91" cy="${Y(lvl).toFixed(1)}" r="3.4"/><text x="0" y="9">${lo} → ${hi}</text></svg>`;
}
function drawFavs() {
  const bots = new Map(W.world.bots.map((b) => [String(b.id), b]));
  put($('#bw-favs'), favList().filter((i) => bots.has(i)).map((i) => {
    const p = W.all.get(i), b = p || bots.get(i), g = p && W.groupOf(i), life = W.side?.favs?.[b.name] || {};
    const doing = !p ? (b.last_seen ? `Offline, last seen ${b.last_seen}` : 'Offline now') : g && g.type !== 'town' ? `${g.ids.length > 1 ? `${title(g, W.all)}: ` : ''}${W.statusOf(g)[0]}` : 'In town';
    const today = [life.up ? `<em>+${life.up} level${life.up > 1 ? 's' : ''}</em> while you were away` : '', life.ko ? `${few(life.ko, 'knockout')} today` : '', life.quests ? `${few(life.quests, 'quest')} today` : ''].filter(Boolean).join(', ');
    return `<div class="bw-fav ${p ? '' : 'off'}"><img src="${jobPic(b.job)}" alt="${esc(b.job)}"><div class="n"><b>${esc(b.name)}</b> <span>Lv ${b.lvl} ${esc(b.job)} &middot; ${p ? areaHtml(b) : 'offline'}</span><p>${esc(doing)}</p><p>${today || 'A quiet day so far'}</p></div>`
      + `${spark(life.curve, b.lvl, b.job)}${star(i, 'in')}<button type="button" class="bw-go ${p && W.scene?.ids.includes(i) ? 'on' : ''}" data-watch="${i}" ${p ? '' : 'disabled'}>Watch</button></div>`;
  }).join('') || '<p class="bw-tip">Click the star of any bot, under the camera, in the List or on the NMs tab under "Your team", to follow its life here.</p>');
}

// ------------------------------------------------------------------ the stories
const SKULL = '<svg class="bw-sk" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4c-4.400 0-7.300 2.900-7.300 6.800 0 2.300 1 4 2.600 5V20h9.400v-4.200c1.600-1 2.600-2.700 2.600-5C19.300 6.900 16.400 4 12 4z"/><circle cx="9.200" cy="11.300" r="1.500"/><circle cx="14.800" cy="11.300" r="1.500"/><path d="M10.500 20v-2M13.500 20v-2"/></svg>';
let newest = null;
function drawNews() {
  const rows = storyLines(W.side?.news || []);
  const b = (n) => `<b>${esc(n)}</b>`;
  put($('#bw-news'), rows.map((x) => {
    const n = x.names, who = n.length === 1 ? b(n[0]) : n.length === 2 ? `${b(n[0])} and ${b(n[1])}` : `${b(n[0])} and ${n.length - 1} others`;
    const bot = byName().get(n[0]), live = bot?.online;
    return `<button type="button" class="bw-nw ${x.big ? 'big' : x.zone ? 'ko' : x.small ? 'small' : ''} ${newest != null && x.t > newest ? 'new' : ''}" data-watch="${live ? bot.id : ''}" title="${live ? 'Watch this bot' : 'This bot is offline now'}">`
      + `${x.zone ? SKULL : bot ? `<img src="${jobPic(bot.job)}" alt="">` : '<i></i>'}<span>${who} ${x.zone ? `${n.length > 1 ? 'were' : 'was'} knocked out in ${esc(x.zone)}` : esc(x.text)}</span><time title="${esc(new Date(x.t * 1000).toLocaleString())}">${W.world.now - x.t > 64800 ? day(x.t) : clock(x.t)}</time></button>`;
  }).join('') || '<p class="empty">No stories yet</p>');
  if (rows.length) newest = rows[0].t;
}

// ------------------------------------------------------------------ today's boards
function drawBoards() {
  const B = W.side?.boards;
  if (!B) return;
  $('#bw-boards-when').textContent = !B.to ? '' : W.world.now - B.to < 5400 ? 'last 24 hours' : `24 hours up to ${day(B.to)}, ${clock(B.to)}`;
  const { top, at75 } = race(W.world.bots), most = B.dead[0]?.[1] || 1, shells = linkshells(W.world.bots, B);
  put($('#bw-boards'), `<div class="bw-bd"><h3>Most dangerous areas (${few(B.deaths, 'knockout')})</h3>${B.dead.map(([z, n]) => `<div class="bw-rw"><span>${esc(z)}</span><span class="bar"><i class="red" style="width:${n / most * 62}%"></i>${n}</span></div>`).join('') || '<p class="empty">No knockouts</p>'}</div>`
    + `<div class="bw-bd"><h3>${at75 > 1 ? `Highest levels (${at75} at 75)` : 'Race to level 75'}</h3>${top.map((b) => `<div class="bw-rw"><span><img src="${jobPic(b.job)}" alt="">${esc(b.name)}</span><span class="bar"><i style="width:${Math.max(4, b.lvl / 75 * 62)}%"></i>${b.lvl}</span></div>`).join('')}</div>`
    + (shells.length ? `<div class="bw-bd wide"><table><thead><tr><th>Linkshell</th><th>Online</th><th>Average level</th><th>Levels gained</th><th>Knockouts</th></tr></thead><tbody>${shells.map((r) => `<tr><td>${esc(r.name.replace(/([a-z])([A-Z])/g, '$1 $2'))}</td><td>${r.online}</td><td>${r.avg ?? '-'}</td><td>${r.gain ? `+${r.gain}` : '-'}</td><td>${r.ko || '-'}</td></tr>`).join('')}</tbody></table></div>` : ''));
}

// ------------------------------------------------------------------ while you were away
let closed = null;
try { closed = Number(localStorage.getItem(AWAY_KEY)) || null; } catch { /* storage blocked: it shows again next time */ }
function drawAway() {
  const a = W.side?.away, el = $('#bw-away');
  el.hidden = !a || a.back === closed || W.world.now - a.back > 43200;
  if (el.hidden) return;
  put(el, `<p><b>While you were away:</b> ${few(fmt(a.n), 'bot')} gained ${fmt(a.lv)} levels.</p><div class="ups">${a.top.map((r) => { const b = byName().get(r.n); return `<button type="button" class="bw-up" data-watch="${b?.online ? b.id : ''}" title="${b?.online ? 'Watch this bot' : 'Offline now'}"><img src="${jobPic(r.j)}" alt="">${esc(r.n)} <em>${r.a} → ${r.b}</em></button>`; }).join('')}</div><button type="button" class="x" data-away aria-label="Close" title="Close">×</button>`);
}

// ------------------------------------------------------------------ fishing and crafting
const shownFishers = new Map(); // kept by bot, so that the water never starts again
const WATER = '<svg viewBox="0 0 120 44" aria-hidden="true"><path class="rod" d="M4 30L34 6"/><path class="ln" d="M34 6Q58 4 74 27"/><path class="wave" d="M0 32q7.500-5 15 0t15 0 15 0 15 0 15 0 15 0 15 0 15 0 15 0 15 0V44H0z"/><g class="bob"><circle cx="74" cy="28" r="4"/><path d="M70.100 28.500a4 4 0 0 0 7.800 0z"/></g></svg>';
const pic = (i, cls = '') => (itemPic(i) ? `<img src="${itemPic(i)}" alt="${esc(itemName(i))}" title="${esc(itemName(i))}" class="${cls}">` : '');
function drawWork() {
  const box = $('#bw-fishers'), work = W.side?.work || { fish: {}, crafts: [], caught: 0, made: 0 };
  const rows = [...W.all.values()].filter((p) => p.kind === 'fish').sort((a, b) => a.area.localeCompare(b.area) || (a.id < b.id ? -1 : 1));
  for (const [id, el] of shownFishers) if (!rows.some((p) => p.id === id)) { el.remove(); shownFishers.delete(id); }
  for (const p of rows) {
    let el = shownFishers.get(p.id);
    if (!el) {
      el = document.createElement('button');
      el.type = 'button';
      el.className = 'bw-fisher';
      el.dataset.watch = p.id;
      el.title = 'Watch this bot';
      el.innerHTML = `<img src="${jobPic(p.job)}" alt="${esc(p.job)}"><span class="w"><b>${esc(p.name)}</b><small></small></span><span class="water" style="--d:${-(Number(p.id) % 30) / 10}s">${WATER}</span><span class="got"><em></em><small></small></span><span class="bag"></span>`;
      shownFishers.set(p.id, el);
    }
    el.querySelector(':scope > img').src = jobPic(p.job);
    box.append(el);
    put(el.querySelector('.w small'), areaHtml(p));
    const n = p.work?.caught ?? Number(/\((\d+) caught/.exec(p.doing || '')?.[1] || 0);
    let bag = (work.fish[p.id] || []).filter(([, , c]) => c <= n).slice(0, n);
    if (!bag.length && n && p.work?.item) bag = [[0, p.work.item, n]];
    put(el.querySelector('.got em'), esc(bag.length ? itemName(bag[0][1]) : 'Waiting for a bite'));
    put(el.querySelector('.got small'), [n ? `${n} caught` : '', p.work?.skill != null ? `skill ${p.work.skill}` : ''].filter(Boolean).join(', '));
    put(el.querySelector('.bag'), bag.slice(0, 5).map(([, i]) => pic(i)).join(''));
  }
  $('#bw-no-fish').hidden = rows.length > 0;
  const t = W.world.now;
  put($('#bw-crafters'), craftRows(W.all, work.crafts).map((c) => {
    const p = W.all.get(String(c.id)), what = /\(([^,)]+)(?:, ([^)]+))?\)/.exec(c.doing || '') || []; // ("crafting (bonecraft, Beetle Mask)")
    const craft = c.craft || Math.max(0, CRAFTS.indexOf(what[1])), many = c.parts.length > 3 ? 2 : 3;
    const end = !c.now ? (t - c.last > 64800 ? day(c.last) : clock(c.last)) : `<em>Now</em>${c.left == null ? '' : c.left ? `${c.left} to go` : 'last one'}`;
    return `<button type="button" class="bw-craft ${c.now ? 'now' : ''} ${c.made && t - c.last < 8 ? 'fresh' : ''}" data-watch="${p ? c.id : ''}" title="${p ? 'Watch this bot' : 'This bot is offline now'}">`
      + `${craft ? `<img src="crafts/${CRAFTS[craft]}.png" alt="${CRAFTS[craft]}" title="${CRAFTS[craft]}">` : '<i></i>'}<span class="w"><b>${esc(c.n)}</b><small>${c.now ? areaHtml(p) : c.zone ? areaHtml({ zone: c.zone, area: '' }) : ''}</small></span>`
      + `<span class="mix">${pic(c.crystal, 'cr')}${c.parts.slice(0, many).map(([i, n]) => `<span class="it">${pic(i)}${n > 1 ? `<i>${n}</i>` : ''}</span>`).join('')}${c.parts.length > many ? `<small>+${c.parts.length - many}</small>` : ''}`
      + `<svg class="ar" viewBox="0 0 20 12" aria-hidden="true"><path d="M1 6h16M12 1.500L17 6l-5 4.500"/></svg></span><span class="made">${pic(c.item)}</span>`
      + `<span class="w what"><b>${esc(c.item ? itemName(c.item) : what[2] || 'Crafting')}</b> ${c.made > 1 || (c.now && c.made) ? `<u>x${c.made}</u>` : c.now ? '<u class="none">none yet</u>' : ''}<small>${c.craft ? `skill ${c.skill}, recipe ${c.need}` : esc(CRAFTS[craft])}</small></span><time>${end}</time></button>`;
  }).join('')
    || `<p class="empty">${W.world.live.ok && W.world.live.basic ? 'This server is too old to say what its bots make' : 'Nothing made yet: it is written down from now on'}</p>`);
  const crafting = [...W.all.values()].filter((p) => p.kind === 'craft').length;
  $('#bw-work-hint').textContent = `${rows.length} fishing and ${crafting} crafting now${work.caught || work.made ? `; ${fmt(work.caught)} caught and ${fmt(work.made)} made in the last 24 hours` : ''}`;
}
// a catch: the fish jumps out of the water
export function landed(e) {
  const el = shownFishers.get(e.id), src = itemPic(e.item);
  if (!el || !src || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const im = document.createElement('img');
  im.src = src;
  im.className = 'jump';
  im.alt = '';
  el.querySelector('.water').append(im);
  setTimeout(() => im.remove(), 1500);
  el.classList.remove('hit');
  void el.offsetWidth;
  el.classList.add('hit');
}

export function drawSide() {
  if (!W.world) return;
  drawNums();
  drawParties();
  drawFavs();
  drawNews();
  drawBoards();
  drawAway();
  drawWork();
}

export function setupSide({ openBot }) {
  $('#bw').addEventListener('click', (e) => {
    const q = (s) => e.target.closest(s);
    let b;
    if ((b = q('[data-parties]'))) groupParties(b.dataset.parties === 'area');
    else if ((b = q('[data-open]'))) openBot(Number(b.dataset.open));
    else if (q('[data-away]')) {
      closed = W.side.away.back;
      try { localStorage.setItem(AWAY_KEY, String(closed)); } catch { /* storage blocked: until the page closes */ }
      drawAway();
    } else if ((b = q('.bw-party'))) {
      const g = W.groups.find((x) => x.key === b.dataset.key);
      if (g) watchGroup(g);
    } else if ((b = q('[data-watch]')) && !q('#bw-stage') && b.dataset.watch) watchBot(b.dataset.watch);
  });
}
