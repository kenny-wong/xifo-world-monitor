// The Bots tab's Watch view (2.135.0, user 2027-01-01: "suggest any change on the Bots tab to make it more interesting to
// watch", then "build all"): a camera on the game's area map that goes to the liveliest place by itself, and the panels
// round it (bots-side.js, bots-map.js). What to show and the words: bots-core.js. Asks /api/bots/stage for the area it
// shows and /api/bots/side for the rest, with each answer of /api/world (every 5 s).
import { Foes, SCENE_S, YOU, arrange, cameraFor, changes, choose, hull, levels, makeGroups, nameOf, people, score, status, title } from './bots-core.js';
import { drawWorld, fly, popOnWorld, setupMap, travel } from './bots-map.js';
import { setupMenu } from './bots-menu.js';
import { areaOf, drawMembers, drawSide, landed, setupSide } from './bots-side.js';
import { favList, isFav } from './favs.js';
import { jobPic, loadJobPics } from './job-pics.js';
import { lang } from './lang.js';
import { $, esc } from './me-format.js';

const EVERY_S = 5; // the world is read this often: a bot glides from one spot to the next in that time
const SAID_S = 7;
const calm = matchMedia('(prefers-reduced-motion: reduce)');
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const now = () => performance.now() / 1000;
const STANDS_BACK = { WHM: '#fff6c9', BLM: '#b58cff', RDM: '#ff8f9c', SMN: '#8fd8ff', BRD: '#ffd98a', RNG: '#e8e2d0', COR: '#ffb45e', SCH: '#9fd0ff' }; // (the rest step in and hit)

// what the panels draw from: everyone out now, the groups, the newest events, the side answer
export const W = {
  world: null, side: null, all: new Map(), groups: [], events: [], foes: new Foes(), scene: null,
  foeOf: (g) => (g ? W.foes.of(g.key) : null),
  eventsOf: (g, s = 18) => W.events.filter((e) => now() - e.at < s && g.ids.includes(e.id)),
  statusOf: (g) => status(g, W.all, { foe: W.foeOf(g), events: W.eventsOf(g), item: (i) => itemName(i) }),
  groupOf: (id) => W.groups.find((g) => g.ids.includes(String(id))),
};
export function itemName(i) {
  const n = W.side?.work?.items?.[i];
  return i === 65535 ? 'gil' : (n && (lang() === 'ja' && n.ja ? n.ja : n.en)) || 'something';
}
export const itemPic = (i) => (i && i < 65535 ? `/api/item/icon?id=${i}` : '');

// ------------------------------------------------------------------ the camera
let stay = false, sceneAt = 0, one = null; // one: the bot picked in a town, which the camera follows
const seen = {};
const cam = { s: 2.4, x: 256, y: 256, key: null };
const scored = () => W.groups.map((g) => {
  const events = W.eventsOf(g);
  const said = (W.world?.says || []).some((s) => g.ids.includes(String(s.id)) && W.world.now - s.t < 12);
  return { g, s: score(g, { foe: W.foeOf(g), events, fav: g.ids.some(isFav), said }), urgent: events.some((e) => (e.type === 'ko' || e.type === 'up') && now() - e.at < 7) };
});
const shown = () => W.groups.find((g) => g.key === W.scene?.key) || null;

function setStay(v) {
  stay = v;
  $('#bw-stay').classList.toggle('on', v);
  $('#bw-stay').textContent = v ? 'Staying here' : 'Stay here';
  camSays(v ? 'stays on this one' : 'picks the next scene by itself');
}
const camSays = (text) => { $('#bw-cam').textContent = text; };

