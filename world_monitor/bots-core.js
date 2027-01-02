// The Bots tab's Watch view without a page: who is with whom, what just happened, what they fight, what the camera shows
// next, and the words for it. No DOM (tests/test_world_monitor_bots_page.py). Drawn by bots-watch.js and bots-side.js.

export const YOU = 'you:'; // a real player's id here: "you:<name>"
export const SCENE_S = 17; // the camera moves on after this long
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
export const poss = (n) => (n.endsWith('s') ? `${n}'` : `${n}'s`);
export const few = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

// ------------------------------------------------------------------ who is out now
// The online bots and the real players as one list, each with an id of its own as text.
export function people(world) {
  const out = new Map();
  for (const b of world?.bots || []) if (b.online) out.set(String(b.id), { ...b, id: String(b.id) });
  for (const p of world?.players || []) {
    if (p.zone == null) continue;
    out.set(YOU + p.name, { hpp: 100, mpp: 100, ...p, id: YOU + p.name, you: true, kind: 'you', doing: '' });
  }
  return out;
}

// Bot parties, lone bots and towns: [{ key, type: 'party' | 'you' | 'solo' | 'town', lead, zone, ids }]. A party that is in
// two areas at once is two groups.
export function makeGroups(all) {
  const mine = new Set([...all.values()].filter((p) => p.you).map((p) => p.name));
  const leads = new Set([...all.values()].map((p) => p.leader).filter(Boolean));
  const groups = {};
  for (const p of all.values()) {
    if (p.zone == null) continue;
    const lead = p.leader || (leads.has(p.name) ? p.name : null);
    const type = lead ? (mine.has(lead) ? 'you' : 'party') : !p.you && (p.kind === 'town' || p.kind === 'idle' || p.kind === 'market') ? 'town' : 'solo';
    const key = type === 'town' ? `t${p.zone}` : lead ? `p${lead}/${p.zone}` : `s${p.id}`;
    (groups[key] ||= { key, type, lead, zone: p.zone, ids: [] }).ids.push(p.id);
  }
  return Object.values(groups).map((g) => {
    const rows = g.ids.map((i) => all.get(i));
    const party = g.type === 'party' || g.type === 'you';
    const low = rows.reduce((a, b) => ((b.hpp ?? 100) < (a.hpp ?? 100) ? b : a));
    const lvls = rows.map((r) => r.lvl || 0);
    const order = (r) => (r.name === g.lead ? 0 : r.you ? 1 : 2);
    return { ...g, type: party && rows.length === 1 ? 'solo' : g.type,
      ids: rows.slice().sort((a, b) => order(a) - order(b) || (a.id < b.id ? -1 : 1)).map((r) => r.id),
      fights: rows.filter((r) => r.fight).length, low: low.id, minHp: low.hpp ?? 100, lv: [Math.min(...lvls), Math.max(...lvls)] };
  });
}
// The parties under their areas: [{ name, rows }], your own area first, then A to Z; in an area your party, then the highest
// level. Nothing in it follows the fights, so no line moves while you read.
export function byArea(groups, nameOfArea) {
  const areas = new Map();
  for (const g of groups) {
    if (!areas.has(g.zone)) areas.set(g.zone, { name: nameOfArea(g), rows: [] });
    areas.get(g.zone).rows.push(g);
  }
  const you = (g) => (g.type === 'you' ? 0 : 1);
  for (const a of areas.values()) a.rows.sort((p, q) => you(p) - you(q) || q.lv[1] - p.lv[1] || (p.key < q.key ? -1 : 1));
  return [...areas.values()].sort((a, b) => you(a.rows[0]) - you(b.rows[0]) || a.name.localeCompare(b.name));
}
export const levels = (g) => (g.lv[0] === g.lv[1] ? `Lv ${g.lv[0]}` : `Lv ${g.lv[0]}-${g.lv[1]}`);
export const nameOf = (p) => (p.you ? `${p.name} (you)` : p.name);
export function title(g, all) {
  if (g.type === 'you') return 'Your party';
  if (g.type === 'party') return `${poss(g.lead)} party`;
  return g.type === 'town' ? `${few(g.ids.length, 'bot')} in town` : nameOf(all.get(g.ids[0]));
}

