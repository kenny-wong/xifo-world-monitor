// "Your team", the third list beside Up now and NM log (2.135.0, user 2027-01-01: "The NM tabs can show which bots you have
// ever party with, and add them to favourite bots"): every bot that was in your party, the NMs you beat together, and the
// star that puts it in your favourites on the Bots tab. From /api/bots/team; who is where now from the page's world.
import { addFavs, isFav, MOST, star } from './favs.js';
import { jobPic, loadJobPics } from './job-pics.js';
import { areaJa, order } from './lang.js';
import { $, esc, fmt, when } from './me-format.js';
import { area, drawAll, pickZone, S } from './nms.js';

const EVERY_MS = 60000;
let team = null, asked = 0, open = null, bots = new Map(), failed = false;

export const teamCount = () => (team ? team.bots.filter((b) => b.joins || b.with).length : 0);
// the bots of the page's newest world, by name
export function setTeamBots(list) { bots = new Map((list || []).map((b) => [b.name, b])); }

async function ask() {
  asked = Date.now();
  try {
    const res = await fetch('/api/bots/team');
    if (!res.ok) throw new Error();
    team = await res.json();
    failed = false;
    if (team.reading) asked = Date.now() - EVERY_MS + 2500; // (the logs are still being read)
  } catch { failed = true; }
  drawAll();
}
export function refreshTeam() { if (Date.now() - asked > EVERY_MS) ask(); }

const nmOf = (k) => S.cat.nms[k.i];
function nmTiles(name) {
  const kills = team.kills.filter((k) => k.with.includes(name) && nmOf(k));
  const by = new Map();
  for (const k of kills) { // (one tile an NM, with how often)
    const t = by.get(k.i) || by.set(k.i, { ...k, times: 0, hit: false, sure: true }).get(k.i);
    t.times += 1;
    t.hit ||= k.by === name;
    t.sure &&= k.sure;
  }
  const tiles = [...by.values()];
  return `<div class="nt-tiles">${tiles.map((k) => `<button type="button" class="nt-nm" data-nm="${k.i}" title="Show this NM"><span class="ph">${team.pics[k.i] ? `<img src="${esc(team.pics[k.i])}" alt="" loading="lazy">` : ''}</span><b>${esc(nmOf(k).name)}</b><small>${k.times > 1 ? `${k.times} times, last ` : ''}${when(k.t, false)}${k.hit ? '<br><em>last hit</em>' : ''}</small></button>`).join('')}</div>`
    + (tiles.every((k) => k.sure) ? '' : '<p class="nt-note">Who was there is written down from now on. For older kills it is worked out from who joined your party that day and who gave the last hit.</p>');
}

export function drawTeam(el) {
  let html;
  if (!team) html = `<p class="empty">${failed ? 'Your team could not be read' : 'Reading...'}</p>`;
  else if (team.reading) html = '<p class="empty">Reading the server\'s logs for who joined your party. The first time takes a moment.</p>';
  else if (!team.bots.length) html = '<p class="empty">No bot was in your party yet. Invite one, or join a bot\'s party, and it shows here.</p>';
  else {
    const mates = team.bots.filter((b) => b.joins || b.with), met = team.bots.filter((b) => !b.joins && !b.with && bots.has(b.n));
    const row = (m, mate) => {
      const b = bots.get(m.n);
      return `<tr ${mate ? `data-mate="${esc(m.n)}"` : ''} class="${mate && open === m.n ? 'on' : ''}" ${mate ? 'title="Show the NMs you beat together"' : ''}><td>${b ? star(b.id, 'in') : ''}</td><td>${b ? `<img src="${jobPic(b.job)}" alt="">` : ''}<b>${esc(m.n)}</b></td><td>${b ? `${b.lvl} ${esc(b.job)}` : ''}</td>`
        + `<td>${b?.online ? `<i class="here"></i>${esc(order(b.area, areaJa(b.zone))[0])}` : '<span class="off">Offline</span>'}</td><td class="num">${m.joins || '-'}</td><td class="num">${m.with || '-'}</td><td class="num">${m.hits || '-'}</td></tr>`
        + (mate && open === m.n ? `<tr class="nt-nms"><td colspan="7">${m.with ? nmTiles(m.n) : '<p class="nt-note">No NM beaten together yet.</p>'}</td></tr>` : '');
    };
    const ids = mates.map((m) => bots.get(m.n)?.id).filter((i) => i != null && !isFav(i)).slice(0, MOST);
    html = `<div class="nt-head"><span>${team.since ? `Parties since ${when(team.since, false)}. Click a bot to see the NMs you beat together` : 'Click a bot to see the NMs you beat together'}</span>${ids.length ? `<button type="button" class="nt-all" data-add="${ids.join(',')}">Add all ${fmt(ids.length)} to favourites</button>` : ''}</div>`
      + `<table><thead><tr><th></th><th>Bot</th><th>Level</th><th>Where now</th><th class="num" title="How often it joined your party, or you joined its">Joined</th><th class="num" title="NMs you beat together">NMs</th><th class="num" title="NMs it gave the last hit">Last hits</th></tr></thead><tbody>${mates.map((m) => row(m, true)).join('')}</tbody>`
      + `${met.length ? `<tbody><tr class="sub"><td colspan="7">You also met</td></tr>${met.map((m) => row(m, false)).join('')}</tbody>` : ''}</table>`;
  }
  if (el.dataset.drawn !== html) { el.innerHTML = html; el.dataset.drawn = html; }
}

// the line of an NM's card: who was with you at your newest kill of it
export function beatenWith(i) {
  const k = team?.kills?.find((x) => x.i === i && x.with.length);
  if (!k) return '';
  return k.with.map((n) => {
    const b = bots.get(n);
    return `<span class="nt-mate${k.by === n ? ' last' : ''}"${k.by === n ? ' title="It gave the last hit"' : ''}>${esc(n)}${b ? star(b.id, 'in') : ''}</span>`;
  }).join('') + (k.sure ? '' : ' <span class="muted" title="From who joined your party that day, and who gave the last hit">(worked out)</span>');
}

export function setupTeam() {
  $('#nm-team').addEventListener('click', async (e) => {
    const add = e.target.closest('[data-add]'), nm = e.target.closest('[data-nm]'), mate = e.target.closest('[data-mate]');
    if (add) addFavs(add.dataset.add.split(','));
    else if (nm) {
      const i = Number(nm.dataset.nm), z = S.cat.nms[i].zone;
      if (S.cat.maps_ok) await area(z).catch(() => null);
      pickZone(z, i);
    } else if (mate) {
      open = open === mate.dataset.mate ? null : mate.dataset.mate;
      drawAll();
    }
  });
  window.addEventListener('wm-favs', () => { if (S.cat) drawAll(); });
  loadJobPics().then(() => { if (S.cat) drawAll(); });
}