function show(g, { pinned = null, bot = null } = {}) {
  if (W.scene) seen[W.scene.key] = now();
  W.scene = { key: g.key, ids: g.ids.slice(), zone: g.zone };
  sceneAt = now();
  one = bot;
  if (pinned != null) setStay(pinned);
  askStage();
  drawCap();
  drawMembers(g, one);
  drawSide();
  drawWorld(g.zone);
}
// the camera on one bot, from any list of the page
export function watchBot(id) {
  const g = W.groupOf(id);
  if (g) show(g, { pinned: true, bot: g.type === 'town' ? String(id) : null });
  return !!g;
}
export function watchGroup(g) { show(g, { pinned: true }); }

function nextScene(force) {
  const live = shown();
  if (stay && !force) {
    if (live || (W.scene && W.scene.lost && now() - W.scene.lost < 20)) return;
    if (W.scene && !W.scene.lost) {
      const id = one || W.scene.ids[0]; // (the group changed: its leader is in another one now)
      const g = W.groupOf(id);
      if (g) return show(g, { bot: g.type === 'town' ? id : null });
      W.scene.lost = now();
      return;
    }
    setStay(false);
  }
  const g = choose({ rows: scored(), live, age: now() - sceneAt, t: now(), seen, force });
  if (g) show(g);
}

// ------------------------------------------------------------------ the area's map and everyone's spot on it
let stage = null; // the newest /api/bots/stage answer
let asking = 0;
const spots = new Map(); // id -> { map, a: [x, y] before, b: [x, y] now, at }
async function askStage() {
  const zone = W.scene?.zone, turn = ++asking;
  if (zone == null) return;
  let s;
  try {
    const res = await fetch(`/api/bots/stage?zone=${zone}`);
    if (!res.ok) return;
    s = await res.json();
  } catch { return; }
  if (turn !== asking || zone !== W.scene?.zone) return;
  const fresh = stage?.zone !== zone;
  stage = s;
  if (fresh) spots.clear();
  const rows = [...s.bots.map((b) => ({ ...b, id: String(b.id) })), ...s.players.map((p) => ({ ...p, id: YOU + p.name }))];
  // (no map of this area, or no game client: where they stand to each other, on plain paper)
  const bare = rows.filter((r) => !r.c && r.x != null);
  const mid = (k) => bare.reduce((a, r) => a + r[k], 0) / (bare.length || 1);
  const cx = mid('x'), cz = mid('z');
  const here = new Set();
  for (const r of rows) {
    const b = r.c || (r.x != null && !s.maps.length ? [clamp(256 + (r.x - cx) * 0.8, 20, 492), clamp(256 - (r.z - cz) * 0.8, 20, 492)] : null);
    if (!b) continue;
    here.add(r.id);
    const old = spots.get(r.id), map = r.map ?? 0;
    const near = old && old.map === map && Math.hypot(old.b[0] - b[0], old.b[1] - b[1]) < 60;
    spots.set(r.id, { map, a: near ? at(old) : b, b, at: now() });
  }
  for (const id of spots.keys()) if (!here.has(id)) spots.delete(id);
  pickFloor();
  drawCap();
}
const at = (s) => {
  const f = clamp((now() - s.at) / EVERY_S, 0, 1);
  return [s.a[0] + (s.b[0] - s.a[0]) * f, s.a[1] + (s.b[1] - s.a[1]) * f];
};
function pickFloor() {
  const votes = {};
  for (const id of one ? [one] : W.scene.ids) if (spots.has(id)) votes[spots.get(id).map] = (votes[spots.get(id).map] || 0) + 1;
  const map = Number(Object.keys(votes).sort((a, b) => votes[b] - votes[a])[0] ?? stage.maps[0]?.map ?? 0);
  const key = `${stage.zone}/${map}`;
  if (key === cam.key) return;
  const first = cam.key == null;
  cam.key = key;
  cam.map = map;
  const m = stage.maps.find((x) => x.map === map) || null;
  cam.label = m && stage.maps.length > 1 ? `map ${m.label || stage.maps.indexOf(m) + 1}` : '';
  $('#bw-veil').classList.add('on');
  setTimeout(() => {
    if (cam.key !== key) return;
    clearStage();
    const url = m ? `/api/map?file=${m.file}&v=${encodeURIComponent(stage.map_v)}` : '';
    const img = $('#bw-pic-img');
    for (const el of [img, $('#bw-loc-img')]) el.hidden = !m;
    const off = () => { if (cam.key === key) $('#bw-veil').classList.remove('on'); };
    cam.shown = key;
    const c = target();
    Object.assign(cam, c, { s: c.s * 0.72 });
    if (!m) return off();
    img.src = url;
    $('#bw-loc-img').src = `${url}&size=512`;
    img.decode().then(off, off);
  }, first ? 0 : 280);
}