// ------------------------------------------------------------------ what happened between two answers
// [{ id, n, type: 'up' | 'ko' | 'move' | 'fish' | 'made', ... }]
export function changes(before, now) {
  const out = [];
  for (const [id, p] of now) {
    const q = before?.get(id);
    if (!q || p.you) continue;
    const ev = (type, more) => out.push({ id, n: p.name, zone: p.zone, type, ...more });
    if (p.job === q.job && p.lvl > q.lvl) ev('up', { lvl: p.lvl });
    if (p.hpp === 0 && q.hpp > 0) ev('ko');
    if (p.zone !== q.zone && p.zone != null && q.zone != null) ev('move', { from: q.zone });
    const since = (key) => { // (a new trip or a new craft counts from 0 again)
      const old = q.work?.[key], k = p.work?.[key];
      return k == null ? 0 : old == null || old > k ? k : k - old;
    };
    if (since('caught')) ev('fish', { item: p.work.item, k: since('caught') });
    if (since('made')) ev('made', { item: p.work.item, k: since('made') });
  }
  return out;
}

// Where a group or one of its bots stands, for the World map: { zone, map, x, y (on the area's 512 x 512 map), name, grid },
// or only zone and name when its spot is not known. rows: everyone in that area (/api/bots/stage), ids: whom to look for, the
// first one found counts.
export function spotOf({ zone, ids, name }, rows) {
  const row = ids.map((i) => rows.find((r) => String(r.id) === i && r.c)).find(Boolean);
  return row ? { zone, name, map: row.map ?? 0, x: row.c[0], y: row.c[1], grid: row.grid || '' } : { zone, name };
}

// The crafting list: everyone who crafts now first (now: true), also with nothing made yet or nothing written down about it,
// then what was finished. crafts: the program's rows, newest first
export function craftRows(all, crafts, most = 16) {
  const busy = [...all.values()].filter((p) => p.kind === 'craft'), used = new Set();
  const live = busy.map((p) => {
    const row = crafts.find((c) => String(c.id) === p.id && (!p.work?.item || c.item === p.work.item));
    used.add(row);
    return { t: 0, last: 0, parts: [], item: p.work?.item, doing: p.doing, ...row, id: p.id, n: p.name, now: true, made: p.work?.made ?? row?.made ?? 0, left: p.work?.left ?? null };
  });
  live.sort((a, b) => b.t - a.t || (a.id < b.id ? -1 : 1));
  return [...live, ...crafts.filter((c) => c.made && !used.has(c)).slice(0, Math.max(0, most - live.length))];
}

// ------------------------------------------------------------------ the monsters
// How a monster checks for the highest level of a party, about: by the level difference
export function toughness(level, mob) {
  if (!level || !mob) return '';
  const d = mob - level;
  if (d >= 5) return 'incredibly tough';
  if (d >= 3) return 'very tough';
  if (d >= 1) return 'tough';
  if (d === 0) return 'even match';
  return d >= -3 ? 'decent challenge' : 'easy prey';
}

// What each group fights, kept a moment after it is beaten, so that you see it fall. take(groups, all, kills, t) after
// each answer; of(key) -> { id, name, lvl, hpp, pic, tough, t, down } or null. t: seconds.
export const FALL_S = 9;
export class Foes {
  constructor() { this.now = new Map(); }

  take(groups, all, kills, t) {
    const dead = new Map((kills || []).map((k) => [k.id, k.t]));
    const next = new Map();
    for (const g of groups) {
      const count = new Map();
      for (const i of g.ids) {
        const mob = all.get(i).mob;
        if (mob) count.set(mob.id, { mob, n: (count.get(mob.id)?.n || 0) + 1 });
      }
      const top = [...count.values()].sort((a, b) => b.n - a.n)[0]?.mob;
      const old = this.now.get(g.key);
      if (g.type !== 'town' && top) next.set(g.key, { ...top, tough: toughness(g.lv[1], top.lvl), t, down: false });
      else if (old && !old.down && dead.has(old.id)) next.set(g.key, { ...old, hpp: 0, t, down: true });
      else if (old?.down && t - old.t < FALL_S) next.set(g.key, old);
    }
    this.now = next;
  }

  of(key) { return this.now.get(key) || null; }
}

// ------------------------------------------------------------------ the camera
// How much there is to see in a group. ctx: { foe, events: the group's own newest events, fav, said }
export function score(g, { foe = null, events = [], fav = false, said = false } = {}) {
  const has = (type) => events.some((e) => e.type === type);
  const out = g.type !== 'town';
  return g.fights * (g.type === 'solo' ? 4 : 3) + (out && g.minHp < 70 ? (70 - g.minHp) * 0.3 : 0) + (has('ko') ? 30 : 0) + (has('up') ? 26 : 0)
    + (foe ? (g.fights ? 20 : 6) : 0) + (has('fish') || has('made') ? 13 : 0) + (fav && out ? 12 : 0) + (said ? 7 : 0)
    + (g.type === 'you' ? 9 : 0) + (out ? g.ids.length * 0.4 : 1 + Math.min(g.ids.length, 30) * 0.2);
}