// ------------------------------------------------------------------ the stage
const toks = new Map();
let size = [1000, 800], foeEl = null, struck = 0, foeHitAt = 0;
const hits = {};
function clearStage() {
  $('#bw-tokens').replaceChildren();
  $('#bw-fx').replaceChildren();
  toks.clear();
  foeEl = null;
}
const stageSize = () => {
  const s = $('#bw-stage');
  if (s.clientWidth) size = [s.clientWidth, s.clientHeight];
  return size;
};
// the boxes of the signs over the picture (measured once a second: nobody stands behind them)
let signBoxes = [], signsAt = 0;
function signs(w, h) {
  if (now() - signsAt < 1) return signBoxes;
  signsAt = now();
  const s = $('#bw-stage').getBoundingClientRect();
  signBoxes = ['#bw-cap', '#bw-loc', '#bw-ctl .bw-pill', '#bw-ctl .bw-ctl'].map((q) => $(q)).filter((e) => e?.offsetWidth).map((e) => {
    const r = e.getBoundingClientRect();
    return { x: r.left - s.left + r.width / 2, y: r.top - s.top + r.height / 2, w: r.width + 16, h: r.height + 16 };
  });
  return signBoxes;
}
const onFloor = (id) => spots.get(id)?.map === cam.map;
function target() {
  const [w, h] = stageSize();
  const ids = (one ? [one] : W.scene.ids).filter((i) => spots.has(i) && onFloor(i));
  return ids.length ? cameraFor(ids.map((i) => at(spots.get(i))), w, h) : { s: Math.max(cam.s, Math.max(w, h) / 512), x: cam.x, y: cam.y };
}
function drawStage(dt) {
  if (!W.scene || !stage || cam.shown !== cam.key || `${W.scene.zone}/${cam.map}` !== cam.key) return;
  const [w, h] = stageSize();
  const c = target(), e = 1 - Math.exp(-dt * 1.5);
  cam.s = Math.max(cam.s + (c.s - cam.s) * e, Math.max(w, h) / 512);
  cam.x += (c.x - cam.x) * e;
  cam.y += (c.y - cam.y) * e;
  const cx = clamp(cam.x, w / 2 / cam.s, 512 - w / 2 / cam.s), cy = clamp(cam.y, h / 2 / cam.s, 512 - h / 2 / cam.s);
  const ox = w / 2 - cx * cam.s, oy = h / 2 - cy * cam.s;
  $('#bw-pic').style.transform = `translate(${ox}px,${oy}px) scale(${cam.s})`;
  const g = shown(), few = W.scene.ids.length <= 8;
  const P = [];
  for (const [id, s] of spots) {
    const r = W.all.get(id);
    if (!r || s.map !== cam.map) continue;
    const c0 = at(s), focus = W.scene.ids.includes(id) && (few || one === id);
    P.push({ id, r, c: c0, focus, tx: ox + c0[0] * cam.s, ty: oy + c0[1] * cam.s, w: focus ? 104 : 32, h: focus ? 84 : 32 });
  }
  const foe = one ? null : W.foeOf(g), ring = P.filter((q) => q.focus);
  let fq = null;
  if (foe && ring.length) {
    const mid = (k) => ring.reduce((a, q) => a + q[k], 0) / ring.length;
    fq = { heavy: true, tx: mid('tx'), ty: mid('ty') - 4, w: 184, h: 204 };
  }
  const boxes = fq ? [...P, fq] : P;
  for (const q of boxes) {
    const a = ((Number(q.id) || 7) % 97) * 2.4;
    q.x = q.tx + Math.cos(a) * 2;
    q.y = q.ty + Math.sin(a) * 2;
  }
  arrange(boxes, signs(w, h), w, h);
  const box = $('#bw-tokens'), live = new Set();
  for (const q of P) {
    live.add(q.id);
    let k = toks.get(q.id);
    if (!k) {
      const el = document.createElement('div');
      el.innerHTML = `<div class="bw-d"><img src="${jobPic(q.r.job)}" alt=""></div><div class="bw-t">${esc(nameOf(q.r))} <small></small></div>`;
      el.dataset.watch = q.id;
      el.style.setProperty('--dl', `${-((Number(q.id) || 0) % 11) / 10}s`);
      box.append(el);
      k = { el, dx: q.x - q.tx, dy: q.y - q.ty };
      toks.set(q.id, k);
    }
    const m = 1 - Math.exp(-dt * 5), hp = q.r.hpp ?? 100;
    k.dx += (q.x - q.tx - k.dx) * m;
    k.dy += (q.y - q.ty - k.dy) * m;
    k.x = q.tx + k.dx;
    k.y = q.ty + k.dy;
    const cls = `bw-tok${q.focus ? '' : ' far'}${hp <= 0 ? ' ko' : q.r.fight ? ' fight' : ''}${isFav(q.id) ? ' fav' : ''}${q.r.you ? ' you' : ''}`;
    if (k.cls !== cls) k.el.className = k.cls = cls;
    k.el.style.transform = `translate(${k.x.toFixed(1)}px,${k.y.toFixed(1)}px)`;
    if (k.hp !== hp) {
      k.hp = hp;
      k.el.style.setProperty('--hp', hp);
      k.el.style.setProperty('--c', hp < 35 ? '#f0524c' : hp < 65 ? '#efb13f' : '#3fd08a');
    }
    if (k.lv !== q.r.lvl) {
      k.lv = q.r.lvl;
      k.el.querySelector('small').textContent = `Lv ${q.r.lvl}`;
    }
  }
  for (const [id, k] of toks) if (!live.has(id)) { k.el.remove(); toks.delete(id); }
  drawFoe(fq, fq && foe, ring);
  // a party holds together: a soft patch under its members
  const fp = ring.map((q) => [toks.get(q.id).x, toks.get(q.id).y]);
  $('#bw-links').innerHTML = fp.length > 1 ? `<path d="M${hull(fp).map((p) => p.map((v) => v.toFixed(1)).join(' ')).join('L')}Z"/>` : '';
  const v = [cx - w / 2 / cam.s, cy - h / 2 / cam.s, w / cam.s, h / cam.s].map((n) => n.toFixed(1));
  const rect = (cls) => `<rect x="${v[0]}" y="${v[1]}" width="${v[2]}" height="${v[3]}" class="${cls}"/>`;
  $('#bw-loc-svg').innerHTML = rect('edge') + rect('view') + P.map((q) => `<circle cx="${q.c[0].toFixed(0)}" cy="${q.c[1].toFixed(0)}" r="11" class="${q.r.hpp <= 0 ? 'ko' : q.r.fight ? 'fight' : ''}"/>`).join('');
  $('#bw-time').style.width = stay ? '0' : `${clamp((now() - sceneAt) / SCENE_S, 0, 1) * 100}%`;
  for (const s of document.querySelectorAll('#bw-fx .bw-say')) { // (a bubble stays with the one who said it)
    const k = toks.get(s.dataset.of);
    if (k) s.style.transform = `translate(${k.x.toFixed(1)}px,${k.y.toFixed(1)}px)`;
    else s.remove();
  }
}

// ------------------------------------------------------------------ the monster
function drawFoe(q, f, others) {
  if (!f) {
    foeEl?.remove();
    foeEl = null;
    return;
  }
  if (!foeEl?.isConnected || foeEl.of !== f.id) {
    foeEl?.remove();
    foeEl = document.createElement('div');
    foeEl.of = f.id;
    foeEl.className = 'bw-foe-tok';
    foeEl.innerHTML = `<div class="bw-shade"></div><div class="bw-body">${f.pic ? `<img src="${esc(f.pic)}" alt="">` : ''}</div>`
      + `<div class="bw-plate"><b>${esc(f.name)}</b> <span>Lv ${f.lvl}</span><div class="bw-hp"><i style="width:${f.hpp}%"></i></div><small>${esc(f.tough)}</small></div>`;
    $('#bw-tokens').append(foeEl);
    Object.assign(foeEl, { x: q.x, y: q.y });
    for (const k in hits) delete hits[k];
  }
  foeEl.x += (q.x - foeEl.x) * 0.12;
  foeEl.y += (q.y - foeEl.y) * 0.12;
  foeEl.style.transform = `translate(${foeEl.x.toFixed(1)}px,${foeEl.y.toFixed(1)}px)`;
  if (foeEl.hp !== f.hpp) {
    foeEl.hp = f.hpp;
    foeEl.querySelector('.bw-hp i').style.width = `${f.hpp}%`;
  }
  foeEl.classList.toggle('down', f.down);
  if (calm.matches || f.down) return;
  const t = now();
  for (const o of others) { // each bot hits in its own rhythm
    if (!o.r.fight || o.r.hpp <= 0) continue;
    hits[o.id] ??= t - ((Number(o.id) || 0) % 23) / 10;
    if (t - hits[o.id] < 2.3) continue;
    hits[o.id] = t;
    const k = toks.get(o.id);
    const dx = foeEl.x - k.x, dy = foeEl.y - k.y, d = Math.hypot(dx, dy) || 1, far = STANDS_BACK[o.r.job];
    if (far) {
      const b = document.createElement('i');
      b.className = 'bw-bolt';
      b.style.setProperty('--b', far);
      $('#bw-fx').append(b);
      b.animate([{ transform: `translate(${k.x}px,${k.y}px) scale(.5)` }, { transform: `translate(${foeEl.x}px,${foeEl.y}px) scale(1.25)` }], { duration: 420, easing: 'ease-in' })
        .onfinish = () => { b.remove(); foeHurt(far, false); };
    } else {
      const m = Math.min(34, d * 0.3);
      k.el.querySelector('.bw-d').animate([{ transform: 'none' }, { transform: `translate(${dx / d * -5}px,${dy / d * -5}px)`, offset: 0.25 },
        { transform: `translate(${dx / d * m}px,${dy / d * m}px) scale(1.08)`, offset: 0.5 }, { transform: 'none' }], { duration: 480, easing: 'ease-out' });
      setTimeout(() => foeHurt('#fff', true), 230);
    }
  }
  if (t - foeHitAt > 2.8) { // and the monster hits back, at the one that is hurt most
    foeHitAt = t;
    const o = others.filter((x) => x.r.fight && x.r.hpp > 0).sort((a, b) => a.r.hpp - b.r.hpp)[0], k = o && toks.get(o.id);
    if (!k) return;
    const dx = k.x - foeEl.x, dy = k.y - foeEl.y, d = Math.hypot(dx, dy) || 1;
    foeEl.querySelector('.bw-body').animate([{ transform: 'none' }, { transform: `translate(${dx / d * 30}px,${dy / d * 30}px) scale(1.06)`, offset: 0.4 }, { transform: 'none' }], { duration: 560, easing: 'ease-out' });
    setTimeout(() => k.el.querySelector('.bw-d')?.animate([{ filter: 'brightness(2.4)' }, { filter: 'none' }], { duration: 300 }), 240);
  }
}
function foeHurt(color, slash) {
  const im = foeEl?.querySelector('.bw-body img');
  if (!foeEl) return;
  im?.animate([{ filter: 'brightness(2.2)', transform: 'translateX(4px)' }, { filter: 'none', transform: 'none' }], { duration: 260 });
  const s = document.createElement('i');
  s.className = slash ? 'bw-slash' : 'bw-burst';
  s.style.setProperty('--b', color);
  struck += 1;
  s.style.left = `${foeEl.x + (struck * 37 % 50) - 25}px`;
  s.style.top = `${foeEl.y + (struck * 23 % 40) - 24}px`;
  s.style.rotate = `${struck * 67 % 180}deg`;
  $('#bw-fx').append(s);
  setTimeout(() => s.remove(), 420);
}