// What to show now: the group to go to, or null to stay. live: the group shown now (null when it is gone); rows: [{ g, s:
// its score, urgent }]; seen: { key: when it was last shown }.
export function choose({ rows, live, age, t, seen = {}, force = false }) {
  const rest = (r) => r.s - (seen[r.g.key] != null && t - seen[r.g.key] < 100 ? 22 : 0);
  const best = rows.filter((r) => r.g.key !== live?.key || !force).map((r) => ({ ...r, s: rest(r) })).sort((a, b) => b.s - a.s)[0];
  if (!best) return null;
  const now = rows.find((r) => r.g.key === live?.key);
  const go = force || !now || age > SCENE_S || (age > 7 && best.urgent && best.s > now.s + 10);
  return go && best.g.key !== live?.key ? best.g : null;
}

// What a group does, in a few words: [text, 'good' | 'bad' | 'hot' | ''].
export function status(g, all, { foe = null, events = [], item = (i) => `item ${i}` } = {}) {
  const e = events.findLast((x) => x.type === 'ko' || x.type === 'up');
  if (e) return e.type === 'ko' ? [`${e.n} was knocked out`, 'bad'] : [`${e.n} reached level ${e.lvl}`, 'good'];
  const low = all.get(g.low);
  if (g.type !== 'town' && g.minHp <= 0) return [`${low.name} is down`, 'bad'];
  if (foe?.down) return [`${foe.name} is beaten`, 'good'];
  if (g.fights && g.minHp < 40) return [`Hard fight${foe ? ` with ${foe.name}` : ''}: ${low.name} at ${g.minHp}% HP`, 'bad'];
  if (foe) return [`Fighting ${foe.name} Lv ${foe.lvl}`, 'hot'];
  const made = events.findLast((x) => x.type === 'made' || x.type === 'fish');
  if (made && made.item) return [`${made.type === 'fish' ? 'Caught' : 'Made'} ${made.k > 1 && made.type === 'made' ? `${made.k} ` : ''}${item(made.item)}`, 'good'];
  if (g.type === 'town') return ['Shopping and talking', ''];
  if (g.fights) return [g.ids.length > 1 ? `${g.fights} fighting` : 'Fighting', 'hot'];
  if (g.minHp < 75) return ['Resting', ''];
  const doing = all.get(g.ids[0]).doing || '';
  return [g.type === 'solo' ? doing && doing[0].toUpperCase() + doing.slice(1) : 'Between fights', ''];
}

// Where the camera stands so that every point is in the picture: { s: scale, x, y: the middle } of a 512 x 512 map in a
// W x H stage.
export function cameraFor(pts, W, H) {
  const min = Math.max(W, H) / 512;
  if (!pts.length) return { s: min, x: 256, y: 256 };
  const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const s = clamp(Math.min((W - 260) / (x1 - x0 + 8), (H - 330) / (y1 - y0 + 8)), min, min * 1.6);
  return { s, x: clamp((x0 + x1) / 2, W / 2 / s, 512 - W / 2 / s), y: clamp((y0 + y1) / 2 + 20 / s, H / 2 / s, 512 - H / 2 / s) };
}

// Side by side, not on top of each other: moves the boxes { x, y, w, h, heavy } apart (heavy ones less).
const gives = (b) => (b.heavy ? 0.15 : 1);
const near = (a, b) => Math.hypot((a.x - b.x) / ((a.w + b.w) / 2), (a.y - b.y) / ((a.h + b.h) / 2));
export function spread(boxes, turns = boxes.length > 40 ? 10 : 40) {
  for (let n = 0; n < turns; n++) {
    let moved = false;
    for (let a = 0; a < boxes.length; a++) {
      for (let b = a + 1; b < boxes.length; b++) {
        const A = boxes[a], B = boxes[b], w = (A.w + B.w) / 2, h = (A.h + B.h) / 2;
        const dx = (B.x - A.x) / w, dy = (B.y - A.y) / h;
        if (Math.abs(dx) >= 1 || Math.abs(dy) >= 1) continue;
        const d = Math.hypot(dx, dy) || 0.01;
        if (d >= 1) continue;
        const m = (1 - d) / d / 2, ka = gives(A), kb = gives(B);
        A.x -= dx * m * w * ka; A.y -= dy * m * h * ka;
        B.x += dx * m * w * kb; B.y += dy * m * h * kb;
        moved = true;
      }
    }
    if (!moved) break;
  }
  return boxes;
}