// ------------------------------------------------------------------ what pops up on the stage
function pop(id, cls, html) {
  const k = toks.get(id);
  if (!k) return;
  const el = document.createElement('div');
  el.className = `bw-pop ${cls}`;
  el.innerHTML = html;
  el.style.left = `${k.x}px`;
  el.style.top = `${k.y}px`;
  $('#bw-fx').append(el);
  setTimeout(() => el.remove(), 4600);
}
function popOnStage(e) {
  if (e.type === 'up') pop(e.id, 'up1', `LEVEL ${e.lvl}!`);
  else if (e.type === 'ko') pop(e.id, 'ko1', 'KNOCKED OUT');
  else if ((e.type === 'fish' || e.type === 'made') && e.item) {
    const pic = itemPic(e.item);
    pop(e.id, 'item1', `${pic ? `<img src="${pic}" alt="">` : ''} ${esc(itemName(e.item))}${e.type === 'made' && e.k > 1 ? ` x${e.k}` : ''}`);
  }
}
const heard = new Set();
let listening = false; // (the lines of before the page opened are not said again)
function speak(says) {
  for (const s of says) {
    const key = `${s.t}:${s.n}`;
    if (heard.has(key)) continue;
    heard.add(key);
    const id = String(s.id);
    if (!listening || W.world.now - s.t > 15 || !toks.has(id)) continue;
    $(`#bw-fx .bw-say[data-of="${id}"]`)?.remove();
    const el = document.createElement('div');
    el.className = `bw-say${s.ch === 1 ? ' shout' : s.ch === 4 ? ' party' : ''}`;
    el.dataset.of = id;
    el.innerHTML = `<span>${esc(s.text)}</span>`;
    $('#bw-fx').append(el);
    setTimeout(() => el.remove(), SAID_S * 1000);
  }
  listening = true;
  if (heard.size > 400) for (const k of [...heard].slice(0, 200)) heard.delete(k);
}

// ------------------------------------------------------------------ words on the stage
function drawCap() {
  const g = shown(), cap = $('#bw-cap');
  cap.hidden = !g;
  if (!g) return;
  const [text, cls] = W.statusOf(g);
  const fav = g.ids.find(isFav);
  const why = cls === 'bad' || cls === 'good' ? text : fav && g.type !== 'town' ? `Your favourite ${W.all.get(fav).name} is here` : g.type === 'you' ? 'You and your party' : text;
  const who = one && W.all.get(one);
  const lead = W.all.get(g.ids[0]);
  cap.innerHTML = `<h3>${esc(who ? nameOf(who) : title(g, W.all))}</h3><p>${esc(areaOf(lead))}${cam.label && stage?.zone === g.zone ? `, ${esc(cam.label)}` : ''}`
    + ` &middot; ${who ? `Lv ${who.lvl} ${esc(who.job)}` : `${levels(g)}${g.type === 'solo' ? ` ${esc(lead.job)}` : ''}`}</p><p class="why">${esc(who ? who.doing || 'In town' : why)}</p>`;
}
// nobody to show: why
function drawAsleep() {
  const el = $('#bw-sleep'), w = W.world;
  el.hidden = W.groups.length > 0;
  if (!el.hidden && w) {
    const [head, text] = w.server && !w.server.up ? ['The server is stopped', 'Press PLAY in the launcher, and the bots come back a little after you.']
      : w.live.asleep ? ['The bots are asleep', 'They log in when you log in to the game, and log out a minute after you leave.']
        : w.db_error ? ['Nothing to show', w.db_error] : w.live.ok ? ['Nobody is out yet', 'The bots log in one after another.'] : ['No live status', `${w.live.reason || ''}`];
    el.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.500A8.500 8.500 0 1 1 9.500 4a7 7 0 0 0 10.500 10.500z"/></svg><h3>${esc(head)}</h3><p>${esc(text)}</p>`;
  }
  for (const s of ['#bw-pic', '#bw-loc', '#bw-ctl', '#bw-members']) $(s).hidden = !el.hidden;
  if (!el.hidden) { clearStage(); W.scene = null; cam.key = cam.shown = null; stage = null; $('#bw-links').replaceChildren(); drawCap(); }
}