// The same with the stage's own signs in the way: `walls` are the boxes of the signs, and who the camera looks at (focus or
// heavy) also stays inside the W x H stage. A sign pushes them towards the middle, never into a corner.
export function arrange(boxes, walls, W, H) {
  const keep = () => {
    for (const b of boxes) {
      if (!b.focus && !b.heavy) continue;
      for (const s of walls) {
        const dx = W / 2 - s.x, dy = H / 2 - s.y, d = Math.hypot(dx, dy) || 1;
        for (let k = 0; k < 60 && near(b, s) < 1; k++) { b.x += (dx / d) * 6; b.y += (dy / d) * 6; }
      }
      b.x = clamp(b.x, Math.min(b.w / 2, W / 2), Math.max(W - b.w / 2, W / 2));
      b.y = clamp(b.y, Math.min(b.h / 2, H / 2), Math.max(H - b.h / 2, H / 2));
    }
  };
  spread(boxes);
  for (let n = 0; n < 4; n++) { keep(); spread(boxes, 6); }
  keep();
  return boxes;
}

// The outline round some points
export function hull(pts) {
  const p = pts.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  if (p.length < 3) return p;
  const half = (q) => {
    const o = [];
    for (const c of q) {
      while (o.length > 1 && (o.at(-1)[0] - o.at(-2)[0]) * (c[1] - o.at(-2)[1]) - (o.at(-1)[1] - o.at(-2)[1]) * (c[0] - o.at(-2)[0]) <= 0) o.pop();
      o.push(c);
    }
    o.pop();
    return o;
  };
  return [...half(p), ...half(p.reverse())];
}

// ------------------------------------------------------------------ the stories
const isBig = (s) => /limit break|made nation|unlocked [A-Z]{3}|its main job|Pankration|comet orb/.test(s) || Number(/^(?:hit|reached) level (\d+)/.exec(s)?.[1]) >= 50;
export const say = (s) => s.replace(/^got killed in/, 'was knocked out in').replace(/\(cap (\d+)\)/, '(can now reach level $1)').replace(/^hit level (\d+) on/, 'reached level $1 on')
  .replace(/^(finished the) (?:quest|mission) (a .* quest)$/, '$1 $2').replace('finished the a ', 'finished a ');
// The news, newest first ([{ t, n, text }]), easier to read: knockouts in one area within a few minutes are one line, and the
// lines that only repeat the one before are left out: [{ t, names, zone } or { t, names, text, big, small }].
export function storyLines(news, most = 40) {
  const out = [];
  for (const { t, n, text } of news) {
    if (/^started over as|^went back to|^switched to|while you were away/.test(text)) continue;
    const ko = /^got killed in (.+)$/.exec(text);
    const same = ko && out.find((x) => x.zone === ko[1] && x.from - t < 420);
    if (same) {
      if (!same.names.includes(n)) same.names.push(n);
      same.from = t;
    } else if (ko) out.push({ t, from: t, names: [n], zone: ko[1] });
    else out.push({ t, from: t, names: [n], text: say(text), big: isBig(text), small: /^finished/.test(text) });
  }
  return out.slice(0, most);
}

// ------------------------------------------------------------------ the boards
export function race(bots, most = 7) {
  const rows = bots.filter((b) => !b.retired).sort((a, b) => (b.lvl || 0) - (a.lvl || 0) || a.name.localeCompare(b.name));
  return { top: rows.slice(0, most), at75: rows.filter((b) => b.lvl >= 75).length };
}
// Each linkshell's online bots, their average level, and the day's levels gained and knockouts, the largest first
export function linkshells(bots, { gain = {}, ko = {} } = {}, most = 5) {
  const ls = {};
  for (const b of bots) {
    if (!b.ls) continue;
    const r = (ls[b.ls] ||= { name: b.ls, online: 0, lvls: 0, gain: 0, ko: 0 });
    if (b.online) { r.online += 1; r.lvls += b.lvl || 0; }
    r.gain += gain[b.name] || 0;
    r.ko += ko[b.name] || 0;
  }
  return Object.values(ls).map((r) => ({ ...r, avg: r.online ? Math.round(r.lvls / r.online) : null }))
    .sort((a, b) => b.online - a.online || b.gain - a.gain).slice(0, most);
}