// ------------------------------------------------------------------ each answer of the world
let busy = false;
export async function takeWorld(world) {
  if (busy) return;
  busy = true;
  try {
    const res = await fetch(`/api/bots/side?favs=${favList().join(',')}`);
    if (res.ok) W.side = await res.json();
  } catch { /* the next answer tries again */ } finally { busy = false; }
  W.world = world;
  const before = W.all.size ? W.all : null;
  W.all = people(world);
  W.groups = makeGroups(W.all);
  W.foes.take(W.groups, W.all, world.kills, now());
  const events = changes(before, W.all).map((e) => ({ ...e, at: now() }));
  W.events = [...W.events.filter((e) => now() - e.at < 90), ...events];
  drawAsleep();
  if (W.groups.length) {
    const g = shown();
    if (g) W.scene.ids = g.ids.slice();
    const was = W.scene?.key;
    nextScene(false);
    if (W.scene?.key === was) askStage();
    drawCap();
    drawMembers(shown(), one);
  }
  drawSide();
  drawWorld(W.scene?.zone);
  for (const e of events) {
    if (e.type === 'move') travel(e.from, e.zone);
    else {
      popOnStage(e);
      if (e.type === 'fish') landed(e);
      else if (e.type !== 'made') popOnWorld(e);
    }
  }
  speak(world.says || []);
}
// the language or the stars changed
export function redraw() {
  if (!W.world) return;
  drawCap();
  drawMembers(shown(), one);
  drawSide();
  drawWorld(W.scene?.zone);
}

let last = 0;
function frame(ms) {
  requestAnimationFrame(frame);
  const dt = Math.min(0.25, (ms - last) / 1000);
  last = ms;
  if (!$('#bw').offsetParent) return; // (another tab, or the List)
  drawStage(dt);
  fly(dt);
}

export function setupWatch({ openBot }) {
  setupMap((region, zones) => {
    const g = scored().filter((r) => zones(r.g.zone) === region).sort((a, b) => b.s - a.s)[0]?.g;
    if (g) watchGroup(g);
  });
  setupSide({ openBot });
  setupMenu();
  $('#bw-stay').addEventListener('click', () => { setStay(!stay); if (!stay) sceneAt = now(); });
  $('#bw-next').addEventListener('click', () => { setStay(false); nextScene(true); });
  $('#bw-stage').addEventListener('click', (e) => {
    const t = e.target.closest('[data-watch]');
    if (t) watchBot(t.dataset.watch);
  });
  window.addEventListener('wm-favs', async () => {
    redraw();
    if (W.world) await takeWorld(W.world); // (a new favourite's life)
  });
  loadJobPics().then(() => { toks.forEach((k) => k.el.remove()); toks.clear(); redraw(); });
  requestAnimationFrame(frame);
}
